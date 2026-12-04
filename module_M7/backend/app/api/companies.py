from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Company, User
from app.pagination import PageParams, build_page, escape_like, paginate
from app.schemas import CompanyCreate, CompanyOut, CompanyUpdate, Page

router = APIRouter(prefix="/companies", tags=["Companies"])

_SORTABLE = {"name": Company.name, "created_at": Company.created_at, "id": Company.id}


def _get_owned(db: Session, user: User, company_id: int) -> Company:
    company = db.scalar(
        select(Company).where(Company.id == company_id, Company.owner_id == user.id)
    )
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entreprise introuvable")
    return company


def _ensure_unique_name(db: Session, user: User, name: str, exclude_id: int | None = None):
    stmt = select(Company.id).where(
        Company.owner_id == user.id, func.lower(Company.name) == name.lower()
    )
    if exclude_id is not None:
        stmt = stmt.where(Company.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Une entreprise portant ce nom existe déjà"
        )


@router.get("", response_model=Page[CompanyOut])
def list_companies(
    q: str | None = Query(None, max_length=100, description="Recherche sur nom, e-mail, description"),
    sort: Literal["name", "created_at", "id"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
    params: PageParams = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Company).where(Company.owner_id == user.id)
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                Company.name.ilike(pattern, escape="\\"),
                Company.email.ilike(pattern, escape="\\"),
                Company.description.ilike(pattern, escape="\\"),
            )
        )
    column = _SORTABLE[sort]
    stmt = stmt.order_by(column.asc() if order == "asc" else column.desc(), Company.id.desc())
    items, total = paginate(db, stmt, params)
    return build_page(items, total, params)


@router.post("", response_model=CompanyOut, status_code=status.HTTP_201_CREATED)
def create_company(
    data: CompanyCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _ensure_unique_name(db, user, data.name)
    company = Company(owner_id=user.id, **data.model_dump())
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


@router.get("/{company_id}", response_model=CompanyOut)
def get_company(
    company_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _get_owned(db, user, company_id)


@router.patch("/{company_id}", response_model=CompanyOut)
def update_company(
    company_id: int,
    data: CompanyUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    company = _get_owned(db, user, company_id)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes:
        _ensure_unique_name(db, user, changes["name"], exclude_id=company.id)
    for field, value in changes.items():
        setattr(company, field, value)
    db.commit()
    db.refresh(company)
    return company


@router.delete("/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company(
    company_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    company = _get_owned(db, user, company_id)
    db.delete(company)  # les appels d'offres liés passent à company_id = NULL (FK SET NULL)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
