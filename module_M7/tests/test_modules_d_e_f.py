"""Tests d'intégration unifiés M7 + Modules D, E, F (avec authentification JWT)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
AGORA_RESULT = REPO_ROOT / "module_B" / "exemples" / "agora_rabat" / "result.json"
SAMPLE_BPU_CSV = REPO_ROOT / "module_D" / "data" / "samples" / "bpu_exemple.csv"
DEMO_JUSTIF_DIR = REPO_ROOT / "module_E" / "data" / "exemples" / "justificatifs_demo"


def _register_and_headers(client: TestClient, email: str = "def-test@example.com") -> dict[str, str]:
    r = client.post(
        "/auth/register",
        json={"email": email, "password": "Password123!", "full_name": "Test Integrateur"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_module_d_chiffrage_endpoints_and_b_bridge(client: TestClient):
    headers = _register_and_headers(client, "mod-d@example.com")

    # 1. Health + références + seuils
    h = client.get("/chiffrage/health", headers=headers)
    assert h.status_code == 200 and h.json()["module"] == "D"
    refs = client.get("/chiffrage/references", headers=headers)
    assert refs.status_code == 200 and len(refs.json()) > 0
    seuils = client.get("/chiffrage/seuils", headers=headers)
    assert seuils.status_code == 200 and len(seuils.json()) > 0

    # 2. Import et analyse complète d'un vrai BPU CSV
    with SAMPLE_BPU_CSV.open("rb") as fh:
        res = client.post(
            "/chiffrage/importer-et-analyser?remise_globale_pct=5&tva_taux_defaut=20",
            headers=headers,
            files={"fichier": ("bpu_exemple.csv", fh, "text/csv")},
        )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["chiffrage"]["total_ttc"] > 0
    assert len(body["simulation_scenarios"]["scenarios"]) >= 3

    # 3. Pont Module B -> Module D via un appel d'offres M7
    tender = client.post(
        "/tenders",
        headers=headers,
        json={"title": "Projet Agora Rabat", "reference": "008/2026"},
    ).json()
    raw_b = json.loads(AGORA_RESULT.read_text(encoding="utf-8"))
    imp = client.post(f"/tenders/{tender['id']}/dce-analysis/import", headers=headers, json=raw_b)
    assert imp.status_code == 201, imp.text

    from_t = client.post(f"/chiffrage/from-tender/{tender['id']}", headers=headers)
    assert from_t.status_code == 200, from_t.text
    assert len(from_t.json()["chiffrage"]["lignes"]) > 0


def test_module_e_compliance_and_exports(client: TestClient):
    headers = _register_and_headers(client, "mod-e@example.com")

    h = client.get("/compliance/health", headers=headers)
    assert h.status_code == 200 and h.json()["module"] == "E"

    # Crée un AO M7 et importe le DCE Module B
    tender = client.post(
        "/tenders",
        headers=headers,
        json={"title": "Agora Conformité", "reference": "008/2026"},
    ).json()
    raw_b = json.loads(AGORA_RESULT.read_text(encoding="utf-8"))
    assert client.post(f"/tenders/{tender['id']}/dce-analysis/import", headers=headers, json=raw_b).status_code == 201

    # Pont B -> E avec un vrai justificatif PDF
    cnss_pdf = DEMO_JUSTIF_DIR / "attestation_cnss.pdf"
    with cnss_pdf.open("rb") as fh:
        res = client.post(
            f"/compliance/from-tender/{tender['id']}?aujourd_hui=2026-10-10",
            headers=headers,
            files=[("justificatifs", ("attestation_cnss.pdf", fh, "application/pdf"))],
        )
    assert res.status_code == 200, res.text
    data = res.json()
    rid = data["id"]
    assert len(data["rapport"]["lignes_depot"]) > 0
    assert len(data["feuille_route"]) > 0

    # Téléchargement réel DOCX et PDF
    docx = client.get(f"/compliance/{rid}/rapport.docx", headers=headers)
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
    pdf = client.get(f"/compliance/{rid}/rapport.pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


def test_module_f_prediction_endpoints(client: TestClient):
    headers = _register_and_headers(client, "mod-f@example.com")

    h = client.get("/prediction/health", headers=headers)
    assert h.status_code == 200 and h.json()["module"] == "F"
    assert h.json()["ao_apprentissage"] > 0

    pred = client.post(
        "/prediction/predict",
        headers=headers,
        json={
            "categorie": "travaux",
            "prix_propose": 950000,
            "estimation": 1000000,
            "nb_offres_suppose": 4,
            "entreprise": {"ao_participes": 5, "ao_gagnes": 2},
        },
    )
    assert pred.status_code == 200, pred.text
    p = pred.json()
    assert 0.0 <= p["probabilite_gagne"] <= 1.0
    assert len(p["scenarios"]) > 0

    conc = client.get("/prediction/concurrents?categorie=travaux", headers=headers)
    assert conc.status_code == 200
    assert "concurrents" in conc.json()
