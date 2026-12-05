from fastapi import APIRouter

from app.api import companies, company_documents, dashboard, documents, proposals, tenders

api_router = APIRouter()


@api_router.get("/", tags=["Root"])
def root():
    return {"message": "Bienvenue dans le module M7"}


@api_router.get("/health", tags=["Root"])
def health():
    return {"status": "ok"}


# Ressources M7 (toutes protégées par l'authentification Bearer)
api_router.include_router(dashboard.router)
api_router.include_router(companies.router)
api_router.include_router(tenders.router)
api_router.include_router(documents.router)
api_router.include_router(company_documents.router)
api_router.include_router(proposals.router)
