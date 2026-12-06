"""Application FastAPI autonome pour lancer et tester le Module D indépendamment."""

from fastapi import FastAPI
from module_D.router import router as chiffrage_router


def create_app() -> FastAPI:
    """Instancie l'application FastAPI autonome du Module D."""
    app = FastAPI(
        title="Module D - Chiffrage et Devis Intelligent",
        description=(
            "API autonome du Membre 4 (Module D) : lecture BPU/DQE, calcul des devis, "
            "comparaison aux prix de référence, simulation de scénarios et vérification des seuils réglementaires."
        ),
        version="0.1.0",
    )
    app.include_router(chiffrage_router)
    return app


app = create_app()
