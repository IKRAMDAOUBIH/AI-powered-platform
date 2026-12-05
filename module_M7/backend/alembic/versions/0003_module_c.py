"""Module C : corpus entreprise, chunks pgvector + FTS français, snapshots B, mémoires et versions.

Tables ajoutées (sans modifier aucune table existante M7) :
* company_documents
* document_chunks (+ extension pgvector, index HNSW cosinus, colonne tsvector + index GIN)
* dce_requirements_snapshots
* proposals, proposal_sections, proposal_versions, verification_reports

Revision ID: 0003_module_c
Revises: 0002_m7_domain
"""

import os

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "0003_module_c"
down_revision = "0002_m7_domain"
branch_labels = None
depends_on = None

EMBED_DIM = int(os.getenv("MODULE_C_EMBED_DIM", "1024"))


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # --- company_documents ---------------------------------------------------
    op.create_table(
        "company_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("stored_name", sa.String(120), nullable=False, unique=True),
        sa.Column("doc_type", sa.String(40), nullable=False, server_default="autre"),
        sa.Column("content_type", sa.String(120)),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("language", sa.String(16), nullable=False, server_default="fr"),
        sa.Column("anonymized", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("anonymization_stats", postgresql.JSONB()),
        sa.Column("metadata_json", postgresql.JSONB()),
        sa.Column("index_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("index_error", sa.Text()),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_company_documents_id", "company_documents", ["id"])
    op.create_index("ix_company_documents_owner_id", "company_documents", ["owner_id"])
    op.create_index("ix_company_documents_company_id", "company_documents", ["company_id"])
    op.create_index(
        "ix_company_documents_owner_company_type",
        "company_documents",
        ["owner_id", "company_id", "doc_type"],
    )
    op.create_index("ix_company_documents_owner_status", "company_documents", ["owner_id", "index_status"])

    # --- document_chunks (pgvector + tsvector français) ----------------------
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chunk_uid", sa.String(64), nullable=False, unique=True),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("company_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_name", sa.String(255), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("doc_type", sa.String(40), nullable=False),
        sa.Column("section_title", sa.String(300)),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB()),
        sa.Column("embedding", Vector(EMBED_DIM)),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('french', coalesce(section_title, '') || ' ' || text)", persisted=True),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_document_chunks_id", "document_chunks", ["id"])
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])
    op.create_index("ix_document_chunks_owner_id", "document_chunks", ["owner_id"])
    op.create_index("ix_document_chunks_company_id", "document_chunks", ["company_id"])
    op.create_index(
        "ix_document_chunks_owner_company_type",
        "document_chunks",
        ["owner_id", "company_id", "doc_type"],
    )
    op.create_index("ix_document_chunks_tsv", "document_chunks", ["tsv"], postgresql_using="gin")
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
    )

    # --- dce_requirements_snapshots ------------------------------------------
    op.create_table(
        "dce_requirements_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tender_id", sa.Integer(), sa.ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(30), nullable=False, server_default="module_b_json"),
        sa.Column("ref_consultation", sa.String(80)),
        sa.Column("raw_extraction", postgresql.JSONB(), nullable=False),
        sa.Column("normalized_requirements", postgresql.JSONB(), nullable=False),
        sa.Column("alerts", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_dce_snapshots_tender_id", "dce_requirements_snapshots", ["tender_id"])
    op.create_index("ix_dce_snapshots_owner_id", "dce_requirements_snapshots", ["owner_id"])

    # --- proposals -----------------------------------------------------------
    op.create_table(
        "proposals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tender_id", sa.Integer(), sa.ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Integer(), sa.ForeignKey("dce_requirements_snapshots.id", ondelete="SET NULL")),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_proposals_id", "proposals", ["id"])
    op.create_index("ix_proposals_owner_id", "proposals", ["owner_id"])
    op.create_index("ix_proposals_tender_id", "proposals", ["tender_id"])
    op.create_index("ix_proposals_company_id", "proposals", ["company_id"])
    op.create_index("ix_proposals_owner_tender", "proposals", ["owner_id", "tender_id"])

    # --- proposal_sections ---------------------------------------------------
    op.create_table(
        "proposal_sections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("proposal_id", sa.Integer(), sa.ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_key", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column("content_markdown", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="empty"),
        sa.Column("sources_json", postgresql.JSONB()),
        sa.Column("requirements_addressed", postgresql.JSONB()),
        sa.Column("missing_info", postgresql.JSONB()),
        sa.Column("generation_meta", postgresql.JSONB()),
        sa.Column("is_edited", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("proposal_id", "section_key", name="uq_proposal_sections_key"),
    )
    op.create_index("ix_proposal_sections_proposal_id", "proposal_sections", ["proposal_id"])

    # --- proposal_versions ---------------------------------------------------
    op.create_table(
        "proposal_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("proposal_id", sa.Integer(), sa.ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(200)),
        sa.Column("sections_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("verification_snapshot", postgresql.JSONB()),
        sa.Column("docx_stored_name", sa.String(120)),
        sa.Column("docx_size_bytes", sa.BigInteger()),
        sa.Column("docx_sha256", sa.String(64)),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("proposal_id", "version_number", name="uq_proposal_versions_num"),
    )
    op.create_index("ix_proposal_versions_proposal_id", "proposal_versions", ["proposal_id"])

    # --- verification_reports ------------------------------------------------
    op.create_table(
        "verification_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("proposal_id", sa.Integer(), sa.ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_key", sa.String(40)),
        sa.Column("coverage_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("faithfulness_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("covered_requirements", postgresql.JSONB()),
        sa.Column("partial_requirements", postgresql.JSONB()),
        sa.Column("uncovered_requirements", postgresql.JSONB()),
        sa.Column("unsupported_claims", postgresql.JSONB()),
        sa.Column("warnings", postgresql.JSONB()),
        sa.Column("sources_summary", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_verification_reports_proposal_id", "verification_reports", ["proposal_id"])


def downgrade() -> None:
    op.drop_table("verification_reports")
    op.drop_table("proposal_versions")
    op.drop_table("proposal_sections")
    op.drop_table("proposals")
    op.drop_table("dce_requirements_snapshots")
    op.drop_table("document_chunks")
    op.drop_table("company_documents")
