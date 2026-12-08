"""API : vrai modèle livré pour /predict, tables fictives (SYN_) pour /stats/acheteur."""
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import acheteurs
import analyses
import api
import prediction

OFFRE = {"categorie": "fournitures", "prix_propose": 950_000, "estimation": 1_000_000, "nb_offres_suppose": 4}


def tables_fictives():
    ao = [("SYN_1", "Commune de SYN Témara", "attribue", 2), ("SYN_2", "COMMUNE DE SYN TEMARA", "infructueux", 0),
          ("SYN_3", "Commune de SYN Rabat", "attribue", 1)]
    lots = pd.DataFrame([{"id_ao": i, "id_lot": i + "#1", "acheteur": a, "statut": s, "nb_deposants": n,
                          "critere_attribution": None, "synthetique": 1} for i, a, s, n in ao])
    base = {"lot": "1", "objet": "SYN objet", "categorie": "travaux", "base_retenue": "TTC", "synthetique": 1,
            "date_ouverture": "2026-01-05", "date_achevement": "2026-01-15", "cible_admis": 1, "entreprise": "SYN Ste A SARL",
            "entreprise_unifiee": "SYN A"}
    jeu = pd.DataFrame([
        base | {"id_ao": "SYN_1", "reference": "SYN 1", "acheteur_unifie": "COMMUNE DE SYN TEMARA", "gagnant": 1,
                "montant_final": 90.0, "estimation_comparable": 100.0, "date_reference": "2026-01-05", "a_verifier": 1},
        base | {"id_ao": "SYN_1", "reference": "SYN 1", "acheteur_unifie": "COMMUNE DE SYN TEMARA", "gagnant": 0,
                "montant_final": 95.0, "estimation_comparable": 100.0, "date_reference": "2026-01-05", "a_verifier": 0, "entreprise_unifiee": "SYN B", "entreprise": "SYN B", "cible_admis": 0},
        base | {"id_ao": "SYN_3", "reference": "SYN 3", "acheteur_unifie": "COMMUNE DE SYN RABAT", "gagnant": 1,
                "montant_final": 50.0, "estimation_comparable": None, "date_reference": None, "a_verifier": 0, "date_ouverture": None}])
    jeu["id_lot"] = jeu.id_ao + "#1"
    regles = pd.DataFrame({"id_lot": ["SYN_1#1"], "id_ao": ["SYN_1"], "moins_disant": [1.0]})
    return analyses.stats_acheteurs(lots, regles), jeu


@pytest.fixture
def client(monkeypatch):
    t = tables_fictives()
    monkeypatch.setattr(acheteurs, "charger", lambda: t)
    with TestClient(api.app) as c:
        yield c


def test_predict_complet(client):
    r = client.post("/predict", json=OFFRE | {"acheteur": "commune de syn témara"})
    assert r.status_code == 200
    d = r.json()
    attendu = prediction.predire("fournitures", 950_000, estimation=1_000_000, nb_offres=4)
    assert {k: d[k] for k in attendu} == attendu  # l'API ne change rien au calcul
    assert d["explication"] and d["limites"] and len(d["scenarios"]) == 4
    assert d["acheteur"] == {"trouve": True, "nom": "Commune de SYN Témara", "nb_appels_offres": 2, "noms_proches": []}


def test_predict_minimal(client):
    d = client.post("/predict", json={"categorie": "travaux", "prix_propose": 500_000}).json()
    assert d["confiance"] == "faible" and d["scenarios"] == [] and d["acheteur"] is None
    assert any("Estimation absente" in l for l in d["limites"])


def test_acheteur_sans_effet_et_profil_signale(client):
    a = client.post("/predict", json=OFFRE).json()
    b = client.post("/predict", json=OFFRE | {"acheteur": "SYN inconnu",
                                              "entreprise": {"ao_participes": 5, "ao_gagnes": 2}}).json()
    assert a["probabilite_gagne"] == b["probabilite_gagne"] and not b["acheteur"]["trouve"]
    assert any("profil de l'entreprise" in l for l in b["limites"])


@pytest.mark.parametrize("erreur", [
    {"categorie": "autre"}, {"prix_propose": 0}, {"prix_propose": "abc"}, {"estimation": -5}, {"nb_offres_suppose": 1},
    {"procedure": "XXX"}, {"entreprise": {"ao_participes": 1, "ao_gagnes": 2}},
    {"prix_concurrents": [900_000]}, {"rang_prix": 1}])  # fuite de données : aucun champ sur les concurrents n'est accepté
def test_predict_refuse(client, erreur):
    assert client.post("/predict", json=OFFRE | erreur).status_code == 422


def test_stats_acheteur(client):
    r = client.get("/stats/acheteur/Commune de SYN Témara")
    assert r.status_code == 200
    d = r.json()
    assert d["nb_appels_offres"] == 2  # l'appel d'offres infructueux sans offre est compté
    assert d["infructueux"]["lots"] == 1 and d["infructueux"]["taux"] == 0.5
    assert d["ecart_prix_gagnant_estimation_pct"] == {"lots": 1, "mediane": -10.0}
    assert len(d["marches"]) == 1 and d["marches"][0]["prix_gagnant"] == 90 and d["marches"][0]["a_verifier"]
    assert any("Seulement 2" in l for l in d["limites"])
    assert d["delai_jugement_jours"] == {"appels_offres": 1, "median": 10.0, "moyen": 10.0}
    assert d["offres_ecartees"] == {"offres_jugees": 2, "ecartees_admin_ou_technique": 1, "taux": 0.5}
    assert d["concurrents_recurrents"] == []  # SYN A n'a déposé que dans un AO de cet acheteur
    assert client.get("/buyers/Commune de SYN Témara/stats").json() == d


def test_concurrents(client):
    d = client.get("/concurrents").json()
    assert d["appels_offres"] == 2 and d["concurrents"][0] == {"entreprise": "SYN A", "nom_sur_un_pv": "SYN Ste A SARL",
                                                              "appels_offres": 2, "lots_deposes": 2, "lots_gagnes": 2}
    assert client.get("/concurrents?categorie=services").json()["concurrents"] == []
    assert client.get("/concurrents?categorie=autre").status_code == 422


def test_stats_valeurs_absentes(client):
    d = client.get("/stats/acheteur/syn rabat").json()  # une partie du nom suffit si elle désigne un seul acheteur
    assert d["acheteur"] == "Commune de SYN Rabat" and d["periode"] == {"debut": None, "fin": None}
    assert d["ecart_prix_gagnant_estimation_pct"] == {"lots": 0, "mediane": None}
    assert d["marches"][0]["estimation"] is None and d["concurrence"]["lots_gagnes_par_le_moins_cher"] is None


def test_stats_introuvable_ou_ambigu(client):
    r = client.get("/stats/acheteur/commune")
    assert r.status_code == 404 and len(r.json()["detail"]["noms_proches"]) == 2
    for nom in ("inexistant", "---", "a/b"):
        r = client.get(f"/stats/acheteur/{nom}")
        assert r.status_code == 404 and r.json()["detail"]["noms_proches"] == []


def test_vraies_tables_toutes_servies():
    """Chaque acheteur réel donne une réponse valide au regard du schéma."""
    with TestClient(api.app) as c:
        assert c.get("/sante").json()["statut"] == "ok"
        assert c.get("/concurrents").status_code == 200
        for nom in acheteurs.charger()[0].acheteur:
            assert c.get("/stats/acheteur/" + nom.replace("%", "%25").replace("?", "%3F").replace("#", "%23")).status_code == 200, nom
