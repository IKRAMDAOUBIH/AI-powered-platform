
from fastapi import APIRouter

api_router = APIRouter()


@api_router.get("/")
def accueil():
    return {
        "message": "Bienvenue dans le module M7"
    }


@api_router.get("/health")
def health():
    return {
        "status": "ok"
    }
