from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Company, Tender, TenderDocument, User
from app.pagination import PageParams, build_page, escape_like, paginate
from app.schemas import (
    FollowUp,
    ImportIssue,
    Page,
    TenderCreate,
    TenderFacets,
    TenderImportRequest,
    TenderImportResult,
    TenderOut,
    TenderType,
    TenderUpdate,
)
from app.services.storage import delete_tender_files
from app.services.tender_import import map_module_a_item

router = APIRouter(prefix="/tenders", tags=["Tenders"])

_SORTABLE = {
    "deadline": Tender.deadline,
    "relevance_score": Tender.relevance_score,
    "estimated_budget": Tender.estimated_budget,
    "created_at": Tender.created_at,
    "title": Tender.title,
}


# --------------------------------------------------------------------------
# Utilitaires
# --------------------------------------------------------------------------


def _documents_count_map(db: Session, tender_ids: list[int]) -> dict[int, int]:
    if not tender_ids:
        return {}
    rows = db.execute(
        select(TenderDocument.tender_id, func.count())
        .where(TenderDocument.tender_id.in_(tender_ids))
        .group_by(TenderDocument.tender_id)
    ).all()
    return {tender_id: count for tender_id, count in rows}


def _serialize(tender: Tender, counts: dict[int, int]) -> TenderOut:
    out = TenderOut.model_validate(tender)
    out.documents_count = counts.get(tender.id, 0)
    return out


def _get_owned(db: Session, user: User, tender_id: int) -> Tender:
    tender = db.scalar(
        select(Tender).where(Tender.id == tender_id, Tender.owner_id == user.id)
    )
    if tender is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appel d'offres introuvable")
    return tender


def _check_company(db: Session, user: User, company_id: int | None) -> None:
    if company_id is None:
        return
    exists = db.scalar(
        select(Company.id).where(Company.id == company_id, Company.owner_id == user.id)
    )
    if exists is None:
        raise HTTPException(
            422, "Entreprise inconnue pour cet utilisateur"
        )


def _reference_taken(db: Session, user: User, reference: str, exclude_id: int | None = None) -> bool:
    stmt = select(Tender.id).where(Tender.owner_id == user.id, Tender.reference == reference)
    if exclude_id is not None:
        stmt = stmt.where(Tender.id != exclude_id)
    return db.scalar(stmt) is not None


# --------------------------------------------------------------------------
# Lecture
# --------------------------------------------------------------------------


@router.get("", response_model=Page[TenderOut])
def list_tenders(
    q: str | None = Query(None, max_length=100, description="Recherche : titre, acheteur, référence, région, domaine"),
    follow_up: FollowUp | None = None,
    type: TenderType | None = None,
    domain: str | None = Query(None, max_length=120),
    region: str | None = Query(None, max_length=120),
    company_id: int | None = None,
    min_score: float | None = Query(None, ge=0, le=100),
    deadline_from: datetime | None = None,
    deadline_to: datetime | None = None,
    sort: Literal["deadline", "relevance_score", "estimated_budget", "created_at", "title"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
    params: PageParams = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Tender).where(Tender.owner_id == user.id)

    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                Tender.title.ilike(pattern, escape="\\"),
                Tender.buyer.ilike(pattern, escape="\\"),
                Tender.reference.ilike(pattern, escape="\\"),
                Tender.region.ilike(pattern, escape="\\"),
                Tender.execution_location.ilike(pattern, escape="\\"),
                Tender.domain.ilike(pattern, escape="\\"),
            )
        )
    if follow_up:
        stmt = stmt.where(Tender.follow_up == follow_up)
    if type:
        stmt = stmt.where(Tender.type == type)
    if domain:
        stmt = stmt.where(Tender.domain == domain)
    if region:
        stmt = stmt.where(Tender.region.ilike(f"%{escape_like(region)}%", escape="\\"))
    if company_id is not None:
        stmt = stmt.where(Tender.company_id == company_id)
    if min_score is not None:
        stmt = stmt.where(Tender.relevance_score >= min_score)
    if deadline_from:
        stmt = stmt.where(Tender.deadline >= deadline_from)
    if deadline_to:
        stmt = stmt.where(Tender.deadline <= deadline_to)

    column = _SORTABLE[sort]
    ordering = column.asc().nulls_last() if order == "asc" else column.desc().nulls_last()
    stmt = stmt.order_by(ordering, Tender.id.desc())

    tenders, total = paginate(db, stmt, params)
    counts = _documents_count_map(db, [t.id for t in tenders])
    return build_page([_serialize(t, counts) for t in tenders], total, params)


@router.get("/facets", response_model=TenderFacets)
def tender_facets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Valeurs distinctes pour alimenter les filtres de l'interface."""

    def distinct(column) -> list[str]:
        rows = db.scalars(
            select(column)
            .where(Tender.owner_id == user.id, column.is_not(None), column != "")
            .distinct()
            .order_by(column)
        ).all()
        return [str(r) for r in rows]

    # `region` peut contenir plusieurs régions séparées par « , » (import du module A) :
    # le filtre de l'interface propose chaque région individuellement (recherche « contient »).
    regions = sorted({part.strip() for value in distinct(Tender.region) for part in value.split(",") if part.strip()})

    return TenderFacets(
        domains=distinct(Tender.domain),
        regions=regions,
        types=distinct(Tender.type),
        sources=distinct(Tender.source),
    )


@router.get("/{tender_id}", response_model=TenderOut)
def get_tender(
    tender_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tender = _get_owned(db, user, tender_id)
    return _serialize(tender, _documents_count_map(db, [tender.id]))


# --------------------------------------------------------------------------
# Écriture
# --------------------------------------------------------------------------


@router.post("", response_model=TenderOut, status_code=status.HTTP_201_CREATED)
def create_tender(
    data: TenderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _check_company(db, user, data.company_id)
    if data.reference and _reference_taken(db, user, data.reference):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette référence existe déjà")

    tender = Tender(owner_id=user.id, **data.model_dump())
    db.add(tender)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette référence existe déjà")
    db.refresh(tender)
    return _serialize(tender, {})


@router.patch("/{tender_id}", response_model=TenderOut)
def update_tender(
    tender_id: int,
    data: TenderUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tender = _get_owned(db, user, tender_id)
    changes = data.model_dump(exclude_unset=True)

    if "company_id" in changes:
        _check_company(db, user, changes["company_id"])
    if changes.get("reference") and _reference_taken(
        db, user, changes["reference"], exclude_id=tender.id
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette référence existe déjà")

    for field, value in changes.items():
        setattr(tender, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette référence existe déjà")
    db.refresh(tender)
    return _serialize(tender, _documents_count_map(db, [tender.id]))


@router.delete("/{tender_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tender(
    tender_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tender = _get_owned(db, user, tender_id)
    db.delete(tender)
    db.commit()
    delete_tender_files(user.id, tender_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/import", response_model=TenderImportResult)
def import_tenders(
    payload: TenderImportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Importe des appels d'offres au format du module A.

    Idempotent : la référence (`reference` ou `id`) identifie l'appel d'offres
    pour l'utilisateur. En cas de conflit, `on_conflict=update` met à jour les
    données de la source mais conserve le suivi (`follow_up`) et les notes.
    """
    _check_company(db, user, payload.company_id)

    created = updated = skipped = 0
    errors: list[ImportIssue] = []
    warnings: list[ImportIssue] = []

    existing = {
        t.reference: t
        for t in db.scalars(select(Tender).where(Tender.owner_id == user.id, Tender.reference.is_not(None)))
    }

    for index, raw in enumerate(payload.items):
        ref_hint = str(raw.get("reference") or raw.get("id") or "") or None
        try:
            tender_in, item_warnings, extra = map_module_a_item(raw)
        except ValueError as exc:
            errors.append(ImportIssue(index=index, reference=ref_hint, message=str(exc)))
            continue

        for message in item_warnings:
            warnings.append(ImportIssue(index=index, reference=tender_in.reference, message=message))

        values = tender_in.model_dump(exclude={"follow_up", "notes", "company_id"})
        if payload.company_id is not None:
            values["company_id"] = payload.company_id

        current = existing.get(tender_in.reference)
        if current is not None:
            if payload.on_conflict == "skip":
                skipped += 1
                continue
            for field, value in values.items():
                setattr(current, field, value)
            current.extra = extra or None
            updated += 1
        else:
            tender = Tender(owner_id=user.id, extra=extra or None, **values)
            db.add(tender)
            existing[tender_in.reference] = tender
            created += 1

    db.commit()
    return TenderImportResult(
        created=created, updated=updated, skipped=skipped, errors=errors, warnings=warnings
    )
