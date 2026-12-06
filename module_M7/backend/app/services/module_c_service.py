"""Service d'orchestration Module C dans le Backend M7 (C.1 à C.7).

Fait le lien entre :
- Les routes FastAPI M7 (`/company-documents`, `/proposals`, `/tenders/{id}/dce-analysis`)
- PostgreSQL + pgvector (tables `company_documents`, `document_chunks`, `dce_requirements_snapshots`,
  `proposals`, `proposal_sections`, `proposal_versions`, `verification_reports`)
- Le moteur métier `module_C/` (ingestion, chunking, embeddings, retriever, génération RAG,
  vérificateur anti-hallucination, export DOCX).
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, UPLOAD_DIR
from app.database import SessionLocal
from app.models import (
    Company,
    CompanyDocument,
    DCERequirementsSnapshot,
    Proposal,
    ProposalSection,
    ProposalVersion,
    Tender,
    TenderDocument,
    User,
    VerificationReportRecord,
)
from app.services.module_b_bridge import (
    fetch_from_module_b_api,
    normalize_for_tender,
    run_module_b_pipeline_on_tender_docs,
)
from app.services.storage import clean_filename
from module_C.config import ModuleCSettings, load_settings
from module_C.export import build_proposal_docx
from module_C.generation import (
    LLMClient,
    ProposalGenerator,
    apply_user_edit,
    create_llm_client,
)
from module_C.indexing import (
    EmbeddingProvider,
    PgVectorStore,
    create_embedding_provider,
    index_document,
)
from module_C.ingestion import DocumentValidationError, preprocess_document
from module_C.retrieval import HybridRetriever
from module_C.schemas import (
    PROPOSAL_SECTIONS,
    CompanyDocType,
    GeneratedSection,
    MissingInfoItem,
    NormalizedDCEAnalysis,
    ProposalSectionKey,
    RetrievalFilters,
    SourceCitation,
    VerificationReport,
)
from module_C.verification import verify_proposal

logger = logging.getLogger("m7.module_c")

_COMPANY_DOC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    ".pdf": (b"%PDF-",),
    ".docx": (b"PK\x03\x04",),
}
_CHUNK = 1024 * 1024


# ---------------------------------------------------------------------------
# Fournisseurs injectables (permettent le test déterministe ou l'exécution live)
# ---------------------------------------------------------------------------


_EMBEDDER_CACHE: dict[tuple[str, str, str, int], EmbeddingProvider] = {}
_EMBEDDER_CACHE_LOCK = threading.Lock()
_LLM_GENERATION_LOCK = threading.Lock()


def get_embedding_provider(settings: ModuleCSettings | None = None) -> EmbeddingProvider:
    cfg = settings or load_settings()
    cache_key = (cfg.embed_provider, cfg.embed_model, cfg.embed_base_url, cfg.embed_dim)
    with _EMBEDDER_CACHE_LOCK:
        cached = _EMBEDDER_CACHE.get(cache_key)
        if cached is not None:
            return cached
        provider = create_embedding_provider(cfg)
        _EMBEDDER_CACHE[cache_key] = provider
        return provider


def get_llm_client(settings: ModuleCSettings | None = None) -> LLMClient:
    return create_llm_client(settings or load_settings())


# ---------------------------------------------------------------------------
# Stockage disque sécurisé pour documents entreprise & exports DOCX
# ---------------------------------------------------------------------------


def company_docs_dir(owner_id: int, company_id: int) -> Path:
    return UPLOAD_DIR / str(owner_id) / "company_docs" / str(company_id)


def resolve_company_doc_path(owner_id: int, company_id: int, stored_name: str) -> Path:
    path = (company_docs_dir(owner_id, company_id) / stored_name).resolve()
    if UPLOAD_DIR not in path.parents:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chemin de fichier invalide.")
    return path


def proposal_versions_dir(owner_id: int, proposal_id: int) -> Path:
    return UPLOAD_DIR / str(owner_id) / "proposals" / str(proposal_id)


def resolve_proposal_docx_path(owner_id: int, proposal_id: int, stored_name: str) -> Path:
    path = (proposal_versions_dir(owner_id, proposal_id) / stored_name).resolve()
    if UPLOAD_DIR not in path.parents:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chemin de fichier DOCX invalide.")
    return path


async def save_company_upload(upload: UploadFile, owner_id: int, company_id: int) -> dict[str, Any]:
    """Sauvegarde un PDF ou DOCX d'entreprise avec contrôle d'extension, signature et taille."""
    original = clean_filename(upload.filename)
    ext = Path(original).suffix.lower()
    if ext not in _COMPANY_DOC_SIGNATURES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Format non autorisé ({ext or 'inconnu'}). Seuls .pdf et .docx sont acceptés.",
        )

    directory = company_docs_dir(owner_id, company_id)
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    final_path = directory / stored_name
    tmp_path = directory / f".{stored_name}.part"

    size = 0
    first = True
    try:
        with open(tmp_path, "wb") as out:
            while chunk := await upload.read(_CHUNK):
                if first:
                    first = False
                    if not chunk.startswith(_COMPANY_DOC_SIGNATURES[ext]):
                        raise HTTPException(
                            status.HTTP_400_BAD_REQUEST,
                            f"Le contenu du fichier ne correspond pas à l'extension {ext}.",
                        )
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        f"Fichier trop volumineux (maximum {MAX_UPLOAD_MB} Mo).",
                    )
                out.write(chunk)
        if size == 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Le fichier est vide.")
        os.replace(tmp_path, final_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    return {
        "original_name": original,
        "stored_name": stored_name,
        "size_bytes": size,
        "content_type": upload.content_type,
        "path": final_path,
    }


def delete_company_doc_file(owner_id: int, company_id: int, stored_name: str) -> None:
    try:
        resolve_company_doc_path(owner_id, company_id, stored_name).unlink(missing_ok=True)
    except HTTPException:
        pass


def delete_proposal_files(owner_id: int, proposal_id: int) -> None:
    directory = proposal_versions_dir(owner_id, proposal_id)
    if not directory.exists():
        return
    for file in directory.iterdir():
        file.unlink(missing_ok=True)
    try:
        directory.rmdir()
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Contrôle d'accès strict (isolation owner_id -> 404 sinon)
# ---------------------------------------------------------------------------


def get_owned_company(db: Session, user: User, company_id: int) -> Company:
    company = db.scalar(select(Company).where(Company.id == company_id, Company.owner_id == user.id))
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entreprise introuvable")
    return company


def get_owned_tender(db: Session, user: User, tender_id: int) -> Tender:
    tender = db.scalar(select(Tender).where(Tender.id == tender_id, Tender.owner_id == user.id))
    if tender is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appel d'offres introuvable")
    return tender


def get_owned_company_document(db: Session, user: User, document_id: int) -> CompanyDocument:
    doc = db.scalar(
        select(CompanyDocument).where(
            CompanyDocument.id == document_id,
            CompanyDocument.owner_id == user.id,
        )
    )
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document entreprise introuvable")
    return doc


def get_owned_proposal(db: Session, user: User, proposal_id: int) -> Proposal:
    prop = db.scalar(
        select(Proposal).where(Proposal.id == proposal_id, Proposal.owner_id == user.id)
    )
    if prop is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mémoire technique introuvable")
    return prop


# ---------------------------------------------------------------------------
# C.1 : Upload + Prétraitement
# ---------------------------------------------------------------------------


async def create_company_document(
    db: Session,
    user: User,
    *,
    company_id: int,
    file: UploadFile,
    doc_type: CompanyDocType | None = None,
    anonymize: bool | None = None,
) -> CompanyDocument:
    get_owned_company(db, user, company_id)
    meta = await save_company_upload(file, user.id, company_id)
    file_path: Path = meta.pop("path")

    try:
        pre = preprocess_document(
            file_path,
            original_name=meta["original_name"],
            company_id=company_id,
            doc_type=doc_type,
            anonymize=anonymize,
        )
    except DocumentValidationError as exc:
        delete_company_doc_file(user.id, company_id, meta["stored_name"])
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except Exception as exc:
        delete_company_doc_file(user.id, company_id, meta["stored_name"])
        logger.exception("Échec prétraitement C.1 pour %s", meta["original_name"])
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Impossible d'analyser le document : {exc}",
        ) from exc

    doc_record = CompanyDocument(
        owner_id=user.id,
        company_id=company_id,
        original_name=meta["original_name"],
        stored_name=meta["stored_name"],
        doc_type=pre.classification.doc_type,
        content_type=meta["content_type"],
        size_bytes=pre.metadata.size_bytes,
        sha256=pre.metadata.sha256,
        page_count=pre.metadata.page_count,
        language=pre.metadata.language,
        anonymized=pre.anonymization.enabled,
        anonymization_stats={
            "enabled": pre.anonymization.enabled,
            "total_masked": pre.anonymization.total_masked,
            "counts": pre.anonymization.counts,
        },
        metadata_json={
            "title": pre.metadata.title,
            "word_count": pre.metadata.word_count,
            "table_count": pre.metadata.table_count,
            "years_mentioned": pre.metadata.years_mentioned,
            "certifications_mentioned": pre.metadata.certifications_mentioned,
            "keywords": pre.metadata.keywords,
            "classification_confidence": pre.classification.confidence,
            "matched_signals": pre.classification.matched_signals,
            "warnings": pre.warnings,
        },
        index_status="pending",
        chunk_count=0,
    )
    db.add(doc_record)
    try:
        db.commit()
    except Exception:
        db.rollback()
        delete_company_doc_file(user.id, company_id, meta["stored_name"])
        raise
    db.refresh(doc_record)
    return doc_record


# ---------------------------------------------------------------------------
# C.2 : Indexation vectorielle (synchrone ou BackgroundTasks)
# ---------------------------------------------------------------------------


def index_company_documents_sync(
    db: Session,
    *,
    owner_id: int,
    company_id: int,
    document_ids: list[int] | None = None,
    reindex: bool = False,
    embedder: EmbeddingProvider | None = None,
) -> dict[str, Any]:
    """Indexe dans `PgVectorStore` les documents ciblés d'une entreprise."""
    stmt = select(CompanyDocument).where(
        CompanyDocument.owner_id == owner_id,
        CompanyDocument.company_id == company_id,
    )
    if document_ids:
        stmt = stmt.where(CompanyDocument.id.in_(document_ids))
    elif not reindex:
        stmt = stmt.where(CompanyDocument.index_status.in_(("pending", "error")))

    docs = list(db.scalars(stmt.order_by(CompanyDocument.id.asc())).all())
    if not docs:
        return {"documents_targeted": 0, "indexed_count": 0, "error_count": 0, "results": []}

    emb = embedder or get_embedding_provider()
    store = PgVectorStore(db)

    indexed_count = 0
    error_count = 0
    results: list[dict[str, Any]] = []

    for doc in docs:
        doc.index_status = "indexing"
        doc.index_error = None
        db.commit()
        try:
            file_path = resolve_company_doc_path(owner_id, company_id, doc.stored_name)
            pre = preprocess_document(
                file_path,
                original_name=doc.original_name,
                company_id=company_id,
                doc_type=doc.doc_type,  # type: ignore[arg-type]
                anonymize=doc.anonymized,
                document_uid=f"cdoc-{doc.id}",
            )
            res = index_document(
                pre,
                emb,
                store,
                document_id=doc.id,
                owner_id=owner_id,
            )
            doc.index_status = "indexed"
            doc.index_error = None
            doc.chunk_count = res.chunk_count
            db.commit()
            indexed_count += 1
            results.append(res.model_dump(mode="json"))
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.exception("Erreur d'indexation document %s", doc.id)
            failed_doc = db.get(CompanyDocument, doc.id)
            if failed_doc is not None:
                failed_doc.index_status = "error"
                failed_doc.index_error = str(exc)[:1000]
                db.commit()
            error_count += 1
            results.append({"document_id": doc.id, "error": str(exc)})

    return {
        "documents_targeted": len(docs),
        "indexed_count": indexed_count,
        "error_count": error_count,
        "results": results,
    }


def run_indexing_background_job(
    *,
    owner_id: int,
    company_id: int,
    document_ids: list[int] | None = None,
    reindex: bool = False,
) -> None:
    """Tâche de fond autonome avec sa propre session SQLAlchemy."""
    db = SessionLocal()
    try:
        index_company_documents_sync(
            db,
            owner_id=owner_id,
            company_id=company_id,
            document_ids=document_ids,
            reindex=reindex,
        )
    finally:
        db.close()


# ---------------------------------------------------------------------------
# C.3 : Recherche hybride
# ---------------------------------------------------------------------------


def retrieve_for_company(
    db: Session,
    user: User,
    *,
    company_id: int,
    query: str,
    doc_types: list[CompanyDocType] | None = None,
    document_ids: list[int] | None = None,
    min_year: int | None = None,
    required_certifications: list[str] | None = None,
    top_k: int = 6,
    min_score: float | None = None,
    hybrid: bool = True,
    embedder: EmbeddingProvider | None = None,
):
    get_owned_company(db, user, company_id)
    emb = embedder or get_embedding_provider()
    retriever = HybridRetriever(PgVectorStore(db), emb)
    filters = RetrievalFilters(
        owner_id=user.id,
        company_id=company_id,
        doc_types=doc_types,
        document_ids=document_ids,
        min_year=min_year,
        required_certifications=required_certifications,
    )
    return retriever.retrieve(
        query,
        filters=filters,
        top_k=top_k,
        hybrid=hybrid,
        min_semantic_score=min_score,
    )


# ---------------------------------------------------------------------------
# Pont Module B : Snapshots DCE
# ---------------------------------------------------------------------------


def save_dce_snapshot(
    db: Session,
    user: User,
    tender: Tender,
    *,
    raw_extraction: dict[str, Any],
    source: str,
) -> DCERequirementsSnapshot:
    raw_clean, normalized = normalize_for_tender(raw_extraction, tender)
    snap = DCERequirementsSnapshot(
        tender_id=tender.id,
        owner_id=user.id,
        source=source,
        ref_consultation=normalized.context.ref_consultation,
        raw_extraction=raw_clean,
        normalized_requirements={
            "context": normalized.context.model_dump(mode="json"),
            "requirements": [r.model_dump(mode="json") for r in normalized.requirements],
            "administrative_checklist": [
                r.model_dump(mode="json") for r in normalized.administrative_checklist
            ],
            "unverified_requirement_ids": normalized.unverified_requirement_ids,
        },
        alerts=normalized.context.alerts,
    )
    db.add(snap)
    db.commit()
    db.refresh(snap)
    return snap


def sync_dce_analysis(
    db: Session,
    user: User,
    tender: Tender,
    *,
    mode: str = "auto",
    no_llm: bool = True,
) -> DCERequirementsSnapshot:
    docs = list(
        db.scalars(select(TenderDocument).where(TenderDocument.tender_id == tender.id)).all()
    )
    if mode == "api":
        raw = fetch_from_module_b_api(tender)
        return save_dce_snapshot(db, user, tender, raw_extraction=raw, source="module_b_api")

    if mode == "pipeline":
        raw = run_module_b_pipeline_on_tender_docs(tender, docs, owner_id=user.id, no_llm=no_llm)
        return save_dce_snapshot(db, user, tender, raw_extraction=raw, source="module_b_pipeline")

    # Mode auto : essaie API si configurée, sinon pipeline local sur les documents M7
    settings = load_settings()
    if settings.module_b_api_url:
        try:
            raw = fetch_from_module_b_api(tender, api_url=settings.module_b_api_url)
            return save_dce_snapshot(db, user, tender, raw_extraction=raw, source="module_b_api")
        except Exception:  # noqa: BLE001
            if not docs:
                raise
    raw = run_module_b_pipeline_on_tender_docs(tender, docs, owner_id=user.id, no_llm=no_llm)
    return save_dce_snapshot(db, user, tender, raw_extraction=raw, source="module_b_pipeline")


def get_latest_snapshot(db: Session, tender_id: int, owner_id: int) -> DCERequirementsSnapshot | None:
    return db.scalar(
        select(DCERequirementsSnapshot)
        .where(
            DCERequirementsSnapshot.tender_id == tender_id,
            DCERequirementsSnapshot.owner_id == owner_id,
        )
        .order_by(DCERequirementsSnapshot.created_at.desc(), DCERequirementsSnapshot.id.desc())
    )


def snapshot_to_normalized_analysis(
    snapshot: DCERequirementsSnapshot | None,
    tender: Tender,
) -> NormalizedDCEAnalysis:
    if snapshot is not None and isinstance(snapshot.normalized_requirements, dict):
        return NormalizedDCEAnalysis.model_validate(snapshot.normalized_requirements)
    # Repli minimal honnête à partir des métadonnées M7 uniquement (aucune exigence inventée)
    _, fallback = normalize_for_tender(
        {"reference": tender.reference, "acheteur": tender.buyer, "objet": tender.title},
        tender,
    )
    return fallback


# ---------------------------------------------------------------------------
# C.4 / C.5 / C.6 / C.7 : Propositions, Sections, Audit, Export & Versions
# ---------------------------------------------------------------------------


def create_proposal_record(
    db: Session,
    user: User,
    *,
    tender_id: int,
    company_id: int,
    title: str | None = None,
) -> Proposal:
    tender = get_owned_tender(db, user, tender_id)
    company = get_owned_company(db, user, company_id)
    snapshot = get_latest_snapshot(db, tender_id, user.id)

    prop_title = (title or "").strip() or f"Mémoire technique — {tender.reference or tender.title[:80]} ({company.name})"
    proposal = Proposal(
        owner_id=user.id,
        tender_id=tender.id,
        company_id=company.id,
        snapshot_id=snapshot.id if snapshot else None,
        title=prop_title[:300],
        status="draft",
        current_version=0,
    )
    db.add(proposal)
    db.flush()

    for idx, (sec_key, sec_title) in enumerate(PROPOSAL_SECTIONS, start=1):
        db.add(
            ProposalSection(
                proposal_id=proposal.id,
                section_key=sec_key,
                title=sec_title,
                order_index=idx,
                content_markdown="",
                status="empty",
                sources_json=[],
                requirements_addressed=[],
                missing_info=[],
                generation_meta={},
                is_edited=False,
            )
        )
    db.commit()
    db.refresh(proposal)
    return proposal


def _orm_section_to_domain(row: ProposalSection) -> GeneratedSection:
    sources = [SourceCitation.model_validate(s) for s in (row.sources_json or [])]
    cited_ids = (row.generation_meta or {}).get("cited_source_ids") or [s.citation_id for s in sources]
    invalid_cits = (row.generation_meta or {}).get("invalid_citations") or []
    missing = [MissingInfoItem.model_validate(m) for m in (row.missing_info or [])]
    status_val = row.status if row.status in (
        "generated", "generated_without_evidence", "skeleton_no_evidence", "edited", "error"
    ) else "generated"
    return GeneratedSection(
        section_key=row.section_key,  # type: ignore[arg-type]
        title=row.title,
        content_markdown=row.content_markdown or "",
        status=status_val,  # type: ignore[arg-type]
        is_edited=row.is_edited,
        available_sources=sources,
        cited_source_ids=list(cited_ids),
        invalid_citations=list(invalid_cits),
        requirements_targeted=list((row.generation_meta or {}).get("requirements_targeted") or []),
        requirements_addressed=list(row.requirements_addressed or []),
        missing_info=missing,
        warnings=list((row.generation_meta or {}).get("warnings") or []),
        generation_meta=dict(row.generation_meta or {}),
    )


def _persist_generated_section(row: ProposalSection, generated: GeneratedSection) -> None:
    meta = dict(generated.generation_meta or {})
    meta["cited_source_ids"] = list(generated.cited_source_ids)
    meta["invalid_citations"] = list(generated.invalid_citations)
    meta["requirements_targeted"] = list(generated.requirements_targeted)
    meta["warnings"] = list(generated.warnings)

    row.content_markdown = generated.content_markdown
    row.status = generated.status
    row.is_edited = generated.is_edited
    row.sources_json = [s.model_dump(mode="json") for s in generated.available_sources]
    row.requirements_addressed = list(generated.requirements_addressed)
    row.missing_info = [m.model_dump(mode="json") for m in generated.missing_info]
    row.generation_meta = meta


def generate_proposal_section(
    db: Session,
    user: User,
    proposal: Proposal,
    section_key: ProposalSectionKey,
    *,
    force_overwrite: bool = False,
    top_k: int | None = None,
    doc_types: list[CompanyDocType] | None = None,
    user_instructions: str | None = None,
    allow_broad_fallback: bool = True,
    embedder: EmbeddingProvider | None = None,
    llm: LLMClient | None = None,
) -> ProposalSection:
    row = db.scalar(
        select(ProposalSection).where(
            ProposalSection.proposal_id == proposal.id,
            ProposalSection.section_key == section_key,
        )
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Section '{section_key}' introuvable.")

    if row.is_edited and not force_overwrite:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cette section a été modifiée manuellement. Utilisez force_overwrite=true pour la régénérer.",
        )

    tender = db.get(Tender, proposal.tender_id)
    company = db.get(Company, proposal.company_id)
    if tender is None or company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appel d'offres ou entreprise associé introuvable.")

    t_dce_0 = time.perf_counter()
    snap = (
        db.get(DCERequirementsSnapshot, proposal.snapshot_id)
        if proposal.snapshot_id
        else get_latest_snapshot(db, tender.id, user.id)
    )
    analysis = snapshot_to_normalized_analysis(snap, tender)
    dce_load_ms = round((time.perf_counter() - t_dce_0) * 1000.0, 2)

    emb = embedder or get_embedding_provider()
    llm_client = llm or get_llm_client()
    retriever = HybridRetriever(PgVectorStore(db), emb)
    generator = ProposalGenerator(retriever, llm_client)

    # Sérialise l'inférence LLM locale pour éviter la saturation CPU lors d'appels concurrents.
    with _LLM_GENERATION_LOCK:
        generated = generator.generate_section(
            section_key,
            analysis,
            owner_id=user.id,
            company_id=company.id,
            company_name=company.name,
            company_description=company.description,
            top_k=top_k,
            doc_types_override=doc_types,
            allow_broad_fallback=allow_broad_fallback,
            user_instructions=user_instructions,
        )

    t_save_0 = time.perf_counter()
    generated.generation_meta["dce_load_ms"] = dce_load_ms
    _persist_generated_section(row, generated)
    proposal.status = "ready"
    db.commit()
    db.refresh(row)
    db_save_ms = round((time.perf_counter() - t_save_0) * 1000.0, 2)
    meta = row.generation_meta or {}
    logger.info(
        "Module C perf [proposal=%s section=%s]: dce=%.1fms rag=%.1fms prompt=%.1fms "
        "ollama_load=%sms prompt_eval=%sms eval=%sms (%s tok/s) llm_wall=%.1fms db_save=%.1fms total=%.1fms",
        proposal.id,
        section_key,
        dce_load_ms,
        meta.get("retrieval_ms", 0.0),
        meta.get("prompt_build_ms", 0.0),
        meta.get("ollama_load_ms"),
        meta.get("ollama_prompt_eval_ms"),
        meta.get("ollama_eval_ms"),
        meta.get("tokens_per_sec"),
        meta.get("llm_duration_ms", 0.0),
        db_save_ms,
        meta.get("total_ms", 0.0),
    )
    return row


def generate_all_sections_sync(
    db: Session,
    *,
    owner_id: int,
    proposal_id: int,
    force_overwrite: bool = False,
    section_keys: list[ProposalSectionKey] | None = None,
    top_k: int | None = None,
    embedder: EmbeddingProvider | None = None,
    llm: LLMClient | None = None,
) -> None:
    user = db.get(User, owner_id)
    proposal = db.get(Proposal, proposal_id)
    if user is None or proposal is None or proposal.owner_id != owner_id:
        return

    proposal.status = "generating"
    db.commit()

    keys = section_keys or [k for k, _ in PROPOSAL_SECTIONS]
    had_error = False
    for key in keys:
        row = db.scalar(
            select(ProposalSection).where(
                ProposalSection.proposal_id == proposal.id,
                ProposalSection.section_key == key,
            )
        )
        if row is None:
            continue
        if row.is_edited and not force_overwrite:
            continue
        if row.status not in ("empty", "error") and not force_overwrite:
            continue
        try:
            generate_proposal_section(
                db,
                user,
                proposal,
                key,
                force_overwrite=True,
                top_k=top_k,
                embedder=embedder,
                llm=llm,
            )
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            had_error = True
            logger.exception("Erreur génération section %s (proposal %s)", key, proposal_id)
            err_row = db.scalar(
                select(ProposalSection).where(
                    ProposalSection.proposal_id == proposal_id,
                    ProposalSection.section_key == key,
                )
            )
            if err_row is not None:
                err_row.status = "error"
                err_row.generation_meta = {"error": str(exc)[:500]}
                db.commit()

    refreshed = db.get(Proposal, proposal_id)
    if refreshed is not None:
        refreshed.status = "ready" if not had_error else "draft"
        db.commit()


def run_generate_all_background_job(
    *,
    owner_id: int,
    proposal_id: int,
    force_overwrite: bool = False,
    section_keys: list[ProposalSectionKey] | None = None,
    top_k: int | None = None,
) -> None:
    db = SessionLocal()
    try:
        generate_all_sections_sync(
            db,
            owner_id=owner_id,
            proposal_id=proposal_id,
            force_overwrite=force_overwrite,
            section_keys=section_keys,
            top_k=top_k,
        )
    finally:
        db.close()


def edit_proposal_section(
    db: Session,
    user: User,
    proposal: Proposal,
    section_key: ProposalSectionKey,
    content_markdown: str,
) -> ProposalSection:
    row = db.scalar(
        select(ProposalSection).where(
            ProposalSection.proposal_id == proposal.id,
            ProposalSection.section_key == section_key,
        )
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Section '{section_key}' introuvable.")

    tender = db.get(Tender, proposal.tender_id)
    snap = (
        db.get(DCERequirementsSnapshot, proposal.snapshot_id)
        if proposal.snapshot_id
        else (get_latest_snapshot(db, tender.id, user.id) if tender else None)
    )
    analysis = snapshot_to_normalized_analysis(snap, tender) if tender else None

    updated = apply_user_edit(_orm_section_to_domain(row), content_markdown, analysis=analysis)
    _persist_generated_section(row, updated)
    db.commit()
    db.refresh(row)
    return row


def verify_proposal_record(
    db: Session,
    user: User,
    proposal: Proposal,
    *,
    section_key: ProposalSectionKey | None = None,
    use_llm: bool = False,
    llm: LLMClient | None = None,
) -> VerificationReportRecord:
    tender = db.get(Tender, proposal.tender_id)
    company = db.get(Company, proposal.company_id)
    if tender is None or company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appel d'offres ou entreprise introuvable.")

    snap = (
        db.get(DCERequirementsSnapshot, proposal.snapshot_id)
        if proposal.snapshot_id
        else get_latest_snapshot(db, tender.id, user.id)
    )
    analysis = snapshot_to_normalized_analysis(snap, tender)

    rows = list(
        db.scalars(
            select(ProposalSection)
            .where(ProposalSection.proposal_id == proposal.id)
            .order_by(ProposalSection.order_index.asc())
        ).all()
    )
    sections_map: dict[ProposalSectionKey, GeneratedSection] = {
        r.section_key: _orm_section_to_domain(r)  # type: ignore[misc]
        for r in rows
        if r.status != "empty" or r.content_markdown.strip()
    }

    llm_client = (llm or get_llm_client()) if use_llm else None
    report: VerificationReport = verify_proposal(
        analysis,
        sections_map,
        section_key=section_key,
        company_name=company.name,
        llm=llm_client,
        use_llm=use_llm,
    )

    rec = VerificationReportRecord(
        proposal_id=proposal.id,
        section_key=section_key,
        coverage_score=report.coverage_score,
        faithfulness_score=report.faithfulness_score,
        covered_requirements=[r.model_dump(mode="json") for r in report.covered_requirements],
        partial_requirements=[r.model_dump(mode="json") for r in report.partial_requirements],
        uncovered_requirements=[r.model_dump(mode="json") for r in report.uncovered_requirements],
        unsupported_claims=[c.model_dump(mode="json") for c in report.unsupported_claims],
        warnings=[w.model_dump(mode="json") for w in report.warnings],
        sources_summary=[s.model_dump(mode="json") for s in report.supporting_sources],
    )
    db.add(rec)
    proposal.status = "verified"
    db.commit()
    db.refresh(rec)
    return rec


def export_proposal_to_docx(
    db: Session,
    user: User,
    proposal: Proposal,
    *,
    label: str | None = None,
    include_verification_summary: bool = True,
) -> ProposalVersion:
    tender = db.get(Tender, proposal.tender_id)
    company = db.get(Company, proposal.company_id)
    if tender is None or company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appel d'offres ou entreprise introuvable.")

    snap = (
        db.get(DCERequirementsSnapshot, proposal.snapshot_id)
        if proposal.snapshot_id
        else get_latest_snapshot(db, tender.id, user.id)
    )
    analysis = snapshot_to_normalized_analysis(snap, tender)

    rows = list(
        db.scalars(
            select(ProposalSection)
            .where(ProposalSection.proposal_id == proposal.id)
            .order_by(ProposalSection.order_index.asc())
        ).all()
    )
    sections_map: dict[ProposalSectionKey, GeneratedSection] = {
        r.section_key: _orm_section_to_domain(r)  # type: ignore[misc]
        for r in rows
    }

    ver_report: VerificationReport | None = None
    if include_verification_summary:
        non_empty = {k: v for k, v in sections_map.items() if v.content_markdown.strip()}
        ver_report = verify_proposal(analysis, non_empty, company_name=company.name)

    next_version = (proposal.current_version or 0) + 1
    out_dir = proposal_versions_dir(user.id, proposal.id)
    out_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"v{next_version}_{uuid.uuid4().hex[:8]}.docx"
    out_path = out_dir / stored_name

    docx_res = build_proposal_docx(
        analysis=analysis,
        sections=sections_map,
        output_path=out_path,
        company_name=company.name,
        version_number=next_version,
        version_label=label,
        verification_report=ver_report,
        include_verification_summary=include_verification_summary,
    )

    version_rec = ProposalVersion(
        proposal_id=proposal.id,
        version_number=next_version,
        label=label,
        sections_snapshot={k: v.model_dump(mode="json") for k, v in sections_map.items()},
        verification_snapshot=ver_report.model_dump(mode="json") if ver_report else None,
        docx_stored_name=stored_name,
        docx_size_bytes=docx_res.size_bytes,
        docx_sha256=docx_res.sha256,
        created_by=user.id,
    )
    db.add(version_rec)
    proposal.current_version = next_version
    proposal.status = "exported"
    db.commit()
    db.refresh(version_rec)
    return version_rec


def restore_proposal_from_version(
    db: Session,
    proposal: Proposal,
    version_number: int,
) -> Proposal:
    version_rec = db.scalar(
        select(ProposalVersion).where(
            ProposalVersion.proposal_id == proposal.id,
            ProposalVersion.version_number == version_number,
        )
    )
    if version_rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Version v{version_number} introuvable.")

    snap_sections = version_rec.sections_snapshot or {}
    rows = list(
        db.scalars(select(ProposalSection).where(ProposalSection.proposal_id == proposal.id)).all()
    )
    for row in rows:
        sec_data = snap_sections.get(row.section_key)
        if not sec_data:
            continue
        sec_obj = GeneratedSection.model_validate(sec_data)
        _persist_generated_section(row, sec_obj)

    proposal.status = "draft"
    db.commit()
    db.refresh(proposal)
    return proposal
