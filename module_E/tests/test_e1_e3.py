from datetime import date

from fastapi.testclient import TestClient

from api import app
from dates import extraire_dates, parser_date_limite
from pieces_exigees import lister_pieces_exigees
from pipeline import construire_checklist
from schemas import Justificatif
from validite import verifier_validite

LIMITE = date(2026, 10, 22)


# ---------- E.2 : référentiel ----------

def test_rapprochement_synonymes(ref):
    assert ref.rapprocher("Une attestation délivrée depuis moins d'un an par la Caisse nationale "
                          "de sécurité sociale")[0] == "attestation_cnss"
    assert ref.rapprocher("délivrée depuis moins d'un an par le percepteur du lieu")[0] == "attestation_fiscale"
    assert ref.rapprocher("Une déclaration sur l'honneur, en un exemplaire unique")[0] == "declaration_honneur"


def test_intitule_inconnu_non_rapproche(ref):
    assert ref.rapprocher("Photo du gérant en tenue de soirée")[0] is None


# ---------- E.1 : aucune pièce perdue ----------

def test_toute_piece_du_dce_est_dans_la_liste(dce, ref):
    pieces = lister_pieces_exigees(dce, ref)
    assert len(pieces) == len(dce.pieces)
    assert {p.intitule_dce for p in pieces} == {sp.value.intitule for sp in dce.pieces}


def test_pieces_agora_reconnues(dce, ref):
    ids = {p.id_referentiel for p in lister_pieces_exigees(dce, ref)}
    for attendu in ["pouvoirs", "declaration_honneur", "caution_provisoire",
                    "attestation_fiscale", "attestation_cnss", "registre_commerce", "acte_engagement"]:
        assert attendu in ids


# ---------- dates ----------

def test_extraire_dates():
    texte = "Délivrée le 2 novembre 2025, réf. du 12/03/2024, imprimée 2026-01-05"
    assert extraire_dates(texte) == [date(2025, 11, 2), date(2024, 3, 12), date(2026, 1, 5)]


def test_date_limite_b():
    assert parser_date_limite("2026-10-22T11:00") == LIMITE


# ---------- E.3 : validité ----------

def test_attestation_fiscale_expiree(ref):
    j = Justificatif(id_referentiel="attestation_fiscale", date_emission=date(2025, 10, 15))
    assert verifier_validite("attestation_fiscale", j, LIMITE, ref).statut == "expire"


def test_attestation_fiscale_valide(ref):
    j = Justificatif(id_referentiel="attestation_fiscale", date_emission=date(2025, 11, 2))
    assert verifier_validite("attestation_fiscale", j, LIMITE, ref).statut == "valide"


def test_piece_manquante(ref):
    assert verifier_validite("attestation_cnss", None, LIMITE, ref).statut == "manquant"


def test_date_non_lue(ref):
    j = Justificatif(id_referentiel="attestation_cnss")
    assert verifier_validite("attestation_cnss", j, LIMITE, ref).statut == "date_illisible"


# ---------- pipeline + API ----------

def test_checklist_dossier_incomplet(dce, ref):
    justifs = [Justificatif(id_referentiel="declaration_honneur"),
               Justificatif(id_referentiel="pouvoirs")]
    rapport = construire_checklist(dce, justifs, ref)
    statuts = {l.piece.id_referentiel: l.statut for l in rapport.lignes_depot}
    assert statuts["declaration_honneur"] == "conforme"
    assert statuts["caution_provisoire"] == "manquante"
    assert rapport.resume["manquante"] >= 1


def test_api(dce):
    client = TestClient(app)
    assert client.get("/health").json()["statut"] == "ok"
    r = client.post("/compliance/check", json={"dce": dce.model_dump(), "justificatifs": []})
    assert r.status_code == 200
    assert r.json()["rapport"]["resume"]["manquante"] > 0
    assert r.json()["feuille_route"][-1]["titre"].startswith("Déposer")
