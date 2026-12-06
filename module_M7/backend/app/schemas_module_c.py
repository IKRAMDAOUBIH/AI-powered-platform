"""Schémas Pydantic de l'API REST Module C (intégrés au Backend M7)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CompanyDocType = Literal[
    "memoire_technique",
    "cv",
    "reference_projet",
    "rh",
    "materiel",
    "methodologie",
    "certification",
    "autre",
]

ProposalSectionKey = Literal[
    "presentation_entreprise",
    "comprehension_besoin",
    "methodologie",
    "organisation_projet",
    "moyens_humains",
    "moyens_materiels",
    "planning",
    "assurance_qualite",
    "securite_risques",
]

IndexStatus = Literal["pending", "indexing", "indexed", "error"]


# ---------------------------------------------------------------------------
# C.1 / C.2 / C.3 : Documents de référence entreprise & recherche hybride
# ---------------------------------------------------------------------------


class CompanyDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    original_name: str
    doc_type: str
    content_type: str | None = None
    size_bytes: int
    sha256: str
    page_count: int
    language: str
    anonymized: bool
    anonymization_stats: dict[str, Any] | None = None
    metadata_json: dict[str, Any] | None = None
    index_status: str
    index_error: str | None = None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class CompanyDocumentUpdate(BaseModel):
    doc_type: CompanyDocType | None = None
    anonymize: bool | None = None


class IndexTriggerRequest(BaseModel):
    company_id: int
    document_ids: list[int] | None = None
    reindex: bool = False
    async_mode: bool = True


class IndexTriggerResponse(BaseModel):
    status: Literal["queued", "completed"]
    documents_targeted: int
    indexed_count: int = 0
    error_count: int = 0
    results: list[dict[str, Any]] = Field(default_factory=list)


class RetrieveRequest(BaseModel):
    company_id: int
    query: str = Field(min_length=2, max_length=2000)
    doc_types: list[CompanyDocType] | None = None
    document_ids: list[int] | None = None
    min_year: int | None = Field(default=None, ge=1990, le=2050)
    required_certifications: list[str] | None = None
    top_k: int = Field(default=6, ge=1, le=25)
    min_score: float | None = Field(default=None, ge=0.0, le=1.0)
    hybrid: bool = True


class RetrieveHitOut(BaseModel):
    citation_id: str
    chunk_uid: str
    document_id: int | None = None
    document_name: str
    doc_type: str
    section_title: str | None = None
    page_start: int
    page_end: int
    excerpt: str
    text: str
    score_semantic: float
    score_lexical: float
    score_final: float


class RetrieveResponse(BaseModel):
    query: str
    hybrid_used: bool
    evidences: list[RetrieveHitOut]
    total_candidates: int
    filtered_out_low_score: int
    duration_ms: float
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Pont Module B -> Snapshot DCE
# ---------------------------------------------------------------------------


class DCESyncRequest(BaseModel):
    mode: Literal["auto", "api", "pipeline"] = "auto"
    no_llm: bool = True


class DCEAnalysisSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tender_id: int
    source: str
    ref_consultation: str | None = None
    context: dict[str, Any]
    requirements: list[dict[str, Any]]
    administrative_checklist: list[dict[str, Any]]
    unverified_requirement_ids: list[str]
    alerts: list[str]
    created_at: datetime


# ---------------------------------------------------------------------------
# C.4 / C.5 / C.6 / C.7 : Propositions techniques, sections, audit, versions
# ---------------------------------------------------------------------------


class ProposalCreate(BaseModel):
    tender_id: int
    company_id: int
    title: str | None = Field(default=None, min_length=3, max_length=300)


class ProposalSectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    proposal_id: int
    section_key: str
    title: str
    order_index: int
    content_markdown: str
    status: str
    sources_json: list[dict[str, Any]] | None = None
    requirements_addressed: list[str] | None = None
    missing_info: list[dict[str, Any]] | None = None
    generation_meta: dict[str, Any] | None = None
    is_edited: bool
    updated_at: datetime


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tender_id: int
    company_id: int
    snapshot_id: int | None = None
    title: str
    status: str
    current_version: int
    created_at: datetime
    updated_at: datetime


class VerificationReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    proposal_id: int
    section_key: str | None = None
    coverage_score: float
    faithfulness_score: float
    covered_requirements: list[dict[str, Any]] | None = None
    partial_requirements: list[dict[str, Any]] | None = None
    uncovered_requirements: list[dict[str, Any]] | None = None
    unsupported_claims: list[dict[str, Any]] | None = None
    warnings: list[dict[str, Any]] | None = None
    sources_summary: list[dict[str, Any]] | None = None
    created_at: datetime


class ProposalDetailOut(ProposalOut):
    sections: list[ProposalSectionOut] = Field(default_factory=list)
    latest_verification: VerificationReportOut | None = None


class ProposalSectionGenerateRequest(BaseModel):
    force_overwrite: bool = False
    top_k: int | None = Field(default=None, ge=1, le=20)
    doc_types: list[CompanyDocType] | None = None
    user_instructions: str | None = Field(default=None, max_length=2000)
    allow_broad_fallback: bool = True


class ProposalGenerateAllRequest(BaseModel):
    force_overwrite: bool = False
    section_keys: list[ProposalSectionKey] | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)
    async_mode: bool = True


class ProposalSectionEditRequest(BaseModel):
    content_markdown: str = Field(max_length=100000)


class VerifyProposalRequest(BaseModel):
    section_key: ProposalSectionKey | None = None
    use_llm: bool = False


class ProposalExportRequest(BaseModel):
    label: str | None = Field(default=None, max_length=200)
    include_verification_summary: bool = True


class ProposalVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    proposal_id: int
    version_number: int
    label: str | None = None
    docx_stored_name: str | None = None
    docx_size_bytes: int | None = None
    docx_sha256: str | None = None
    created_at: datetime
