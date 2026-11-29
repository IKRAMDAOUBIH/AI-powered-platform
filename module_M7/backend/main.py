
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.api.router import api_router
from app.auth import router as auth_router
from app.database import engine, Base
from app import models


# Gestion du démarrage et de l'arrêt de l'application
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup : création des tables PostgreSQL
    Base.metadata.create_all(bind=engine)

    yield

    # Shutdown : fermeture de l'application


app = FastAPI(
    title="AI-Powered Platform",
    description="Backend du module M7",
    version="0.2.0",
    lifespan=lifespan
)


# Routes principales de l'API
app.include_router(api_router)

# Routes d'authentification
app.include_router(auth_router)


# Vérification de la connexion PostgreSQL
@app.get("/db-check", tags=["Database"])
def check_database():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "database": "connected",
            "message": "PostgreSQL connection successful"
        }

    except Exception as e:
        return {
            "database": "error",
            "message": str(e)
        }


# Vérification des tables créées
@app.get("/tables-check", tags=["Database"])
def check_tables():
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("""
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                    AND table_name IN ('users', 'companies')
                    ORDER BY table_name
                """)
            )

            tables = [row[0] for row in result]

        return {
            "tables": tables,
            "count": len(tables)
        }

    except Exception as e:
        return {
            "error": str(e)
        }
