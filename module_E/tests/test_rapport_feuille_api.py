import io
import json
from datetime import date

from docx import Document
from fastapi.testclient import TestClient

from api import app
from evaluation import dce_tout_au_depot, evaluer
from feuille_route import generer_feuille_route
from outils_tests import pdf_scan, pdf_texte
from pipeline import construire_checklist
from rapport import generer_docx, generer_pdf
from schemas import Justificatif

client = TestClient(app)


def _rapport(dce, ref, justifs=()):
    return construire_checklist(dce_tout_au_depot(dce), list(justifs), ref)


# ---------- E.6 ----------

def test_feuille_de_route_ordre_et_delais(dce, ref):
    r = _rapport(dce, ref)
    etapes = generer_feuille_route(r, ref, date(2026, 10, 10))
    titres = [e.titre for e in etapes]
    assert titres[0].startswith("Obtenir")
    assert titres[-1].startswith("Déposer")
    assert [e.ordre for e in etapes] == list(range(1, len(etapes) + 1))
    delais = [ (e.echeance - date(2026, 10, 10)).days for e in etapes if e.titre.startswith("Obtenir")]
    assert delais == sorted(delais, reverse=True)            # le plus long à obtenir d'abord


def test_delai_insuffisant_detecte(dce, ref):
    r = _rapport(dce, ref)
    etapes = generer_feuille_route(r, ref, date(2026, 10, 20))   # 2 jours avant la limite
    assert any(e.faisable is False and e.urgence == "critique" for e in etapes)


def test_dossier_complet_sans_pieces_a_obtenir(dce, ref):
    d = dce_tout_au_depot(dce)
    from pieces_exigees import lister_pieces_exigees
    justifs = [Justificatif(id_referentiel=p.id_referentiel, date_emission=date(2026, 9, 1), montant_mad=227800.0)
               for p in lister_pieces_exigees(d, ref) if p.id_referentiel]
    r = construire_checklist(d, justifs, ref)
    assert r.resume.get("manquante", 0) == 0
    assert not [e for e in generer_feuille_route(r, ref, date(2026, 10, 1)) if e.titre.startswith("Obtenir")]


# ---------- E.5 ----------

def test_docx_et_pdf_generes(dce, ref):
    r = construire_checklist(dce, [], ref)          # DCE d'origine : pièces au dépôt ET attributaire
    etapes = generer_feuille_route(r, ref, date(2026, 10, 10))
    docx = generer_docx(r, etapes)
    texte = "\n".join(p.text for p in Document(io.BytesIO(docx)).paragraphs)
    assert "Rapport de conformité" in texte and "008/2026" in texte
    assert len(Document(io.BytesIO(docx)).tables) == 2
    pdf = generer_pdf(r, etapes)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 3000


# ---------- E.7 : évaluation ----------

def test_evaluation_rappel_complet():
    res = evaluer(n=40, graine=7)
    assert res["defauts_injectes"] > 50
    assert res["rappel"] == 1.0      # aucun défaut (pièce manquante ou périmée) ne doit échapper


# ---------- E.7 : API ----------

def test_api_upload_de_bout_en_bout(dce):
    from conftest import EXEMPLE_B as chemin
    fichiers = [
        ("dce_json", ("result.json", open(chemin, "rb"), "application/json")),
        ("justificatifs", ("caution_provisoire.pdf", pdf_scan(["AO 008/2026", "la somme de 217.800,00 DH"]), "application/pdf")),
        ("justificatifs", ("attestation_fiscale.pdf", pdf_texte(["Delivree le 15/10/2025"]), "application/pdf")),
        ("justificatifs", ("inconnu.pdf", pdf_texte(["Menu du restaurant"]), "application/pdf")),
    ]
    r = client.post("/compliance/upload?aujourd_hui=2026-10-10", files=fichiers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["fichiers_non_reconnus"] == ["inconnu.pdf"]
    caution = next(l for l in data["rapport"]["lignes_depot"] if l["piece"]["id_referentiel"] == "caution_provisoire")
    assert caution["statut"] == "a_corriger"
    assert client.get(f"/compliance/{data['id']}/rapport.pdf").content[:5] == b"%PDF-"
    assert client.get(f"/compliance/{data['id']}/rapport.docx").status_code == 200
    assert client.get("/compliance/inexistant").status_code == 404


def test_api_json_du_module_b_invalide():
    r = client.post("/compliance/upload", files=[("dce_json", ("x.json", b"pas du json", "application/json"))])
    assert r.status_code == 422
