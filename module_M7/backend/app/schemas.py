from datetime import datetime
from decimal import Decimal
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)

BCRYPT_MAX_BYTES = 72

# --------------------------------------------------------------------------
# Types réutilisables
# --------------------------------------------------------------------------

LowerEmail = Annotated[EmailStr, Field(max_length=150)]
CleanStr = Annotated[str, StringConstraints(strip_whitespace=True)]


def _check_password(value: str) -> str:
    if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError("Le mot de passe ne doit pas dépasser 72 octets.")
    if not value.strip():
        raise ValueError("Le mot de passe ne peut pas être vide.")
    return value


# --------------------------------------------------------------------------
# Authentification
# --------------------------------------------------------------------------


class UserRegister(BaseModel):
    full_name: CleanStr = Field(min_length=2, max_length=150)
    email: LowerEmail
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("password")
    @classmethod
    def _password_ok(cls, value: str) -> str:
        return _check_password(value)


class UserLogin(BaseModel):
    email: LowerEmail
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value: str) -> str:
        return value.lower()


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    role: str
    is_active: bool = True
    created_at: datetime | None = None


class UserUpdate(BaseModel):
    full_name: CleanStr = Field(min_length=2, max_length=150)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def _password_ok(cls, value: str) -> str:
        return _check_password(value)


# --------------------------------------------------------------------------
# Pagination
# --------------------------------------------------------------------------

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


# --------------------------------------------------------------------------
# Entreprises
# --------------------------------------------------------------------------


class CompanyBase(BaseModel):
    name: CleanStr = Field(min_length=2, max_length=150)
    email: EmailStr | None = Field(default=None, max_length=150)
    description: CleanStr | None = Field(default=None, max_length=5000)

    @field_validator("email", mode="before")
    @classmethod
    def _empty_email_is_none(cls, value):
        if isinstance(value, str):
            value = value.strip().lower()
            return value or None
        return value

    @field_validator("description", mode="before")
    @classmethod
    def _empty_description_is_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value


class CompanyCreate(CompanyBase):
    pass


class CompanyUpdate(BaseModel):
    """Mise à jour partielle (PATCH) : seuls les champs fournis sont modifiés."""

    name: CleanStr | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = Field(default=None, max_length=150)
    description: CleanStr | None = Field(default=None, max_length=5000)

    @field_validator("email", mode="before")
    @classmethod
    def _empty_email_is_none(cls, value):
        if isinstance(value, str):
            value = value.strip().lower()
            return value or None
        return value

    @field_validator("name")
    @classmethod
    def _name_not_null(cls, value):
        if value is None:
            raise ValueError("Le nom ne peut pas être vide.")
        return value


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None = None
    description: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# --------------------------------------------------------------------------
# Appels d'offres
# --------------------------------------------------------------------------

TenderType = Literal["travaux", "fournitures", "services"]
FollowUp = Literal["a_etudier", "en_preparation", "depose", "cloture"]
DocumentKind = Literal["RC", "CPS", "AE", "BPDE", "ANNEXES"]


class TenderBase(BaseModel):
    reference: CleanStr | None = Field(default=None, max_length=120)
    title: CleanStr = Field(min_length=3, max_length=2000)
    buyer: CleanStr | None = Field(default=None, max_length=300)
    region: CleanStr | None = Field(default=None, max_length=300)
    execution_location: CleanStr | None = Field(default=None, max_length=300)
    type: TenderType | None = None
    domain: CleanStr | None = Field(default=None, max_length=120)
    estimated_budget: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    deadline: datetime | None = None
    deadline_text: CleanStr | None = Field(default=None, max_length=120)
    source: CleanStr | None = Field(default=None, max_length=200)
    url: CleanStr | None = Field(default=None, max_length=2000)
    dce_url: CleanStr | None = Field(default=None, max_length=2000)
    relevance_score: float | None = Field(default=None, ge=0, le=100)
    relevance_label: CleanStr | None = Field(default=None, max_length=80)
    follow_up: FollowUp = "a_etudier"
    notes: CleanStr | None = Field(default=None, max_length=10000)
    company_id: int | None = None

    @field_validator(
        "reference", "buyer", "region", "execution_location", "domain", "deadline_text",
        "source", "url", "dce_url", "relevance_label", "notes",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value


class TenderCreate(TenderBase):
    pass


class TenderUpdate(BaseModel):
    """PATCH : seuls les champs présents dans le corps sont modifiés."""

    reference: CleanStr | None = Field(default=None, max_length=120)
    title: CleanStr | None = Field(default=None, min_length=3, max_length=2000)
    buyer: CleanStr | None = Field(default=None, max_length=300)
    region: CleanStr | None = Field(default=None, max_length=300)
    execution_location: CleanStr | None = Field(default=None, max_length=300)
    type: TenderType | None = None
    domain: CleanStr | None = Field(default=None, max_length=120)
    estimated_budget: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    deadline: datetime | None = None
    deadline_text: CleanStr | None = Field(default=None, max_length=120)
    source: CleanStr | None = Field(default=None, max_length=200)
    url: CleanStr | None = Field(default=None, max_length=2000)
    dce_url: CleanStr | None = Field(default=None, max_length=2000)
    relevance_score: float | None = Field(default=None, ge=0, le=100)
    relevance_label: CleanStr | None = Field(default=None, max_length=80)
    follow_up: FollowUp | None = None
    notes: CleanStr | None = Field(default=None, max_length=10000)
    company_id: int | None = None

    @field_validator("title", "follow_up")
    @classmethod
    def _not_null(cls, value):
        if value is None:
            raise ValueError("Ce champ ne peut pas être vide.")
        return value

    @field_validator(
        "reference", "buyer", "region", "execution_location", "domain", "deadline_text",
        "source", "url", "dce_url", "relevance_label", "notes",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tender_id: int
    original_name: str
    kind: str
    content_type: str | None = None
    size_bytes: int
    sha256: str
    created_at: datetime


class TenderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int | None = None
    reference: str | None = None
    title: str
    buyer: str | None = None
    region: str | None = None
    execution_location: str | None = None
    type: str | None = None
    domain: str | None = None
    estimated_budget: Decimal | None = None
    deadline: datetime | None = None
    deadline_text: str | None = None
    source: str | None = None
    url: str | None = None
    dce_url: str | None = None
    relevance_score: float | None = None
    relevance_label: str | None = None
    follow_up: str
    notes: str | None = None
    extra: dict | None = None
    documents_count: int = 0
    created_at: datetime
    updated_at: datetime


class TenderFacets(BaseModel):
    domains: list[str]
    regions: list[str]
    types: list[str]
    sources: list[str]


class TenderImportRequest(BaseModel):
    """Import en lot au format du module A (`enriched_tenders` / `live_enriched_tenders`)."""

    items: list[dict] = Field(min_length=1, max_length=1000)
    company_id: int | None = None
    on_conflict: Literal["update", "skip"] = "update"


class ImportIssue(BaseModel):
    index: int
    reference: str | None = None
    message: str


class TenderImportResult(BaseModel):
    created: int
    updated: int
    skipped: int
    errors: list[ImportIssue]
    warnings: list[ImportIssue]


# --------------------------------------------------------------------------
# Tableau de bord
# --------------------------------------------------------------------------


class CountByLabel(BaseModel):
    label: str
    count: int


class TenderBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str | None = None
    title: str
    buyer: str | None = None
    deadline: datetime | None = None
    follow_up: str
    relevance_score: float | None = None
    estimated_budget: Decimal | None = None


class DashboardStats(BaseModel):
    companies_count: int
    tenders_count: int
    documents_count: int
    active_tenders_count: int
    average_relevance: float | None
    pipeline_budget: Decimal
    by_follow_up: list[CountByLabel]
    by_type: list[CountByLabel]
    by_domain: list[CountByLabel]
    upcoming_deadlines: list[TenderBrief]
    recent_tenders: list[TenderBrief]
