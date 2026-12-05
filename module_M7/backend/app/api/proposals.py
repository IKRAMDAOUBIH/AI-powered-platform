"""Routes API pour le pont Module B (snapshots DCE), la génération RAG (C.4/C.5),
le contrôle qualité (C.6), l'export DOCX et la gestion des versions (C.7).
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import (
    Proposal,
    ProposalSection,
    ProposalVersion,
    User,
    VerificationReportRecord,
)
from app.pagination import PageParams, build_page, paginate
from app.schemas import Page
from app.schemas_module_c import (
    DCEAnalysisSnapshotOut,
    DCESyncRequest,
    ProposalCreate,
    ProposalDetailOut,
    ProposalExportRequest,
    ProposalGenerateAllRequest,
    ProposalOut,
    ProposalSectionEditRequest,
    ProposalSectionGenerateRequest,
    ProposalSectionKey,
    ProposalSectionOut,
    ProposalVersionOut,
    VerificationReportOut,
    VerifyProposalRequest,
)
from app.services.module_c_service import (
    create_proposal_record,
    delete_proposal_files,
    edit_proposal_section,
    export_proposal_to_docx,
    generate_all_sections_sync,
    generate_proposal_section,
    get_latest_snapshot,
    get_owned_proposal,
    get_owned_tender,
    resolve_proposal_docx_path,
    restore_proposal_from_version,
    run_generate_all_background_job,
    save_dce_snapshot,
    sync_dce_analysis,
    verify_proposal_record,
)
from module_C.generation import LLMError
from module_C.indexing import EmbeddingError

router = APIRouter(tags=["Mémoires Techniques (Module C)"])


def _serialize_snapshot(snap) -> DCEAnalysisSnapshotOut:
    norm = snap.normalized_requirements or {}
    return DCEAnalysisSnapshotOut(
        id=snap.id,
        tender_id=snap.tender_id,
        source=snap.source,
        ref_consultation=snap.ref_consultation,
        context=norm.get("context") or {},
        requirements=norm.get("requirements") or [],
        administrative_checklist=norm.get("administrative_checklist") or [],
        unverified_requirement_ids=norm.get("unverified_requirement_ids") or [],
        alerts=snap.alerts or [],
        created_at=snap.created_at,
    )


def _load_proposal_detail(db: Session, proposal: Proposal) -> ProposalDetailOut:
    sections = list(
        db.scalars(
            select(ProposalSection)
            .where(ProposalSection.proposal_id == proposal.id)
            .order_by(ProposalSection.order_index.asc())
        ).all()
    )
    latest_ver = db.scalar(
        select(VerificationReportRecord)
        .where(VerificationReportRecord.proposal_id == proposal.id)
        .order_by(VerificationReportRecord.created_at.desc(), VerificationReportRecord.id.desc())
    )
    return ProposalDetailOut(
        id=proposal.id,
        tender_id=proposal.tender_id,
        company_id=proposal.company_id,
        snapshot_id=proposal.snapshot_id,
        title=proposal.title,
        status=proposal.status,
        current_version=proposal.current_version,
        created_at=proposal.created_at,
        updated_at=proposal.updated_at,
        sections=[ProposalSectionOut.model_validate(s) for s in sections],
        latest_verification=(
            VerificationReportOut.model_validate(latest_ver) if latest_ver else None
        ),
    )


# ---------------------------------------------------------------------------
# Pont Module B -> Snapshot DCE par appel d'offres
# ---------------------------------------------------------------------------


@router.get("/tenders/{tender_id}/dce-analysis", response_model=DCEAnalysisSnapshotOut)
def get_tender_dce_analysis(
    tender_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Retourne la dernière analyse Module B normalisée (exigences + contexte) de l'appel d'offres."""
    get_owned_tender(db, user, tender_id)
    snap = get_latest_snapshot(db, tender_id, user.id)
    if snap is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Aucune analyse Module B enregistrée pour cet appel d'offres.",
        )
    return _serialize_snapshot(snap)


@router.post(
    "/tenders/{tender_id}/dce-analysis/import",
    response_model=DCEAnalysisSnapshotOut,
    status_code=status.HTTP_201_CREATED,
)
def import_tender_dce_analysis(
    tender_id: int,
    payload: dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Importe un `result.json` produit par Module B, le valide par `DCEExtraction` et l'enregistre."""
    tender = get_owned_tender(db, user, tender_id)
    try:
        snap = save_dce_snapshot(db, user, tender, raw_extraction=payload, source="module_b_json")
    except (ValidationError, ValueError) as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Format Module B (DCEExtraction) invalide : {exc}",
        ) from exc
    return _serialize_snapshot(snap)


@router.post(
    "/tenders/{tender_id}/dce-analysis/sync",
    response_model=DCEAnalysisSnapshotOut,
    status_code=status.HTTP_201_CREATED,
)
def sync_tender_dce_analysis(
    tender_id: int,
    payload: DCESyncRequest = Body(default_factory=DCESyncRequest),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Synchronise les exigences depuis l'API Module B ou exécute `module_B/pipeline.py` sur les DCE M7."""
    tender = get_owned_tender(db, user, tender_id)
    try:
        snap = sync_dce_analysis(db, user, tender, mode=payload.mode, no_llm=payload.no_llm)
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"Erreur de communication avec l'API Module B : {exc}",
        ) from exc
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    return _serialize_snapshot(snap)


# ---------------------------------------------------------------------------
# CRUD Propositions Techniques
# ---------------------------------------------------------------------------


@router.post("/proposals", response_model=ProposalDetailOut, status_code=status.HTTP_201_CREATED)
def create_proposal(
    payload: ProposalCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Crée un mémoire technique avec les 9 sections réglementaires initialisées."""
    proposal = create_proposal_record(
        db,
        user,
        tender_id=payload.tender_id,
        company_id=payload.company_id,
        title=payload.title,
    )
    return _load_proposal_detail(db, proposal)


@router.get("/proposals", response_model=Page[ProposalOut])
def list_proposals(
    tender_id: int | None = Query(None),
    company_id: int | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    params: PageParams = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Liste paginée des mémoires techniques de l'utilisateur."""
    stmt = select(Proposal).where(Proposal.owner_id == user.id)
    if tender_id is not None:
        stmt = stmt.where(Proposal.tender_id == tender_id)
    if company_id is not None:
        stmt = stmt.where(Proposal.company_id == company_id)
    if status_filter is not None:
        stmt = stmt.where(Proposal.status == status_filter)

    stmt = stmt.order_by(Proposal.updated_at.desc(), Proposal.id.desc())
    items, total = paginate(db, stmt, params)
    return build_page(items, total, params)


@router.get("/proposals/{proposal_id}", response_model=ProposalDetailOut)
def get_proposal(
    proposal_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Retourne le détail complet du mémoire (métadonnées + 9 sections + dernier audit C.6)."""
    proposal = get_owned_proposal(db, user, proposal_id)
    return _load_proposal_detail(db, proposal)


@router.delete("/proposals/{proposal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_proposal(
    proposal_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Supprime un mémoire technique, son historique de versions et ses fichiers DOCX."""
    proposal = get_owned_proposal(db, user, proposal_id)
    db.delete(proposal)
    db.commit()
    delete_proposal_files(user.id, proposal_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# C.4 / C.5 : Génération RAG et édition des sections
# ---------------------------------------------------------------------------


@router.post("/proposals/{proposal_id}/sections/{section_key}/generate", response_model=ProposalSectionOut)
def generate_section(
    proposal_id: int,
    section_key: ProposalSectionKey,
    payload: ProposalSectionGenerateRequest = Body(default_factory=ProposalSectionGenerateRequest),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Génère une section du mémoire via RAG + LLM avec citations `[Sx]` et traçabilité."""
    proposal = get_owned_proposal(db, user, proposal_id)
    try:
        return generate_proposal_section(
            db,
            user,
            proposal,
            section_key,
            force_overwrite=payload.force_overwrite,
            top_k=payload.top_k,
            doc_types=payload.doc_types,
            user_instructions=payload.user_instructions,
            allow_broad_fallback=payload.allow_broad_fallback,
        )
    except (EmbeddingError, LLMError) as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.post("/proposals/{proposal_id}/generate-all", status_code=status.HTTP_202_ACCEPTED)
def generate_all_sections(
    proposal_id: int,
    background_tasks: BackgroundTasks,
    payload: ProposalGenerateAllRequest = Body(default_factory=ProposalGenerateAllRequest),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Lance la génération RAG sur toutes les sections demandées (asynchrone par défaut)."""
    proposal = get_owned_proposal(db, user, proposal_id)
    if payload.async_mode:
        proposal.status = "generating"
        db.commit()
        background_tasks.add_task(
            run_generate_all_background_job,
            owner_id=user.id,
            proposal_id=proposal.id,
            force_overwrite=payload.force_overwrite,
            section_keys=payload.section_keys,
            top_k=payload.top_k,
        )
        return {"status": "queued", "proposal_id": proposal.id}

    try:
        generate_all_sections_sync(
            db,
            owner_id=user.id,
            proposal_id=proposal.id,
            force_overwrite=payload.force_overwrite,
            section_keys=payload.section_keys,
            top_k=payload.top_k,
        )
    except (EmbeddingError, LLMError) as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    return {"status": "completed", "proposal_id": proposal.id}


@router.patch("/proposals/{proposal_id}/sections/{section_key}", response_model=ProposalSectionOut)
def edit_section(
    proposal_id: int,
    section_key: ProposalSectionKey,
    payload: ProposalSectionEditRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Enregistre les modifications manuelles d'une section (`is_edited=True`)."""
    proposal = get_owned_proposal(db, user, proposal_id)
    return edit_proposal_section(db, user, proposal, section_key, payload.content_markdown)


# ---------------------------------------------------------------------------
# C.6 : Contrôle qualité et vérification anti-hallucination
# ---------------------------------------------------------------------------


@router.post("/proposals/{proposal_id}/verify", response_model=VerificationReportOut)
def verify_proposal_endpoint(
    proposal_id: int,
    payload: VerifyProposalRequest = Body(default_factory=VerifyProposalRequest),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Lance l'audit qualité C.6 (couverture exigences B, citations, claims non sourcés, alertes)."""
    proposal = get_owned_proposal(db, user, proposal_id)
    try:
        return verify_proposal_record(
            db,
            user,
            proposal,
            section_key=payload.section_key,
            use_llm=payload.use_llm,
        )
    except LLMError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.get("/proposals/{proposal_id}/verifications", response_model=list[VerificationReportOut])
def list_proposal_verifications(
    proposal_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Historique des rapports de contrôle qualité C.6 d'un mémoire technique."""
    get_owned_proposal(db, user, proposal_id)
    return list(
        db.scalars(
            select(VerificationReportRecord)
            .where(VerificationReportRecord.proposal_id == proposal_id)
            .order_by(VerificationReportRecord.created_at.desc(), VerificationReportRecord.id.desc())
        ).all()
    )


# ---------------------------------------------------------------------------
# C.7 : Export DOCX et gestion des versions
# ---------------------------------------------------------------------------


@router.post(
    "/proposals/{proposal_id}/export/docx",
    response_model=ProposalVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def export_docx(
    proposal_id: int,
    payload: ProposalExportRequest = Body(default_factory=ProposalExportRequest),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Crée une nouvelle version figée et génère le document Word `.docx` téléchargeable."""
    proposal = get_owned_proposal(db, user, proposal_id)
    return export_proposal_to_docx(
        db,
        user,
        proposal,
        label=payload.label,
        include_verification_summary=payload.include_verification_summary,
    )


@router.get("/proposals/{proposal_id}/versions", response_model=list[ProposalVersionOut])
def list_versions(
    proposal_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Liste l'historique des versions exportées du mémoire technique."""
    get_owned_proposal(db, user, proposal_id)
    return list(
        db.scalars(
            select(ProposalVersion)
            .where(ProposalVersion.proposal_id == proposal_id)
            .order_by(ProposalVersion.version_number.desc())
        ).all()
    )


@router.get("/proposals/{proposal_id}/versions/{version_number}/download")
def download_version_docx(
    proposal_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Télécharge le fichier `.docx` d'une version donnée."""
    get_owned_proposal(db, user, proposal_id)
    ver = db.scalar(
        select(ProposalVersion).where(
            ProposalVersion.proposal_id == proposal_id,
            ProposalVersion.version_number == version_number,
        )
    )
    if ver is None or not ver.docx_stored_name:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier DOCX de cette version introuvable.")
    path = resolve_proposal_docx_path(user.id, proposal_id, ver.docx_stored_name)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier DOCX absent du serveur.")
    return FileResponse(
        path,
        filename=f"memoire_technique_p{proposal_id}_v{version_number}.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.post("/proposals/{proposal_id}/versions/{version_number}/restore", response_model=ProposalDetailOut)
def restore_version(
    proposal_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Restaure le contenu des sections à partir d'une version antérieure."""
    proposal = get_owned_proposal(db, user, proposal_id)
    restored = restore_proposal_from_version(db, proposal, version_number)
    return _load_proposal_detail(db, restored)
