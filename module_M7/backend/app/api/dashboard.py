from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Company, Tender, TenderDocument, User
from app.schemas import CountByLabel, DashboardStats, TenderBrief

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

_FOLLOW_UP_ORDER = ["a_etudier", "en_preparation", "depose", "cloture"]


def _count_by(db: Session, user: User, column, limit: int | None = None) -> list[CountByLabel]:
    stmt = (
        select(column, func.count().label("n"))
        .where(Tender.owner_id == user.id, column.is_not(None), column != "")
        .group_by(column)
        .order_by(func.count().desc(), column)
    )
    if limit:
        stmt = stmt.limit(limit)
    return [CountByLabel(label=str(label), count=n) for label, n in db.execute(stmt).all()]


@router.get("/stats", response_model=DashboardStats)
def dashboard_stats(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Statistiques calculées uniquement à partir des données de l'utilisateur connecté."""
    owned = Tender.owner_id == user.id

    companies_count = db.scalar(select(func.count()).select_from(Company).where(Company.owner_id == user.id)) or 0
    tenders_count = db.scalar(select(func.count()).select_from(Tender).where(owned)) or 0
    documents_count = (
        db.scalar(select(func.count()).select_from(TenderDocument).where(TenderDocument.owner_id == user.id)) or 0
    )
    active_tenders_count = (
        db.scalar(select(func.count()).select_from(Tender).where(owned, Tender.follow_up != "cloture")) or 0
    )
    average_relevance = db.scalar(select(func.avg(Tender.relevance_score)).where(owned))
    pipeline_budget = db.scalar(
        select(func.coalesce(func.sum(Tender.estimated_budget), 0)).where(owned, Tender.follow_up != "cloture")
    )

    by_follow_up_raw = {item.label: item.count for item in _count_by(db, user, Tender.follow_up)}
    by_follow_up = [
        CountByLabel(label=status_, count=by_follow_up_raw.get(status_, 0)) for status_ in _FOLLOW_UP_ORDER
    ]

    now = datetime.now(timezone.utc)
    upcoming = db.scalars(
        select(Tender)
        .where(owned, Tender.deadline >= now, Tender.follow_up != "cloture")
        .order_by(Tender.deadline.asc())
        .limit(5)
    ).all()
    recent = db.scalars(select(Tender).where(owned).order_by(Tender.created_at.desc(), Tender.id.desc()).limit(5)).all()

    return DashboardStats(
        companies_count=companies_count,
        tenders_count=tenders_count,
        documents_count=documents_count,
        active_tenders_count=active_tenders_count,
        average_relevance=round(float(average_relevance), 1) if average_relevance is not None else None,
        pipeline_budget=pipeline_budget or 0,
        by_follow_up=by_follow_up,
        by_type=_count_by(db, user, Tender.type),
        by_domain=_count_by(db, user, Tender.domain, limit=6),
        upcoming_deadlines=[TenderBrief.model_validate(t) for t in upcoming],
        recent_tenders=[TenderBrief.model_validate(t) for t in recent],
    )
