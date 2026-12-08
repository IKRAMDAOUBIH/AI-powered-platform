"""Schémas du module E (contrôle de conformité anti-rejet).

Entrée : sous-ensemble du DCEExtraction publié par le module B (module_B/schemas.py).
On ne recopie que les champs utiles à E ; les autres champs du JSON de B sont ignorés.
"""
from __future__ import annotations

from datetime import date
from typing import Generic, Literal, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


# ---------- Entrée : sortie du module B ----------

class Sourced(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="ignore")
    value: Optional[T] = None
    page: Optional[int] = None
    file: Optional[str] = None
    excerpt: Optional[str] = None
    confidence: float = 0.0
    verified: bool = False


class Caution(BaseModel):
    model_config = ConfigDict(extra="ignore")
    montant_mad: Optional[float] = Field(None, ge=0)
    validite_jours: Optional[int] = Field(None, ge=0)


class Piece(BaseModel):
    model_config = ConfigDict(extra="ignore")
    dossier: str  # administratif, technique, additif, offre_technique, offre_financiere
    intitule: str
    obligatoire: bool = True
    quand: Literal["depot", "attributaire"] = "depot"


class DCEEntree(BaseModel):
    """Champs du DCEExtraction (module B) utilisés par le module E."""
    model_config = ConfigDict(extra="ignore")
    reference: Optional[str] = None
    acheteur: Optional[str] = None
    objet: Optional[str] = None
    caution_provisoire: Sourced[Caution] = Field(default_factory=Sourced[Caution])
    date_limite_remise: Sourced[str] = Field(default_factory=Sourced[str])
    pieces: list[Sourced[Piece]] = []
    qualifications_exigees: list[Sourced[str]] = []


# ---------- Justificatifs fournis par l'entreprise ----------

class Justificatif(BaseModel):
    """Un document fourni par l'entreprise (avant l'OCR : saisi à la main ou issu d'un JSON)."""
    id_referentiel: str
    fichier: Optional[str] = None
    date_emission: Optional[date] = None
    montant_mad: Optional[float] = None  # pour la caution bancaire (E.4)
    texte: Optional[str] = None          # texte lu par l'OCR (E.3 / E.4)


# ---------- Sortie ----------

StatutValidite = Literal["valide", "expire", "manquant", "date_illisible", "sans_regle"]
StatutChecklist = Literal["conforme", "a_corriger", "manquante", "a_verifier"]


class PieceExigee(BaseModel):
    intitule_dce: str
    dossier: str
    obligatoire: bool
    quand: str
    id_referentiel: Optional[str] = None  # None = non reconnue -> vérification manuelle
    score_rapprochement: float = 0.0
    source_fichier: Optional[str] = None
    source_page: Optional[int] = None
    source_extrait: Optional[str] = None


class ControleValidite(BaseModel):
    statut: StatutValidite
    date_emission: Optional[date] = None
    date_expiration: Optional[date] = None
    motif: str = ""


class ControleCaution(BaseModel):
    statut: Literal["conforme", "a_corriger", "a_verifier"]
    montant_dce_mad: Optional[float] = None
    montant_banque_mad: Optional[float] = None
    reference_trouvee: Optional[bool] = None
    motifs: list[str] = []


class LigneChecklist(BaseModel):
    piece: PieceExigee
    statut: StatutChecklist
    validite: Optional[ControleValidite] = None
    caution: Optional[ControleCaution] = None
    motif: str = ""


class RapportConformite(BaseModel):
    reference: Optional[str] = None
    date_limite_remise: Optional[date] = None
    version_referentiel: str
    lignes_depot: list[LigneChecklist] = []
    lignes_attributaire: list[LigneChecklist] = []
    resume: dict[str, int] = {}
