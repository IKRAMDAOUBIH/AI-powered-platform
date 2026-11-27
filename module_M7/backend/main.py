
from fastapi import FastAPI
from sqlalchemy import text

from app.api.router import api_router
from app.database import engine, Base
from app import models


app = FastAPI(
    title="AI-Powered Platform",
    description="Backend du module M7",
    version="0.2.0"
)


# Routes principales de l'API
app.include_router(api_router)


# Création des tables dans PostgreSQL
@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)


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
