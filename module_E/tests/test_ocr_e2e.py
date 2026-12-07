"""Teste la lecture réelle : PDF texte, PDF scanné (OCR), puis le pipeline complet."""
from datetime import date

import pytest

from evaluation import dce_tout_au_depot
from justificatifs import analyser_fichier, id_depuis_nom
from ocr import lire_document, tesseract_disponible
from outils_tests import pdf_scan, pdf_texte
from pipeline import construire_checklist

LIMITE = date(2026, 10, 22)
pytestmark = pytest.mark.skipif(not tesseract_disponible(), reason="Tesseract non installé")


def test_pdf_natif():
    texte, methode = lire_document(pdf_texte(["ATTESTATION FISCALE", "Delivree le 15/10/2025 a Rabat"]), "a.pdf")
    assert methode == "natif" and "15/10/2025" in texte


def test_pdf_scanne_ocr():
    texte, methode = lire_document(pdf_scan(["Delivree le 02/09/2026", "CNSS"]), "a.pdf")
    assert methode == "ocr" and "02/09/2026" in texte


def test_type_devine_depuis_le_contenu(ref):
    pdf = pdf_texte(["CAISSE NATIONALE DE SECURITE SOCIALE", "Delivree le 02/09/2026"])
    j, _ = analyser_fichier(pdf, "scan0001.pdf", ref, LIMITE)
    assert j.id_referentiel == "attestation_cnss" and j.date_emission == date(2026, 9, 2)


def test_type_depuis_le_nom(ref):
    assert id_depuis_nom("attestation_fiscale__2026.pdf", ref) == "attestation_fiscale"
    assert id_depuis_nom("photo.pdf", ref) is None


def test_caution_scannee_montant_lu(ref):
    pdf = pdf_scan(["Appel d'offres N 008/2026", "Cautionnement provisoire : la somme de 217.800,00 DH"])
    j, _ = analyser_fichier(pdf, "caution_provisoire.pdf", ref, LIMITE)
    assert j.montant_mad == 217800.0


def test_pipeline_complet_avec_fichiers(dce, ref):
    dce = dce_tout_au_depot(dce)
    fichiers = {
        "attestation_fiscale.pdf": pdf_texte(["ATTESTATION FISCALE", "Delivree le 15/10/2025"]),        # périmée
        "attestation_cnss.pdf": pdf_scan(["CNSS", "Delivree le 02/09/2026"]),                            # valide
        "caution_provisoire.pdf": pdf_scan(["AO 008/2026", "la somme de 227.800,00 DH"]),                # conforme
    }
    justifs = [analyser_fichier(c, n, ref, LIMITE)[0] for n, c in fichiers.items()]
    statuts = {l.piece.id_referentiel: l.statut for l in construire_checklist(dce, justifs, ref).lignes_depot}
    assert statuts["attestation_fiscale"] == "a_corriger"
    assert statuts["attestation_cnss"] == "conforme"
    assert statuts["caution_provisoire"] == "conforme"
    assert statuts["declaration_honneur"] == "manquante"
