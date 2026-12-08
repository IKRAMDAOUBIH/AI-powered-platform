from fastapi import APIRouter

from app.api import (
    chiffrage,
    companies,
    company_documents,
    compliance,
    dashboard,
    documents,
    prediction,
    proposals,
    tenders,
)

api_router = APIRouter()


@api_router.get("/", tags=["Root"])
def root():
    return {"message": "Bienvenue dans le module M7"}


@api_router.get("/health", tags=["Root"])
def health():
    return {"status": "ok"}


# Ressources M7 + Modules C, D, E, F (toutes protégées par l'authentification Bearer)
api_router.include_router(dashboard.router)
api_router.include_router(companies.router)
api_router.include_router(tenders.router)
api_router.include_router(documents.router)
api_router.include_router(company_documents.router)
api_router.include_router(proposals.router)
api_router.include_router(chiffrage.router)
api_router.include_router(compliance.router)
api_router.include_router(prediction.router)
