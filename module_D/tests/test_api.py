"""Tests d'intégration des endpoints FastAPI du Module D."""

from pathlib import Path
from fastapi.testclient import TestClient

from module_D.main import app


client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"


def test_health_and_config_endpoints() -> None:
    resp = client.get("/api/v1/chiffrage/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    refs = client.get("/api/v1/chiffrage/references")
    assert refs.status_code == 200
    assert len(refs.json()) >= 10

    seuils = client.get("/api/v1/chiffrage/seuils")
    assert seuils.status_code == 200
    assert len(seuils.json()) >= 5


def test_import_and_analyze_xlsx_file() -> None:
    xlsx_bytes = (SAMPLES_DIR / "bpu_exemple.xlsx").read_bytes()
    resp = client.post(
        "/api/v1/chiffrage/importer-et-analyser?remise_globale_pct=5",
        files={"fichier": ("bpu_exemple.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["chiffrage"]["remise_globale_pct"] == 5.0
    assert len(data["chiffrage"]["lignes"]) == 7
    assert len(data["chiffrage"]["sous_totaux_lots"]) == 3
    assert data["comparaison_reference"]["nb_conformes"] >= 5
    assert data["seuils_reglementaires"]["conforme"] is True
    assert len(data["simulation_scenarios"]["scenarios"]) == 4


def test_json_endpoints_calcul_simuler_seuils() -> None:
    doc_payload = {
        "titre": "Marché Informatique",
        "devise": "MAD",
        "tva_taux_defaut": 20.0,
        "remise_globale_pct": 0.0,
        "lignes": [
            {
                "numero_prix": "IT-1",
                "designation": "Poste de travail complet i7 16Go RAM SSD 512Go",
                "unite": "U",
                "quantite": 10,
                "prix_unitaire_ht": 8500.0,
                "lot": "Lot IT",
                "categorie": "Informatique",
            }
        ],
    }

    calc_resp = client.post("/api/v1/chiffrage/calculer", json=doc_payload)
    assert calc_resp.status_code == 200
    assert calc_resp.json()["total_ht_net"] == 85000.0
    assert calc_resp.json()["total_ttc"] == 102000.0

    analyse_resp = client.post("/api/v1/chiffrage/analyser", json={"document": doc_payload})
    assert analyse_resp.status_code == 200
    assert analyse_resp.json()["simulation_scenarios"]["scenario_recommande"] is not None
