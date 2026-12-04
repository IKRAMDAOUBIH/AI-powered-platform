"""M7 : propriétaire des entreprises, appels d'offres, documents DCE, e-mails normalisés.

* users      : is_active, updated_at, e-mails en minuscules + index unique lower(email)
* companies  : owner_id (FK users), updated_at ; lignes orphelines rattachées au
               premier utilisateur (plus petit id) s'il en existe
* tenders, tender_documents : nouvelles tables

Revision ID: 0002_m7_domain
Revises: 0001_baseline
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_m7_domain"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # --- users ---------------------------------------------------------------
    duplicates = bind.execute(
        sa.text("SELECT lower(email) FROM users GROUP BY lower(email) HAVING count(*) > 1")
    ).fetchall()
    if duplicates:
        emails = ", ".join(row[0] for row in duplicates)
        raise RuntimeError(
            "Migration interrompue : des comptes ne diffèrent que par la casse de l'e-mail "
            f"({emails}). Fusionnez ou supprimez les doublons puis relancez."
        )

    op.add_column(
        "users",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column("users", sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()))
    op.execute("UPDATE users SET email = lower(email) WHERE email <> lower(email)")
    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)

    # --- companies -----------------------------------------------------------
    op.add_column("companies", sa.Column("owner_id", sa.Integer(), nullable=True))
    op.add_column("companies", sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()))
    op.create_foreign_key(
        "fk_companies_owner_id_users", "companies", "users", ["owner_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index("ix_companies_owner_id", "companies", ["owner_id"])
    op.execute(
        "UPDATE companies SET owner_id = (SELECT min(id) FROM users) WHERE owner_id IS NULL"
    )

    # --- tenders -------------------------------------------------------------
    op.create_table(
        "tenders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="SET NULL")),
        sa.Column("reference", sa.String(120)),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("buyer", sa.String(300)),
        sa.Column("region", sa.String(300)),
        sa.Column("execution_location", sa.String(300)),
        sa.Column("type", sa.String(30)),
        sa.Column("domain", sa.String(120)),
        sa.Column("estimated_budget", sa.Numeric(16, 2)),
        sa.Column("deadline", sa.DateTime(timezone=True)),
        sa.Column("deadline_text", sa.String(120)),
        sa.Column("source", sa.String(200)),
        sa.Column("url", sa.Text()),
        sa.Column("dce_url", sa.Text()),
        sa.Column("relevance_score", sa.Float()),
        sa.Column("relevance_label", sa.String(80)),
        sa.Column("follow_up", sa.String(30), nullable=False, server_default="a_etudier"),
        sa.Column("notes", sa.Text()),
        sa.Column("extra", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("owner_id", "reference", name="uq_tenders_owner_reference"),
    )
    op.create_index("ix_tenders_id", "tenders", ["id"])
    op.create_index("ix_tenders_owner_id", "tenders", ["owner_id"])
    op.create_index("ix_tenders_company_id", "tenders", ["company_id"])
    op.create_index("ix_tenders_owner_follow_up", "tenders", ["owner_id", "follow_up"])
    op.create_index("ix_tenders_owner_deadline", "tenders", ["owner_id", "deadline"])

    # --- tender_documents ----------------------------------------------------
    op.create_table(
        "tender_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tender_id", sa.Integer(), sa.ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("stored_name", sa.String(80), nullable=False, unique=True),
        sa.Column("kind", sa.String(20), nullable=False, server_default="ANNEXES"),
        sa.Column("content_type", sa.String(120)),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_tender_documents_id", "tender_documents", ["id"])
    op.create_index("ix_tender_documents_tender_id", "tender_documents", ["tender_id"])
    op.create_index("ix_tender_documents_owner_id", "tender_documents", ["owner_id"])


def downgrade() -> None:
    op.drop_table("tender_documents")
    op.drop_table("tenders")

    op.drop_index("ix_companies_owner_id", table_name="companies")
    op.drop_constraint("fk_companies_owner_id_users", "companies", type_="foreignkey")
    op.drop_column("companies", "updated_at")
    op.drop_column("companies", "owner_id")

    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_column("users", "updated_at")
    op.drop_column("users", "is_active")
    # Les e-mails normalisés en minuscules ne sont pas restaurés (information perdue).
