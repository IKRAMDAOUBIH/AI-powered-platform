"""Schéma JSON commun du module B (contrat à publier aux membres 3, 4, 5 et 7).

Chaque champ extrait garde sa valeur, sa page source, un extrait et une confiance.
"""
from __future__ import annotations
from typing import Generic, Literal, Optional, TypeVar
from pydantic import BaseModel, Field, field_validator

T = TypeVar("T")


class Sourced(BaseModel, Generic[T]):
    value: Optional[T] = None
    page: Optional[int] = Field(None, description="Numéro de page dans le fichier source")
    file: Optional[str] = None
    excerpt: Optional[str] = Field(None, description="Phrase exacte du DCE qui justifie la valeur")
    confidence: float = Field(0.0, ge=0, le=1)
    verified: bool = Field(False, description="True si l'extrait a été retrouvé dans la page citée")


class Caution(BaseModel):
    montant_mad: Optional[float] = Field(None, ge=0)
    validite_jours: Optional[int] = Field(None, ge=0)


class Piece(BaseModel):
    dossier: Literal["administratif", "technique", "additif", "offre_technique", "offre_financiere"]
    intitule: str
    obligatoire: bool = True
    quand: Literal["depot", "attributaire"] = Field("depot", description="« attributaire » : pièce exigée seulement du concurrent pressenti (art. 43)")


class ModeJugement(BaseModel):
    type: Literal["moins_disant", "mieux_disant"]
    formule_ponderation: Optional[str] = None


class LigneBPU(BaseModel):
    numero: str
    designation: str
    unite: Optional[str] = None
    quantite: Optional[float] = Field(None, ge=0)
    prix_unitaire: Optional[float] = Field(None, ge=0)
    montant_ht: Optional[float] = None
    page: Optional[int] = None
    file: Optional[str] = None

    @field_validator("numero", "designation", mode="before")
    @classmethod
    def _to_str(cls, v):
        return "" if v is None else str(v).strip()


class Totaux(BaseModel):
    total_ht: Optional[float] = None
    tva_taux: float = 0.20
    tva: Optional[float] = None
    total_ttc: Optional[float] = None
    origine: Literal["document", "calcule"] = "calcule"


class CompanyProfile(BaseModel):
    """Profil entreprise (module 7). Tout est optionnel ; les facteurs sans donnée sont ignorés."""
    raison_sociale: Optional[str] = None
    capital_mad: Optional[float] = None
    ca_moyen_mad: Optional[float] = Field(None, description="Chiffre d'affaires annuel moyen (3 derniers exercices)")
    capacite_caution_mad: Optional[float] = Field(None, description="Caution maximale que la banque peut émettre")
    agrements: list[str] = []
    secteurs: list[str] = []
    regions: list[str] = []
    budget_min_mad: Optional[float] = None
    budget_max_mad: Optional[float] = None
    references_similaires: Optional[int] = Field(None, ge=0)


class Facteur(BaseModel):
    nom: str
    score: float = Field(ge=0, le=100)
    poids_pct: float
    detail: str


class GoNoGo(BaseModel):
    score: int = Field(ge=0, le=100)
    decision: Literal["GO", "GO_CONDITIONNEL", "NO_GO"]
    profil_utilise: bool
    facteurs: list[Facteur] = []
    bloquants: list[str] = []
    points_attention: list[str] = []


class Stats(BaseModel):
    fichiers: list[str] = []
    duree_lecture_s: float = 0.0
    duree_llm_s: float = 0.0
    pages: int = 0
    pages_ocr: int = 0
    duree_s: float = 0.0
    bpu_methode: Optional[str] = None


class DCEExtraction(BaseModel):
    reference: Optional[str] = None
    acheteur: Optional[str] = None
    objet: Optional[str] = None
    estimation_mad: Sourced[float] = Field(default_factory=Sourced[float])
    caution_provisoire: Sourced[Caution] = Field(default_factory=Sourced[Caution])
    delai_execution_jours: Sourced[int] = Field(default_factory=Sourced[int])
    date_limite_remise: Sourced[str] = Field(default_factory=Sourced[str], description="ISO 8601 : AAAA-MM-JJ[THH:MM]")
    mode_jugement: Sourced[ModeJugement] = Field(default_factory=Sourced[ModeJugement])
    pieces: list[Sourced[Piece]] = []
    clauses_eliminatoires: list[Sourced[str]] = []
    penalites_retard: Sourced[str] = Field(default_factory=Sourced[str])
    qualifications_exigees: list[Sourced[str]] = []
    ca_minimum_mad: Sourced[float] = Field(default_factory=Sourced[float])
    references_exigees: Sourced[str] = Field(default_factory=Sourced[str])
    bpu: list[LigneBPU] = []
    detail_estimatif: list[LigneBPU] = []
    totaux_detail_estimatif: Optional[Totaux] = None
    alertes: list[str] = Field([], description="Incohérences détectées (contrôles de cohérence)")
    gonogo: Optional[GoNoGo] = None
    synthese: Optional[str] = Field(None, description="Synthèse d'une page (Markdown)")
    autres_champs: Optional[dict] = Field(None, description="Champs extraits par le LLM hors schéma (retenue de garantie...), non contrôlés")
    avis: Optional[dict] = Field(None, description="Avis d'origine (module A) : id, URLs, pertinence, région...")
    stats: Stats = Field(default_factory=Stats)
