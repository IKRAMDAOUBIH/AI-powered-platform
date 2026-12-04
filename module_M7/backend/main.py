import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import models  # noqa: F401  (enregistre les modèles dans Base.metadata)
from app.api.router import api_router
from app.auth import router as auth_router
from app.config import CORS_ORIGINS, UPLOAD_DIR
from app.database import engine

logger = logging.getLogger("m7")

EXPECTED_TABLES = ("users", "companies", "tenders", "tender_documents")


# Gestion du démarrage et de l'arrêt de l'application
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Le schéma est géré par Alembic (`alembic upgrade head`) : aucune création
    # automatique de tables au démarrage.
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="AI-Powered Platform",
    description="Backend du module M7 : authentification, entreprises, appels d'offres, documents DCE, tableau de bord.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,  # l'authentification est portée par l'en-tête Authorization
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Routes principales de l'API (+ ressources M7)
app.include_router(api_router)

# Routes d'authentification
app.include_router(auth_router)


# Vérification de la connexion PostgreSQL
@app.get("/db-check", tags=["Database"])
def check_database():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"database": "connected", "message": "PostgreSQL connection successful"}
    except Exception:
        logger.exception("db-check: connexion impossible")
        return JSONResponse(
            status_code=503,
            content={"database": "error", "message": "Connexion à PostgreSQL impossible"},
        )


# Vérification des tables et de la version de migration
@app.get("/tables-check", tags=["Database"])
def check_tables():
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                    AND table_name = ANY(:names)
                    ORDER BY table_name
                    """
                ),
                {"names": list(EXPECTED_TABLES)},
            )
            tables = [row[0] for row in rows]

            revision = None
            if connection.execute(
                text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
            ).scalar():
                revision = connection.execute(
                    text("SELECT version_num FROM alembic_version LIMIT 1")
                ).scalar()

        missing = [t for t in EXPECTED_TABLES if t not in tables]
        return {
            "tables": tables,
            "count": len(tables),
            "missing": missing,
            "migration": revision,
            "up_to_date": not missing,
        }
    except Exception:
        logger.exception("tables-check: échec")
        return JSONResponse(status_code=503, content={"error": "Vérification des tables impossible"})
