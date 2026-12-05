"""Configuration du Backend M7 (variables d'environnement).

Toutes les valeurs sensibles viennent de l'environnement ou du fichier `.env`
(non versionné). Voir `.env.example` pour la liste documentée.
"""

import os
import sys
import warnings
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent.parent

# Permet d'importer `module_C` (situé à la racine du dépôt) depuis `module_M7/backend`.
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Les variables déjà présentes dans l'environnement restent prioritaires.
load_dotenv(BASE_DIR / ".env")
load_dotenv()


def _get_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} doit être un entier (reçu : {raw!r}).") from exc
    if value < minimum:
        raise RuntimeError(f"{name} doit être >= {minimum}.")
    return value


ENVIRONMENT = os.getenv("ENVIRONMENT", "development").strip().lower()
IS_PRODUCTION = ENVIRONMENT == "production"

# --- Authentification -------------------------------------------------------
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError(
        "SECRET_KEY est obligatoire. Générez-en une avec : "
        "python -c \"import secrets; print(secrets.token_urlsafe(48))\""
    )
if len(SECRET_KEY) < 32:
    if IS_PRODUCTION:
        raise RuntimeError("SECRET_KEY doit contenir au moins 32 caractères en production.")
    warnings.warn("SECRET_KEY courte (< 32 caractères) : acceptable en développement uniquement.")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = _get_int("ACCESS_TOKEN_EXPIRE_MINUTES", 30)

# Limitation des tentatives de connexion (par IP + e-mail, mémoire du process).
LOGIN_MAX_ATTEMPTS = _get_int("LOGIN_MAX_ATTEMPTS", 10)
LOGIN_WINDOW_SECONDS = _get_int("LOGIN_WINDOW_SECONDS", 300)

# --- Base de données --------------------------------------------------------
DATABASE_URL = os.getenv("DATABASE_URL")

# --- CORS -------------------------------------------------------------------
# Le Frontend M7 passe par son propre proxy (même origine) ; le CORS ne sert
# qu'aux appels directs navigateur -> API (ex. Swagger ou autre client web).
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]

# --- Stockage des documents DCE --------------------------------------------
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR") or (BASE_DIR / "uploads")).resolve()
MAX_UPLOAD_MB = _get_int("MAX_UPLOAD_MB", 25)
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
