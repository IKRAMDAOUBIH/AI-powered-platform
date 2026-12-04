"""Fixtures de test du Backend M7 (PostgreSQL réel).

Prérequis : une base PostgreSQL VIDE dédiée aux tests, dont le nom contient
« test » (elle est réinitialisée à chaque session) :

    export TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/ai_powered_platform_test
    pytest module_M7/tests
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    pytest.exit(
        "TEST_DATABASE_URL est requise (base PostgreSQL de test dédiée, nom contenant « test »).",
        returncode=2,
    )
if "test" not in TEST_DATABASE_URL.rsplit("/", 1)[-1].lower():
    pytest.exit("Sécurité : le nom de la base de test doit contenir « test ».", returncode=2)

_UPLOAD_TMP = tempfile.mkdtemp(prefix="m7-uploads-")

# Doit être positionné AVANT l'import de l'application (les variables d'environnement
# priment sur le fichier .env : la base de développement n'est jamais touchée).
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789abcdef"
os.environ["UPLOAD_DIR"] = _UPLOAD_TMP
os.environ["MAX_UPLOAD_MB"] = "1"
os.environ["LOGIN_MAX_ATTEMPTS"] = "5"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.auth import login_limiter  # noqa: E402
from app.database import engine  # noqa: E402
from main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")
    yield
    shutil.rmtree(_UPLOAD_TMP, ignore_errors=True)


@pytest.fixture(autouse=True)
def _clean_state():
    with engine.begin() as conn:
        conn.execute(
            text("TRUNCATE tender_documents, tenders, companies, users RESTART IDENTITY CASCADE")
        )
    login_limiter.reset()
    for child in Path(_UPLOAD_TMP).iterdir():
        shutil.rmtree(child, ignore_errors=True)
    yield


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def make_user(client, email="alice@example.com", name="Alice Martin", password="motdepasse1"):
    res = client.post(
        "/auth/register", json={"full_name": name, "email": email, "password": password}
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture()
def auth(client):
    return make_user(client)


@pytest.fixture()
def other_auth(client):
    return make_user(client, email="bob@example.com", name="Bob Durand")
