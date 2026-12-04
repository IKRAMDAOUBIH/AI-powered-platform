from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Tender, TenderDocument, User
from app.schemas import DocumentKind, DocumentOut
from app.services.storage import (
    delete_stored_file,
    resolve_stored_path,
    save_upload,
)

router = APIRouter(tags=["Documents DCE"])


def _owned_tender(db: Session, user: User, tender_id: int) -> Tender:
    tender = db.scalar(select(Tender).where(Tender.id == tender_id, Tender.owner_id == user.id))
    if tender is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appel d'offres introuvable")
    return tender


def _owned_document(db: Session, user: User, document_id: int) -> TenderDocument:
    document = db.scalar(
        select(TenderDocument).where(
            TenderDocument.id == document_id, TenderDocument.owner_id == user.id
        )
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    return document


@router.get("/tenders/{tender_id}/documents", response_model=list[DocumentOut])
def list_documents(
    tender_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _owned_tender(db, user, tender_id)
    return db.scalars(
        select(TenderDocument)
        .where(TenderDocument.tender_id == tender_id)
        .order_by(TenderDocument.created_at.desc(), TenderDocument.id.desc())
    ).all()


@router.post(
    "/tenders/{tender_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    tender_id: int,
    file: UploadFile = File(...),
    kind: DocumentKind = Form("ANNEXES"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _owned_tender(db, user, tender_id)
    meta = await save_upload(file, user.id, tender_id)

    document = TenderDocument(tender_id=tender_id, owner_id=user.id, kind=kind, **meta)
    db.add(document)
    try:
        db.commit()
    except Exception:
        db.rollback()
        delete_stored_file(user.id, tender_id, meta["stored_name"])
        raise
    db.refresh(document)
    return document


@router.get("/documents/{document_id}/download")
def download_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    document = _owned_document(db, user, document_id)
    path = resolve_stored_path(user.id, document.tender_id, document.stored_name)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier introuvable sur le serveur")
    return FileResponse(
        path,
        filename=document.original_name,
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    document = _owned_document(db, user, document_id)
    tender_id, stored_name = document.tender_id, document.stored_name
    db.delete(document)
    db.commit()
    delete_stored_file(user.id, tender_id, stored_name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
