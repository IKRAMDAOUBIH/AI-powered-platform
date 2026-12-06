"""Schémas Pydantic (contrats d'interface) du Module D : Chiffrage et devis intelligent."""

from __future__ import annotations

from enum import Enum
from typing import Optional
from pydantic import AliasChoices, BaseModel, Field, field_validator


class StatutCoherence(str, Enum):
    """Statut de cohérence entre le montant calculé et le montant déclaré dans le DQE."""

    COHERENT = "COHERENT"
    ECART_DETECTE = "ECART_DETECTE"
    NON_VERIFIE = "NON_VERIFIE"


class StatutPrixReference(str, Enum):
    """Classification d'un prix par rapport au référentiel."""

    CONFORME = "CONFORME"
    SOUS_EVALUE = "SOUS_EVALUE"
    SUR_EVALUE = "SUR_EVALUE"
    PRIX_ANORMALEMENT_BAS = "PRIX_ANORMALEMENT_BAS"
    PRIX_EXCESSIF = "PRIX_EXCESSIF"
    NON_REFERENCE = "NON_REFERENCE"


class NiveauAlerte(str, Enum):
    """Gravité d'une alerte réglementaire."""

    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class LigneBPU(BaseModel):
    """Représentation d'une ligne de BPU ou de détail estimatif (compatible Module B)."""

    numero_prix: str = Field(
        ...,
        validation_alias=AliasChoices("numero_prix", "numero"),
        description="Numéro ou code de l'article (ex: 1.1, 3.1.1, A-01)",
    )
    designation: str = Field(..., min_length=1, description="Libellé de la prestation ou fourniture")
    unite: str = Field(default="U", description="Unité de mesure (m2, m3, ml, U, forfait, jour...)")
    quantite: float = Field(default=0.0, ge=0.0, description="Quantité estimative")
    prix_unitaire_ht: Optional[float] = Field(
        default=None,
        ge=0.0,
        validation_alias=AliasChoices("prix_unitaire_ht", "prix_unitaire"),
        description="Prix unitaire HT saisi ou extrait. Si absent, peut être calculé depuis le coût de revient.",
    )
    montant_ht_declare: Optional[float] = Field(
        default=None,
        ge=0.0,
        validation_alias=AliasChoices("montant_ht_declare", "montant_ht"),
        description="Montant total HT éventuellement déjà présent dans le détail estimatif pour contrôle.",
    )
    lot: str = Field(default="Lot principal", description="Nom ou numéro du lot")
    categorie: str = Field(default="Général", description="Catégorie métier (Génie civil, IT, Services...)")
    cout_revient_unitaire: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Coût de revient unitaire HT utilisé si prix_unitaire_ht est absent",
    )
    frais_generaux_pct: float = Field(default=0.0, ge=0.0, le=200.0)
    marge_pct: float = Field(default=0.0, ge=-50.0, le=500.0)
    tva_taux: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    page: Optional[int] = Field(default=None, description="Numéro de page source (Module B)")
    file: Optional[str] = Field(default=None, description="Fichier source du DCE (Module B)")

    @field_validator("unite", mode="before")
    @classmethod
    def _default_unite(cls, value: Optional[str]) -> str:
        if value is None or not str(value).strip():
            return "U"
        return str(value).strip()

    @field_validator("quantite", mode="before")
    @classmethod
    def _default_quantite(cls, value: Optional[float]) -> float:
        if value is None or value == "":
            return 0.0
        return float(value)


class DocumentBPU(BaseModel):
    """Document BPU / Détail Estimatif structuré."""

    titre: str = Field(default="Devis sans titre")
    devise: str = Field(default="MAD")
    tva_taux_defaut: float = Field(default=20.0, ge=0.0, le=100.0)
    remise_globale_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    lignes: list[LigneBPU] = Field(default_factory=list)
    source_format: str = Field(default="json")
    avertissements_lecture: list[str] = Field(default_factory=list)


class LigneCalculee(BaseModel):
    """Ligne après calcul des montants et contrôle de cohérence."""

    numero_prix: str
    designation: str
    unite: str
    quantite: float
    lot: str
    categorie: str
    prix_unitaire_ht: float
    montant_ht: float
    tva_taux: float
    montant_tva: float
    montant_ttc: float
    montant_ht_declare: Optional[float] = None
    ecart_declare_ht: Optional[float] = None
    statut_coherence: StatutCoherence = StatutCoherence.NON_VERIFIE


class SousTotalLot(BaseModel):
    """Sous-total agrégé par lot."""

    lot: str
    nombre_lignes: int
    total_ht: float
    total_tva: float
    total_ttc: float


class ResultatChiffrage(BaseModel):
    """Résultat complet du calcul d'un devis."""

    titre: str
    devise: str
    lignes: list[LigneCalculee]
    sous_totaux_lots: list[SousTotalLot]
    total_ht_brut: float
    remise_globale_pct: float
    montant_remise_ht: float
    total_ht_net: float
    total_tva: float
    total_ttc: float
    anomalies_calcul: list[str] = Field(default_factory=list)


class PrixReference(BaseModel):
    """Entrée du référentiel des prix."""

    code: str
    designation: str
    unite: str
    prix_reference_ht: float = Field(..., ge=0.0)
    prix_min_ht: Optional[float] = Field(default=None, ge=0.0)
    prix_max_ht: Optional[float] = Field(default=None, ge=0.0)
    categorie: str = "Général"
    source: str = "Historique interne"


class ComparaisonLigneReference(BaseModel):
    """Résultat de comparaison d'une ligne avec le prix de référence."""

    numero_prix: str
    designation: str
    unite: str
    quantite: float
    prix_unitaire_ht: float
    prix_reference_ht: Optional[float] = None
    code_reference: Optional[str] = None
    designation_reference: Optional[str] = None
    reference_trouvee: bool
    score_correspondance: float = 0.0
    ecart_unitaire_ht: Optional[float] = None
    ecart_pourcentage: Optional[float] = None
    ecart_total_ht: Optional[float] = None
    statut: StatutPrixReference


class ResultatComparaisonReference(BaseModel):
    """Synthèse de la comparaison avec les prix de référence."""

    lignes: list[ComparaisonLigneReference]
    total_devis_ht: float
    total_reference_compare_ht: float
    ecart_global_ht: float
    ecart_global_pct: Optional[float] = None
    nb_conformes: int = 0
    nb_sous_evalues: int = 0
    nb_sur_evalues: int = 0
    nb_anormalement_bas: int = 0
    nb_excessifs: int = 0
    nb_non_references: int = 0


class ParametresScenario(BaseModel):
    """Paramètres d'un scénario de simulation de prix."""

    nom: str = Field(..., min_length=1)
    description: str = ""
    variation_prix_pct: float = Field(
        default=0.0,
        ge=-90.0,
        le=300.0,
        description="Variation appliquée aux prix unitaires HT (%)",
    )
    marge_additionnelle_pct: float = Field(
        default=0.0,
        ge=-50.0,
        le=200.0,
        description="Marge additionnelle appliquée après variation (%)",
    )
    remise_globale_pct: float = Field(default=0.0, ge=0.0, le=90.0)
    ajustements_par_categorie: dict[str, float] = Field(
        default_factory=dict,
        description="Surcharge de variation (%) par catégorie métier",
    )


class ResultatScenario(BaseModel):
    """Résultat chiffré d'un scénario de simulation."""

    nom: str
    description: str
    total_ht_brut: float
    remise_globale_pct: float
    total_ht_net: float
    total_tva: float
    total_ttc: float
    ecart_vs_base_ht: float
    ecart_vs_base_pct: float
    ecart_vs_reference_pct: Optional[float] = None
    est_conforme_seuils: bool
    nb_alertes_critiques: int = 0
    alertes_seuils: list[str] = Field(default_factory=list)
    lignes: list[LigneCalculee]


class ResultatSimulation(BaseModel):
    """Comparatif multi-scénarios."""

    total_base_ht_net: float
    scenarios: list[ResultatScenario]
    scenario_recommande: Optional[str] = None
    raison_recommandation: str = ""


class TypeSeuil(str, Enum):
    """Type de règle réglementaire."""

    PLAFOND_MONTANT_HT = "PLAFOND_MONTANT_HT"
    PLANCHER_MONTANT_HT = "PLANCHER_MONTANT_HT"
    ECART_REFERENCE_PCT = "ECART_REFERENCE_PCT"
    PLAFOND_REMISE_PCT = "PLAFOND_REMISE_PCT"


class SeuilReglementaire(BaseModel):
    """Définition d'un seuil réglementaire configurable."""

    id: str
    nom: str
    description: str
    type_seuil: TypeSeuil
    montant_min_ht: Optional[float] = None
    montant_max_ht: Optional[float] = None
    ecart_min_pct: Optional[float] = None
    ecart_max_pct: Optional[float] = None
    remise_max_pct: Optional[float] = None
    niveau: NiveauAlerte = NiveauAlerte.WARNING
    actif: bool = True


class AlerteSeuil(BaseModel):
    """Alerte émise lors du contrôle des seuils réglementaires."""

    seuil_id: str
    nom: str
    niveau: NiveauAlerte
    message: str
    valeur_observee: float
    limite: str


class ResultatVerificationSeuils(BaseModel):
    """Résultat de la vérification des seuils réglementaires."""

    conforme: bool
    procedure_recommandee: str
    montant_evalue_ht: float
    alertes: list[AlerteSeuil] = Field(default_factory=list)
    nb_info: int = 0
    nb_warnings: int = 0
    nb_errors: int = 0


class SimulationRequest(BaseModel):
    """Requête API pour simuler plusieurs scénarios de prix."""

    document: DocumentBPU
    scenarios: Optional[list[ParametresScenario]] = None
    estimation_acheteur_ht: Optional[float] = Field(default=None, ge=0.0)


class AnalyseCompleteRequest(BaseModel):
    """Requête API tout-en-un : chiffrage + référence + simulation + seuils."""

    document: DocumentBPU
    estimation_acheteur_ht: Optional[float] = Field(default=None, ge=0.0)
    scenarios: Optional[list[ParametresScenario]] = None


class AnalyseCompleteResponse(BaseModel):
    """Réponse API complète du Module D."""

    chiffrage: ResultatChiffrage
    comparaison_reference: ResultatComparaisonReference
    seuils_reglementaires: ResultatVerificationSeuils
    simulation_scenarios: ResultatSimulation
