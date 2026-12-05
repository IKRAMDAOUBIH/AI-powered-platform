"""Routes API pour les documents d'entreprise (SOURCE 2), indexation (C.2) et recherche (C.3)."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import CompanyDocument, User
from app.pagination import PageParams, build_page, escape_like, paginate
from app.schemas import Page
from app.schemas_module_c import (
    CompanyDocType,
    CompanyDocumentOut,
    CompanyDocumentUpdate,
    IndexStatus,
    IndexTriggerRequest,
    IndexTriggerResponse,
    RetrieveHitOut,
    RetrieveRequest,
    RetrieveResponse,
)
from app.services.module_c_service import (
    create_company_document,
    delete_company_doc_file,
    get_owned_company,
    get_owned_company_document,
    index_company_documents_sync,
    resolve_company_doc_path,
    retrieve_for_company,
    run_indexing_background_job,
)
from module_C.indexing import EmbeddingError, PgVectorStore
from module_C.ingestion import preprocess_document

router = APIRouter(prefix="/company-documents", tags=["Documents Entreprise (Module C)"])


@router.get("", response_model=Page[CompanyDocumentOut])
def list_company_documents(
    company_id: int | None = Query(None),
    doc_type: CompanyDocType | None = Query(None),
    index_status: IndexStatus | None = Query(None),
    q: str | None = Query(None, max_length=100),
    params: PageParams = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Liste paginée des documents de référence entreprise appartenant à l'utilisateur."""
    stmt = select(CompanyDocument).where(CompanyDocument.owner_id == user.id)
    if company_id is not None:
        stmt = stmt.where(CompanyDocument.company_id == company_id)
    if doc_type is not None:
        stmt = stmt.where(CompanyDocument.doc_type == doc_type)
    if index_status is not None:
        stmt = stmt.where(CompanyDocument.index_status == index_status)
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(CompanyDocument.original_name.ilike(pattern, escape="\\"))

    stmt = stmt.order_by(CompanyDocument.created_at.desc(), CompanyDocument.id.desc())
    items, total = paginate(db, stmt, params)
    return build_page(items, total, params)


@router.post("", response_model=CompanyDocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_company_document(
    company_id: int = Form(...),
    file: UploadFile = File(...),
    doc_type: CompanyDocType | None = Form(None),
    anonymize: bool | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Téléverse et prétraite (C.1) un document PDF ou DOCX de l'entreprise."""
    return await create_company_document(
        db,
        user,
        company_id=company_id,
        file=file,
        doc_type=doc_type,
        anonymize=anonymize,
    )


@router.get("/{document_id}", response_model=CompanyDocumentOut)
def get_company_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Retourne les métadonnées, la classification et le statut d'indexation d'un document."""
    return get_owned_company_document(db, user, document_id)


@router.patch("/{document_id}", response_model=CompanyDocumentOut)
def update_company_document(
    document_id: int,
    payload: CompanyDocumentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Met à jour le type métier ou l'anonymisation d'un document (réinitialise son indexation)."""
    doc = get_owned_company_document(db, user, document_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return doc

    new_type = changes.get("doc_type", doc.doc_type)
    new_anon = changes.get("anonymize", doc.anonymized)

    file_path = resolve_company_doc_path(user.id, doc.company_id, doc.stored_name)
    if file_path.is_file():
        pre = preprocess_document(
            file_path,
            original_name=doc.original_name,
            company_id=doc.company_id,
            doc_type=new_type,
            anonymize=new_anon,
            document_uid=f"cdoc-{doc.id}",
        )
        doc.doc_type = pre.classification.doc_type
        doc.anonymized = pre.anonymization.enabled
        doc.anonymization_stats = {
            "enabled": pre.anonymization.enabled,
            "total_masked": pre.anonymization.total_masked,
            "counts": pre.anonymization.counts,
        }
    else:
        doc.doc_type = new_type
        doc.anonymized = new_anon

    # Supprime les anciens chunks devenus obsolètes ; l'utilisateur devra relancer l'indexation
    PgVectorStore(db).delete_document(document_id=doc.id)
    doc.chunk_count = 0
    doc.index_status = "pending"
    doc.index_error = None
    db.commit()
    db.refresh(doc)
    return doc


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Supprime le document, ses chunks vectoriels et le fichier disque associé."""
    doc = get_owned_company_document(db, user, document_id)
    company_id, stored_name = doc.company_id, doc.stored_name
    db.delete(doc)
    db.commit()
    delete_company_doc_file(user.id, company_id, stored_name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/index", response_model=IndexTriggerResponse, status_code=status.HTTP_202_ACCEPTED)
def trigger_company_indexing(
    payload: IndexTriggerRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Lance le chunking, le calcul d'embeddings et l'indexation `pgvector` (C.2)."""
    get_owned_company(db, user, payload.company_id)

    stmt = select(CompanyDocument.id).where(
        CompanyDocument.owner_id == user.id,
        CompanyDocument.company_id == payload.company_id,
    )
    if payload.document_ids:
        stmt = stmt.where(CompanyDocument.id.in_(payload.document_ids))
    elif not payload.reindex:
        stmt = stmt.where(CompanyDocument.index_status.in_(("pending", "error")))
    targeted_ids = list(db.scalars(stmt).all())

    if payload.async_mode and targeted_ids:
        background_tasks.add_task(
            run_indexing_background_job,
            owner_id=user.id,
            company_id=payload.company_id,
            document_ids=payload.document_ids,
            reindex=payload.reindex,
        )
        return IndexTriggerResponse(status="queued", documents_targeted=len(targeted_ids))

    summary = index_company_documents_sync(
        db,
        owner_id=user.id,
        company_id=payload.company_id,
        document_ids=payload.document_ids,
        reindex=payload.reindex,
    )
    return IndexTriggerResponse(status="completed", **summary)


@router.post("/retrieve", response_model=RetrieveResponse)
def retrieve_company_documents(
    payload: RetrieveRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Recherche hybride (pgvector + FTS français + RRF) dans les documents indexés (C.3)."""
    try:
        res = retrieve_for_company(
            db,
            user,
            company_id=payload.company_id,
            query=payload.query,
            doc_types=payload.doc_types,
            document_ids=payload.document_ids,
            min_year=payload.min_year,
            required_certifications=payload.required_certifications,
            top_k=payload.top_k,
            min_score=payload.min_score,
            hybrid=payload.hybrid,
        )
    except EmbeddingError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    return RetrieveResponse(
        query=res.query,
        hybrid_used=res.hybrid_used,
        evidences=[
            RetrieveHitOut(
                citation_id=ev.citation_id,
                chunk_uid=ev.chunk_uid,
                document_id=ev.document_id,
                document_name=ev.document_name,
                doc_type=ev.doc_type,
                section_title=ev.section_title,
                page_start=ev.page_start,
                page_end=ev.page_end,
                excerpt=ev.excerpt,
                text=ev.text,
                score_semantic=ev.score_semantic,
                score_lexical=ev.score_lexical,
                score_final=ev.score_final,
            )
            for ev in res.evidences
        ],
        total_candidates=res.total_candidates,
        filtered_out_low_score=res.filtered_out_low_score,
        duration_ms=res.duration_ms,
        warnings=res.warnings,
    )
