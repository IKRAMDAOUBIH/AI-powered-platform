"""Contrats de données Pydantic du Module C.

Ces schémas assurent une traçabilité stricte de bout en bout :
- Exigences issues du Module B (fichier DCE, numéro de page, extrait, vérification).
- Documents d'entreprise (SOURCE 2) extraits, classifiés, enrichis et anonymisés (C.1).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Constantes métier partagées
# ---------------------------------------------------------------------------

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

PROPOSAL_SECTIONS: tuple[tuple[ProposalSectionKey, str], ...] = (
    ("presentation_entreprise", "Présentation de l'entreprise et références"),
    ("comprehension_besoin", "Compréhension du besoin et contexte du marché"),
    ("methodologie", "Méthodologie d'exécution et solution technique"),
    ("organisation_projet", "Organisation du projet et gouvernance"),
    ("moyens_humains", "Moyens humains et équipe dédiée"),
    ("moyens_materiels", "Moyens matériels et équipements"),
    ("planning", "Planning prévisionnel et délais d'exécution"),
    ("assurance_qualite", "Démarche d'assurance qualité"),
    ("securite_risques", "Sécurité, HSE et gestion des risques"),
)

RequirementCategory = Literal[
    "piece_offre_technique",
    "piece_technique",
    "piece_administrative",
    "piece_financiere",
    "qualification",
    "references",
    "capacite_financiere",
    "clause_eliminatoire",
    "delai",
    "penalite",
    "jugement",
    "obligation_cps",
]


# ---------------------------------------------------------------------------
# Intégration Module B -> Module C
# ---------------------------------------------------------------------------


class SourceRef(BaseModel):
    """Référence de traçabilité vers une page précise d'un document."""

    file: Optional[str] = None
    page: Optional[int] = Field(None, ge=1)
    excerpt: Optional[str] = None
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    verified: bool = False


class NormalizedRequirement(BaseModel):
    """Exigence normalisée issue d'une `DCEExtraction` du Module B."""

    id: str = Field(..., description="Identifiant stable dans le snapshot, ex. REQ-001")
    category: RequirementCategory
    text: str
    mandatory: bool = True
    when: Optional[Literal["depot", "attributaire"]] = None
    target_sections: list[ProposalSectionKey] = Field(default_factory=list)
    source: SourceRef = Field(default_factory=SourceRef)
    technical_scope: bool = Field(
        True,
        description="True si l'exigence doit être adressée dans le mémoire technique",
    )


class BpuChapterSummary(BaseModel):
    """Synthèse d'un chapitre du BPU / Détail Estimatif (évite de saturer les prompts)."""

    prefix: str
    item_count: int = Field(..., ge=1)
    sample_designations: list[str] = Field(default_factory=list)
    pages: list[int] = Field(default_factory=list)


class TenderContext(BaseModel):
    """Contexte consolidé d'un appel d'offres (Modules A/M7 + Module B)."""

    reference: Optional[str] = None
    ref_consultation: Optional[str] = None
    buyer: Optional[str] = None
    title: Optional[str] = None
    domain: Optional[str] = None
    tender_type: Optional[str] = None
    region: Optional[str] = None
    execution_location: Optional[str] = None
    estimated_budget_mad: Optional[float] = None
    provisional_deposit_mad: Optional[float] = None
    execution_delay_days: Optional[int] = None
    submission_deadline: Optional[str] = None
    judgment_mode: Optional[str] = None
    judgment_formula: Optional[str] = None
    gonogo_decision: Optional[str] = None
    gonogo_score: Optional[int] = None
    dce_files: list[str] = Field(default_factory=list)
    bpu_item_count: int = 0
    bpu_chapters: list[BpuChapterSummary] = Field(default_factory=list)
    alerts: list[str] = Field(default_factory=list)
    attention_points: list[str] = Field(default_factory=list)


class NormalizedDCEAnalysis(BaseModel):
    """Sortie normalisée de `integration_b.py` prête pour les prompts et C.6."""

    context: TenderContext
    requirements: list[NormalizedRequirement] = Field(default_factory=list)
    administrative_checklist: list[NormalizedRequirement] = Field(default_factory=list)
    unverified_requirement_ids: list[str] = Field(default_factory=list)

    def requirements_for_section(self, section_key: ProposalSectionKey) -> list[NormalizedRequirement]:
        """Retourne les exigences techniques routées vers une section donnée."""
        return [r for r in self.requirements if section_key in r.target_sections]


# ---------------------------------------------------------------------------
# C.1 – Collecte et prétraitement des documents d'entreprise (SOURCE 2)
# ---------------------------------------------------------------------------


class ExtractedPage(BaseModel):
    """Une page (réelle PDF ou logique DOCX) extraite avec traçabilité."""

    file: str
    page: int = Field(..., ge=1)
    text: str
    method: Literal["native", "ocr", "docx"]
    tables: list[list[list[str]]] = Field(default_factory=list)


class ClassificationResult(BaseModel):
    """Résultat de la classification automatique d'un document d'entreprise."""

    doc_type: CompanyDocType
    confidence: float = Field(..., ge=0.0, le=1.0)
    matched_signals: list[str] = Field(default_factory=list)
    overridden: bool = False


class DocumentMetadata(BaseModel):
    """Métadonnées extraites d'un document de référence entreprise."""

    title: Optional[str] = None
    original_name: str
    file_extension: Literal[".pdf", ".docx"]
    size_bytes: int = Field(..., ge=0)
    sha256: str
    page_count: int = Field(..., ge=0)
    word_count: int = Field(..., ge=0)
    table_count: int = Field(..., ge=0)
    language: Literal["fr", "ar", "en", "mixed", "unknown"] = "fr"
    years_mentioned: list[int] = Field(default_factory=list)
    certifications_mentioned: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    extracted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AnonymizationStats(BaseModel):
    """Compteurs d'éléments personnels masqués (sans jamais journaliser les valeurs brutes)."""

    enabled: bool = False
    mask_names: bool = False
    counts: dict[str, int] = Field(default_factory=dict)

    @property
    def total_masked(self) -> int:
        return sum(self.counts.values())


class PreprocessedDocument(BaseModel):
    """Document d'entreprise prêt pour le chunking et l'indexation (C.2)."""

    document_uid: str
    company_id: Optional[int] = None
    original_name: str
    source_path: Optional[str] = None
    classification: ClassificationResult
    metadata: DocumentMetadata
    anonymization: AnonymizationStats
    pages: list[ExtractedPage] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages if p.text.strip())


# ---------------------------------------------------------------------------
# C.2 – Chunking, embeddings et indexation vectorielle
# ---------------------------------------------------------------------------


class DocumentChunk(BaseModel):
    """Un morceau de texte issu d'un document d'entreprise avec toute sa traçabilité."""

    chunk_uid: str
    document_uid: str
    document_id: Optional[int] = Field(None, description="ID PostgreSQL dans company_documents (si persisté)")
    company_id: Optional[int] = None
    owner_id: Optional[int] = None
    document_name: str
    doc_type: CompanyDocType
    chunk_index: int = Field(..., ge=0)
    section_title: Optional[str] = None
    page_start: int = Field(..., ge=1)
    page_end: int = Field(..., ge=1)
    text: str
    token_count: int = Field(..., ge=1)
    metadata: dict = Field(default_factory=dict)


class IndexedDocumentResult(BaseModel):
    """Résumé retourné après indexation complète d'un document (C.2)."""

    document_uid: str
    document_id: Optional[int] = None
    document_name: str
    doc_type: CompanyDocType
    chunk_count: int = Field(..., ge=0)
    embedding_model: str
    embedding_dim: int = Field(..., ge=1)
    duration_ms: float = Field(..., ge=0.0)


class SearchHit(BaseModel):
    """Résultat de recherche retourné par le VectorStore / Retriever (C.2 / C.3)."""

    chunk: DocumentChunk
    score_semantic: float = 0.0
    score_lexical: float = 0.0
    score_final: float = 0.0


# ---------------------------------------------------------------------------
# C.3 – Système de recherche intelligent (Retrieval hybride + citations)
# ---------------------------------------------------------------------------


class RetrievalFilters(BaseModel):
    """Filtres applicables à la recherche dans le corpus entreprise."""

    owner_id: Optional[int] = None
    company_id: Optional[int] = None
    doc_types: Optional[list[CompanyDocType]] = None
    document_ids: Optional[list[int]] = None
    min_year: Optional[int] = Field(None, ge=1990, le=2050)
    required_certifications: Optional[list[str]] = None
    language: Optional[Literal["fr", "ar", "en", "mixed"]] = None


class RetrievedEvidence(BaseModel):
    """Extrait sourcé et numéroté (`[S1]`, `[S2]`…) prêt à être injecté dans un prompt C.4/C.5."""

    citation_id: str = Field(..., description="Étiquette de citation, ex. S1, S2")
    chunk_uid: str
    document_uid: str
    document_id: Optional[int] = None
    document_name: str
    doc_type: CompanyDocType
    section_title: Optional[str] = None
    page_start: int = Field(..., ge=1)
    page_end: int = Field(..., ge=1)
    text: str
    excerpt: str = Field(..., description="Court extrait lisible pour affichage UI / audit")
    score_semantic: float = 0.0
    score_lexical: float = 0.0
    score_final: float = 0.0
    metadata: dict = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    """Sortie complète d'une recherche C.3 avec métriques, traçabilité et avertissements."""

    query: str
    section_key: Optional[ProposalSectionKey] = None
    hybrid_used: bool = True
    fallback_used: bool = False
    evidences: list[RetrievedEvidence] = Field(default_factory=list)
    total_candidates: int = 0
    filtered_out_low_score: int = 0
    duration_ms: float = 0.0
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# C.4 / C.5 – Prompts et génération RAG
# ---------------------------------------------------------------------------


class PromptBundle(BaseModel):
    """Prompt complet envoyé au LLM pour une section, avec ce qu'il contient réellement."""

    section_key: ProposalSectionKey
    system: str
    user: str
    citation_ids: list[str] = Field(default_factory=list, description="Sources [Sx] effectivement injectées")
    requirement_ids: list[str] = Field(default_factory=list, description="Exigences REQ-xxx injectées")
    truncated_evidence_ids: list[str] = Field(default_factory=list)
    omitted_requirement_ids: list[str] = Field(default_factory=list)

    @property
    def total_chars(self) -> int:
        return len(self.system) + len(self.user)


class SourceCitation(BaseModel):
    """Source d'entreprise mise à disposition d'une section (citable par `[Sx]`)."""

    citation_id: str
    chunk_uid: str
    document_id: Optional[int] = None
    document_name: str
    doc_type: CompanyDocType
    section_title: Optional[str] = None
    page_start: int = Field(..., ge=1)
    page_end: int = Field(..., ge=1)
    excerpt: str
    text: str = Field("", description="Texte complet de l'extrait (sert au contrôle qualité C.6)")
    score_final: float = 0.0


class MissingInfoItem(BaseModel):
    """Information explicitement signalée comme absente des documents de l'entreprise."""

    text: str
    requirement_ids: list[str] = Field(default_factory=list)


class LLMUsage(BaseModel):
    model: str
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    duration_ms: float = 0.0
    load_duration_ms: Optional[float] = None
    prompt_eval_duration_ms: Optional[float] = None
    eval_duration_ms: Optional[float] = None
    tokens_per_sec: Optional[float] = None


SectionStatus = Literal["generated", "generated_without_evidence", "skeleton_no_evidence", "edited", "error"]


class GeneratedSection(BaseModel):
    """Section du Mémoire Technique générée (ou éditée) avec toute sa traçabilité."""

    section_key: ProposalSectionKey
    title: str
    content_markdown: str
    status: SectionStatus
    is_edited: bool = False
    available_sources: list[SourceCitation] = Field(default_factory=list)
    cited_source_ids: list[str] = Field(default_factory=list)
    invalid_citations: list[str] = Field(default_factory=list)
    requirements_targeted: list[str] = Field(default_factory=list)
    requirements_addressed: list[str] = Field(default_factory=list)
    missing_info: list[MissingInfoItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    generation_meta: dict = Field(default_factory=dict)

    @property
    def cited_sources(self) -> list[SourceCitation]:
        ids = set(self.cited_source_ids)
        return [s for s in self.available_sources if s.citation_id in ids]


# ---------------------------------------------------------------------------
# C.6 – Contrôle qualité, couverture des exigences et anti-hallucination
# ---------------------------------------------------------------------------


class RequirementCoverageItem(BaseModel):
    """Évaluation de la couverture d'une exigence Module B par les sections générées."""

    requirement_id: str
    category: RequirementCategory
    text: str
    mandatory: bool = True
    status: Literal["covered", "partial", "uncovered"]
    matched_sections: list[ProposalSectionKey] = Field(default_factory=list)
    supporting_citations: list[str] = Field(default_factory=list)
    source_file: Optional[str] = None
    source_page: Optional[int] = None
    dce_verified: bool = False
    reason: str


class UnsupportedClaim(BaseModel):
    """Affirmation sensible ou chiffre non retrouvé dans les sources (hallucination potentielle)."""

    section_key: ProposalSectionKey
    claim_type: Literal[
        "invalid_citation",
        "ungrounded_certification",
        "ungrounded_number",
        "ungrounded_table_quantity",
        "ungrounded_entity",
        "consistency_conflict",
        "unverified_statement",
    ]
    severity: Literal["high", "medium"]
    claim_text: str
    reason: str


class SupportingSourceSummary(BaseModel):
    """Synthèse d'une source entreprise effectivement utilisée comme preuve dans le mémoire."""

    document_name: str
    doc_type: CompanyDocType
    pages: list[int] = Field(default_factory=list)
    citation_ids: list[str] = Field(default_factory=list)
    sections_used_in: list[ProposalSectionKey] = Field(default_factory=list)


class VerificationWarning(BaseModel):
    """Avertissement explicite nécessitant une validation humaine avant dépôt."""

    code: str
    severity: Literal["high", "medium", "info"]
    section_key: Optional[ProposalSectionKey] = None
    message: str


class VerificationReport(BaseModel):
    """Rapport complet de contrôle qualité et de traçabilité (C.6)."""

    section_key: Optional[ProposalSectionKey] = None
    coverage_score: float = Field(0.0, ge=0.0, le=100.0)
    faithfulness_score: float = Field(100.0, ge=0.0, le=100.0)
    covered_requirements: list[RequirementCoverageItem] = Field(default_factory=list)
    partial_requirements: list[RequirementCoverageItem] = Field(default_factory=list)
    uncovered_requirements: list[RequirementCoverageItem] = Field(default_factory=list)
    supporting_sources: list[SupportingSourceSummary] = Field(default_factory=list)
    missing_info: list[MissingInfoItem] = Field(default_factory=list)
    unsupported_claims: list[UnsupportedClaim] = Field(default_factory=list)
    warnings: list[VerificationWarning] = Field(default_factory=list)
    llm_check_used: bool = False
    metrics: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# C.7 – Génération DOCX et gestion des versions
# ---------------------------------------------------------------------------


class DocxExportResult(BaseModel):
    """Résultat de la génération d'un fichier Word (.docx) de Mémoire Technique."""

    file_path: str
    filename: str
    size_bytes: int = Field(..., ge=0)
    sha256: str
    version_number: int = Field(..., ge=1)
    sections_included: int = Field(..., ge=0)
    missing_info_count: int = Field(0, ge=0)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProposalVersionSnapshot(BaseModel):
    """Instantané versionné complet d'un Mémoire Technique (sections + audit + DOCX)."""

    version_number: int = Field(..., ge=1)
    label: Optional[str] = None
    sections: dict[ProposalSectionKey, GeneratedSection] = Field(default_factory=dict)
    verification: Optional[VerificationReport] = None
    docx_export: Optional[DocxExportResult] = None
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))




