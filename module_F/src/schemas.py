"""F.7 - Schémas JSON de l'API. Proposition du module F : le contrat commun est fixé par M7.

Pour renommer un champ du contrat, modifier ce fichier et `src/api.py` seulement."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Entree(BaseModel):
    # Champ inconnu refusé : une faute de frappe ne doit pas être ignorée en silence.
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ProfilEntreprise(Entree):
    ao_participes: int = Field(0, ge=0, description="Appels d'offres passés dont le résultat est connu")
    ao_gagnes: int = Field(0, ge=0, description="Parmi eux, ceux gagnés (au moins un lot)")

    @model_validator(mode="after")
    def coherent(self):
        if self.ao_gagnes > self.ao_participes:
            raise ValueError("ao_gagnes ne peut pas dépasser ao_participes")
        return self


class DemandePrediction(Entree):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "acheteur": "Commune de Marrakech", "categorie": "fournitures", "estimation": 1000000,
        "prix_propose": 950000, "nb_offres_suppose": 4, "entreprise": {"ao_participes": 6, "ao_gagnes": 2}}]})

    categorie: Literal["fournitures", "services", "travaux"]
    prix_propose: float = Field(gt=0, description="Montant de votre offre, en dirhams")
    estimation: float | None = Field(None, gt=0, description="Estimation de l'administration publiée dans l'avis, dans "
                                     "la même base (TTC ou HT) que prix_propose. Sans elle, la prédiction est peu utile.")
    nb_offres_suppose: int | None = Field(None, ge=2, le=200, description="Nombre d'offres admises attendu, la vôtre comprise")
    acheteur: str | None = Field(None, max_length=300, description="Sert à afficher ses statistiques ; n'entre pas dans le calcul")
    procedure: Literal["AOO", "AOOS", "AOOI"] = Field("AOO", description="Appel d'offres ouvert, simplifié ou international")
    medical: bool = Field(False, description="Médicaments, réactifs, biomédical")
    nb_lots: int = Field(1, ge=1)
    groupement: bool = False
    entreprise: ProfilEntreprise = ProfilEntreprise()


class Facteur(BaseModel):
    facteur: str
    effet_points: float = Field(description="Effet sur probabilite_gagne_si_admis, en points de pourcentage")


class Scenario(BaseModel):
    nb_offres: int
    probabilite_gagne_si_admis: float
    probabilite_gagne: float


class PrixGagnant(BaseModel):
    prix_median: float = Field(description="Estimation x (1 + écart médian des prix gagnants de lots passés comparables)")
    fourchette: tuple[float, float] = Field(description="Premier et troisième quartiles : la moitié des prix gagnants y tombe")
    ecart_median_pct: float
    lots_observes: int
    selection: str = Field(description="Lots passés utilisés : même nombre d'offres, même catégorie ou tous")


class ContexteAcheteur(BaseModel):
    trouve: bool
    nom: str | None = None
    nb_appels_offres: int = 0
    noms_proches: list[str] = []


class ReponsePrediction(BaseModel):
    probabilite_gagne: float = Field(ge=0, le=1, description="probabilite_admis x probabilite_gagne_si_admis")
    probabilite_admis: float = Field(ge=0, le=1)
    probabilite_gagne_si_admis: float = Field(ge=0, le=1)
    taux_moyen_gagne: float = Field(description="Repère : taux moyen observé, à afficher à côté de la probabilité")
    confiance: Literal["faible", "moyenne"]
    methode: str
    ecart_estimation_pct: float | None
    prix_gagnant_estime: PrixGagnant | None = Field(description="Seulement si l'estimation est donnée")
    explication: list[Facteur]
    scenarios: list[Scenario] = Field(description="Même prix avec d'autres niveaux de concurrence")
    limites: list[str] = Field(description="À afficher avec le résultat")
    ao_apprentissage: int
    acheteur: ContexteAcheteur | None


class Periode(BaseModel):
    debut: str | None
    fin: str | None


class Infructueux(BaseModel):
    lots: int
    taux: float
    ic95: tuple[float, float]


class Concurrence(BaseModel):
    lots_avec_au_moins_2_offres: int
    lots_gagnes_par_le_moins_cher: float | None = Field(description="Une égalité de prix compte pour une fraction de lot")


class EcartGagnant(BaseModel):
    lots: int = Field(description="Lots attribués dont l'estimation est connue")
    mediane: float | None


class Marche(BaseModel):
    reference: str
    lot: str
    objet: str
    categorie: str
    date: str | None
    estimation: float | None
    prix_gagnant: float
    base: str = Field(description="TTC, HT ou non_precise")
    ecart_estimation_pct: float | None
    a_verifier: bool = Field(description="Prix lu sur un scan, pas encore relu par une personne")


class Delai(BaseModel):
    appels_offres: int = Field(description="AO dont les dates d'ouverture et d'achèvement sont connues")
    median: float | None
    moyen: float | None


class Ecartees(BaseModel):
    offres_jugees: int
    ecartees_admin_ou_technique: int
    taux: float | None = Field(description="Sévérité de la commission : part des offres écartées avant l'ouverture financière")


class Concurrent(BaseModel):
    entreprise: str = Field(description="Nom unifié")
    nom_sur_un_pv: str
    appels_offres: int
    lots_deposes: int
    lots_gagnes: int


class StatsAcheteur(BaseModel):
    acheteur: str
    nb_appels_offres: int
    nb_lots: int
    periode: Periode
    nb_moyen_deposants: float | None
    infructueux: Infructueux
    concurrence: Concurrence
    ecart_prix_gagnant_estimation_pct: EcartGagnant
    delai_jugement_jours: Delai
    offres_ecartees: Ecartees
    concurrents_recurrents: list[Concurrent] = Field(description="Au moins 2 AO de cet acheteur")
    criteres_attribution: list[str]
    marches: list[Marche]
    limites: list[str]


class Concurrents(BaseModel):
    categorie: str | None
    appels_offres: int
    concurrents: list[Concurrent] = Field(description="Au moins 2 AO de la sélection, 20 au plus")
    limites: list[str]


class Sante(BaseModel):
    statut: Literal["ok"]
    version_modele: str
    ao_apprentissage: int
    acheteurs: int
