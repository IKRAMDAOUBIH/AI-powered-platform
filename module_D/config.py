"""Configuration centralisée du Module D (Chiffrage et devis intelligent)."""

from pathlib import Path
from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SAMPLES_DIR = DATA_DIR / "samples"


class ModuleDConfig(BaseModel):
    """Paramètres configurables du module de chiffrage."""

    devise_defaut: str = Field(default="MAD", description="Devise par défaut (ex: MAD, EUR)")
    tva_taux_defaut: float = Field(default=20.0, ge=0.0, le=100.0, description="Taux de TVA (%)")
    seuil_correspondance_ref: float = Field(
        default=0.55,
        ge=0.0,
        le=1.0,
        description="Score minimal de similarité pour associer un prix de référence",
    )
    seuil_offre_anormalement_basse_pct: float = Field(
        default=-20.0,
        description="Écart (%) en dessous duquel un prix est jugé anormalement bas",
    )
    seuil_offre_excessive_pct: float = Field(
        default=20.0,
        description="Écart (%) au-dessus duquel un prix est jugé excessif",
    )
    fichier_prix_reference: Path = Field(default=DATA_DIR / "reference_prices.json")
    fichier_seuils_reglementaires: Path = Field(default=DATA_DIR / "regulatory_thresholds.json")


default_config = ModuleDConfig()
