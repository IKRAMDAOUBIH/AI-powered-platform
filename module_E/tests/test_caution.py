import pytest

from caution import controler_caution, extraire_montant_caution, normaliser_montant
from schemas import Justificatif


@pytest.mark.parametrize("brut,attendu", [
    ("227.800,00", 227800.0), ("227 800,00", 227800.0), ("227,800.00", 227800.0),
    ("227800", 227800.0), ("227.800", 227800.0), ("1.250.000,50", 1250000.5), ("15,5", 15.5)])
def test_formats_montants(brut, attendu):
    assert normaliser_montant(brut) == attendu


def test_extraction_depuis_texte():
    texte = "Banque X. Appel d'offres 008/2026. Cautionnement provisoire : la somme de 227.800,00 DH. Frais : 150 DH"
    assert extraire_montant_caution(texte) == 227800.0


def test_extraction_sans_montant():
    assert extraire_montant_caution("aucun chiffre ici") is None


def _j(montant, texte=""):
    return Justificatif(id_referentiel="caution_provisoire", montant_mad=montant, texte=texte)


def test_caution_identique():
    c = controler_caution(_j(227800.0, "AO 008/2026"), 227800.0, "008/2026")
    assert c.statut == "conforme" and c.reference_trouvee is True


def test_caution_insuffisante():
    c = controler_caution(_j(217800.0, "AO 008/2026"), 227800.0, "008/2026")
    assert c.statut == "a_corriger"


def test_caution_superieure_a_verifier():
    assert controler_caution(_j(250000.0, "008/2026"), 227800.0, "008/2026").statut == "a_verifier"


def test_mauvaise_reference_ao():
    c = controler_caution(_j(227800.0, "AO 999/2025"), 227800.0, "008/2026")
    assert c.statut == "a_verifier" and c.reference_trouvee is False


def test_montant_illisible():
    assert controler_caution(_j(None, ""), 227800.0, "008/2026").statut == "a_verifier"
