import math
from typing import Any

from fastapi import Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session


class PageParams:
    """Paramètres de pagination communs (?page=1&page_size=10)."""

    def __init__(
        self,
        page: int = Query(1, ge=1, description="Numéro de page (à partir de 1)"),
        page_size: int = Query(10, ge=1, le=100, description="Éléments par page (max 100)"),
    ):
        self.page = page
        self.page_size = page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def paginate(db: Session, stmt, params: PageParams) -> tuple[list[Any], int]:
    """Exécute `stmt` (un `select(Model)` filtré/trié) avec total + fenêtre."""
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.limit(params.page_size).offset(params.offset)).all()
    return list(rows), total


def build_page(items: list[Any], total: int, params: PageParams) -> dict:
    return {
        "items": items,
        "total": total,
        "page": params.page,
        "page_size": params.page_size,
        "pages": max(1, math.ceil(total / params.page_size)) if total else 1,
    }


def escape_like(value: str) -> str:
    """Échappe % et _ pour un ILIKE littéral."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
