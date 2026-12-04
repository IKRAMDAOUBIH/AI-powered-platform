from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import DATABASE_URL

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL est obligatoire, ex. "
        "postgresql://utilisateur:motdepasse@localhost:5432/ai_powered_platform"
    )


def normalize_database_url(raw_url: str) -> str:
    """Force le pilote psycopg (v3) pour les URL PostgreSQL « génériques ».

    `postgresql://...` (format historique du fichier .env de l'équipe) reste
    valide : le pilote est choisi explicitement pour ne pas dépendre de la
    version de SQLAlchemy installée.
    """
    url = make_url(raw_url)
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername="postgresql+psycopg")
    return url.render_as_string(hide_password=False)


engine = create_engine(
    normalize_database_url(DATABASE_URL),
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
