import os

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func, true

from app.database import Base

MODULE_C_EMBED_DIM = int(os.getenv("MODULE_C_EMBED_DIM", "1024"))


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    # Toujours stocké en minuscules (normalisé par les schémas et la migration 0002).
    email = Column(String(150), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="user")
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("uq_users_email_lower", func.lower(email), unique=True),
    )


class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True, index=True)
    # Propriétaire (utilisateur M7). Nullable côté base pour les lignes créées
    # avant la migration 0002 ; la migration les rattache au premier utilisateur.
    owner_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name = Column(String(150), nullable=False)
    email = Column(String(150))
    description = Column(Text)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class Tender(Base):
    """Appel d'offres suivi par un utilisateur.

    Les champs reprennent le format produit par le module A
    (`module_A/data/processed/*.json`) ; l'import est fait via l'API
    (`POST /tenders/import`), sans dépendance de code avec le module A.
    """

    __tablename__ = "tenders"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reference = Column(String(120))
    title = Column(Text, nullable=False)
    buyer = Column(String(300))
    region = Column(String(300))
    execution_location = Column(String(300))
    type = Column(String(30))  # travaux | fournitures | services | NULL
    domain = Column(String(120))
    estimated_budget = Column(Numeric(16, 2))
    deadline = Column(DateTime(timezone=True))
    deadline_text = Column(String(120))  # valeur brute fournie par la source
    source = Column(String(200))
    url = Column(Text)
    dce_url = Column(Text)
    relevance_score = Column(Float)  # 0-100 (module A)
    relevance_label = Column(String(80))  # statut brut du module A
    follow_up = Column(String(30), nullable=False, default="a_etudier", server_default="a_etudier")
    notes = Column(Text)
    extra = Column(JSON)  # champs source non modélisés (dépôt provisoire, etc.)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    documents = relationship(
        "TenderDocument", back_populates="tender", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint("owner_id", "reference", name="uq_tenders_owner_reference"),
        Index("ix_tenders_owner_follow_up", "owner_id", "follow_up"),
        Index("ix_tenders_owner_deadline", "owner_id", "deadline"),
    )


class TenderDocument(Base):
    """Document du DCE (RC, CPS, AE, BPDE, annexes) rattaché à un appel d'offres."""

    __tablename__ = "tender_documents"

    id = Column(Integer, primary_key=True, index=True)
    tender_id = Column(
        Integer, ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_name = Column(String(255), nullable=False)
    stored_name = Column(String(80), nullable=False, unique=True)
    kind = Column(String(20), nullable=False, default="ANNEXES", server_default="ANNEXES")
    content_type = Column(String(120))
    size_bytes = Column(BigInteger, nullable=False)
    sha256 = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    tender = relationship("Tender", back_populates="documents")


# ============================================================================
# Module C – Génération intelligente de Mémoires Techniques (RAG + pgvector)
# ============================================================================


class CompanyDocument(Base):
    """Document de référence entreprise (SOURCE 2) : CV, références, matériel, PAQ, anciens mémoires."""

    __tablename__ = "company_documents"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_name = Column(String(255), nullable=False)
    stored_name = Column(String(120), nullable=False, unique=True)
    doc_type = Column(String(40), nullable=False, default="autre", server_default="autre")
    content_type = Column(String(120))
    size_bytes = Column(BigInteger, nullable=False)
    sha256 = Column(String(64), nullable=False)
    page_count = Column(Integer, nullable=False, default=0, server_default="0")
    language = Column(String(16), nullable=False, default="fr", server_default="fr")
    anonymized = Column(Boolean, nullable=False, default=False, server_default="false")
    anonymization_stats = Column(JSONB)
    metadata_json = Column(JSONB)
    index_status = Column(String(20), nullable=False, default="pending", server_default="pending")
    index_error = Column(Text)
    chunk_count = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    chunks = relationship(
        "DocumentChunkRecord",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("ix_company_documents_owner_company_type", "owner_id", "company_id", "doc_type"),
        Index("ix_company_documents_owner_status", "owner_id", "index_status"),
    )


class DocumentChunkRecord(Base):
    """Chunk indexé avec vecteur pgvector + tsvector français pour la recherche hybride (C.2/C.3)."""

    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    chunk_uid = Column(String(64), nullable=False, unique=True)
    document_id = Column(
        Integer, ForeignKey("company_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_name = Column(String(255), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    doc_type = Column(String(40), nullable=False)
    section_title = Column(String(300))
    page_start = Column(Integer, nullable=False)
    page_end = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    token_count = Column(Integer, nullable=False)
    metadata_json = Column(JSONB)
    embedding = Column(Vector(MODULE_C_EMBED_DIM))
    tsv = Column(
        TSVECTOR,
        Computed("to_tsvector('french', coalesce(section_title, '') || ' ' || text)", persisted=True),
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    document = relationship("CompanyDocument", back_populates="chunks")

    __table_args__ = (
        Index("ix_document_chunks_owner_company_type", "owner_id", "company_id", "doc_type"),
        Index("ix_document_chunks_tsv", "tsv", postgresql_using="gin"),
    )


class DCERequirementsSnapshot(Base):
    """Instantané validé d'une analyse Module B (`DCEExtraction`) rattachée à un appel d'offres."""

    __tablename__ = "dce_requirements_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    tender_id = Column(
        Integer, ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source = Column(String(30), nullable=False, default="module_b_json", server_default="module_b_json")
    ref_consultation = Column(String(80))
    raw_extraction = Column(JSONB, nullable=False)
    normalized_requirements = Column(JSONB, nullable=False)
    alerts = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Proposal(Base):
    """Mémoire technique en préparation pour un appel d'offres et une entreprise."""

    __tablename__ = "proposals"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tender_id = Column(
        Integer, ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_id = Column(
        Integer, ForeignKey("dce_requirements_snapshots.id", ondelete="SET NULL"), nullable=True
    )
    title = Column(String(300), nullable=False)
    status = Column(String(30), nullable=False, default="draft", server_default="draft")
    current_version = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    sections = relationship(
        "ProposalSection",
        back_populates="proposal",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    versions = relationship(
        "ProposalVersion",
        back_populates="proposal",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    verifications = relationship(
        "VerificationReportRecord",
        back_populates="proposal",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("ix_proposals_owner_tender", "owner_id", "tender_id"),
    )


class ProposalSection(Base):
    """Section individuelle éditable d'un mémoire technique avec traçabilité des sources."""

    __tablename__ = "proposal_sections"

    id = Column(Integer, primary_key=True, index=True)
    proposal_id = Column(
        Integer, ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_key = Column(String(40), nullable=False)
    title = Column(String(200), nullable=False)
    order_index = Column(Integer, nullable=False)
    content_markdown = Column(Text, nullable=False, default="", server_default="")
    status = Column(String(20), nullable=False, default="empty", server_default="empty")
    sources_json = Column(JSONB)
    requirements_addressed = Column(JSONB)
    missing_info = Column(JSONB)
    generation_meta = Column(JSONB)
    is_edited = Column(Boolean, nullable=False, default=False, server_default="false")
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    proposal = relationship("Proposal", back_populates="sections")

    __table_args__ = (
        UniqueConstraint("proposal_id", "section_key", name="uq_proposal_sections_key"),
    )


class ProposalVersion(Base):
    """Version figée d'un mémoire technique (instantané JSON + fichier DOCX exporté)."""

    __tablename__ = "proposal_versions"

    id = Column(Integer, primary_key=True, index=True)
    proposal_id = Column(
        Integer, ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number = Column(Integer, nullable=False)
    label = Column(String(200))
    sections_snapshot = Column(JSONB, nullable=False)
    verification_snapshot = Column(JSONB)
    docx_stored_name = Column(String(120))
    docx_size_bytes = Column(BigInteger)
    docx_sha256 = Column(String(64))
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    proposal = relationship("Proposal", back_populates="versions")

    __table_args__ = (
        UniqueConstraint("proposal_id", "version_number", name="uq_proposal_versions_num"),
    )


class VerificationReportRecord(Base):
    """Rapport de contrôle qualité (C.6) : couverture exigences, preuves, hallucinations, alertes."""

    __tablename__ = "verification_reports"

    id = Column(Integer, primary_key=True, index=True)
    proposal_id = Column(
        Integer, ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_key = Column(String(40), nullable=True)
    coverage_score = Column(Float, nullable=False, default=0.0, server_default="0")
    faithfulness_score = Column(Float, nullable=False, default=0.0, server_default="0")
    covered_requirements = Column(JSONB)
    partial_requirements = Column(JSONB)
    uncovered_requirements = Column(JSONB)
    unsupported_claims = Column(JSONB)
    warnings = Column(JSONB)
    sources_summary = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    proposal = relationship("Proposal", back_populates="verifications")

