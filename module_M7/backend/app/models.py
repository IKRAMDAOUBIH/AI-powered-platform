from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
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
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func, true

from app.database import Base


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
