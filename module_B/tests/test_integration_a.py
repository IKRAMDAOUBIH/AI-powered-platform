"""Tests de l'intégration module A -> module B (formats réels du portail marchespublics.gov.ma)."""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gonogo import evaluate  # noqa: E402
from integration_a import (cross_check, fill_from_avis, find_dce, profile_from_a, ref_consultation,  # noqa: E402
                           run_batch, safe_id, tender_key)
from ingest import unpack  # noqa: E402
from util import to_iso  # noqa: E402
from verify import verify_sources  # noqa: E402

TENDER = {
    "id": "91/2026/DR9/C", "reference": "91/2026/DR9/C", "title": "Renforcement de la Production de la Gérance Dar Ben Karrich",
    "buyer": "ONEE - BRANCHE EAU", "domain": "Eau et assainissement", "type": "non déterminé", "region": ["Tanger-Tétouan-Al Hoceïma"],
    "estimated_budget": 2400000.0, "submission_deadline": "MER 06 JAN 2027 10:00", "provisional_deposit": "24 000,00 MAD",
    "relevance_score": 7.5, "status": "Not sufficiently relevant",
    "url": "https://www.marchespublics.gov.ma/?page=entreprise.EntrepriseDetailsConsultation&refConsultation=1051597&orgAcronyme=d4q&retraits",
    "dce_url": "https://www.marchespublics.gov.ma/index.php?page=entreprise.EntrepriseDemandeTelechargementDce&refConsultation=1051597&orgAcronyme=d4q",
}
COMPANY_A = {"name": "Tech Solutions Maroc", "domains": ["Informatique"], "regions": ["Souss-Massa"], "min_budget": 100000,
             "max_budget": 1000000, "capital": 500000, "annual_turnover": 2000000, "qualifications": ["maintenance informatique"]}


class TestFormatsPortail(unittest.TestCase):
    def test_dates_du_portail(self):
        self.assertEqual(to_iso("MER 06 JAN 2027 10:00"), "2027-01-06T10:00")
        self.assertEqual(to_iso("VEN 11 DEC 2026 09:30"), "2026-12-11T09:30")
        self.assertEqual(to_iso("MAR 27 OCT 2026 12:21"), "2026-10-27T12:21")
        self.assertEqual(to_iso("JEU 02 JUIL 2026 11:00"), "2026-07-02T11:00")

    def test_identifiants(self):
        self.assertEqual(safe_id("91/2026/DR9/C"), "91_2026_DR9_C")
        self.assertEqual(ref_consultation(TENDER), "1051597")
        self.assertEqual(tender_key(TENDER), "1051597")
        self.assertEqual(tender_key({"reference": "SM4130746"}), "SM4130746")

    def test_profil(self):
        p = profile_from_a(COMPANY_A)
        self.assertEqual((p["capital_mad"], p["ca_moyen_mad"], p["budget_max_mad"]), (500000, 2000000, 1000000))
        self.assertIn("maintenance informatique", p["agrements"])
        self.assertIn("Informatique", p["secteurs"])


class TestCroisement(unittest.TestCase):
    def test_coherent(self):
        d = {"reference": "91/2026/DR9/C", "estimation_mad": {"value": 2400000.0},
             "date_limite_remise": {"value": "2027-01-06T10:00"}, "caution_provisoire": {"value": {"montant_mad": 24000.0}}}
        self.assertEqual(cross_check(d, TENDER), [])

    def test_ecarts(self):
        d = {"reference": "12/2026/AUTRE", "estimation_mad": {"value": 5000000.0},
             "date_limite_remise": {"value": "2027-01-20T10:00"}, "caution_provisoire": {"value": {"montant_mad": 50000.0}}}
        self.assertEqual(len(cross_check(d, TENDER)), 4)

    def test_ecart_ht_ttc_toléré(self):
        d = {"estimation_mad": {"value": 2400000.0 / 1.2}}
        self.assertEqual(cross_check(d, TENDER), [])

    def test_valeurs_de_secours_et_non_verifiees(self):
        d = {"estimation_mad": {"value": None}}
        notes = fill_from_avis(d, TENDER)
        self.assertEqual(d["estimation_mad"]["value"], 2400000.0)
        self.assertEqual(d["date_limite_remise"]["value"], "2027-01-06T10:00")
        self.assertEqual(d["caution_provisoire"]["value"]["montant_mad"], 24000.0)
        self.assertEqual(d["objet"], TENDER["title"])
        self.assertTrue(notes)
        verify_sources(d, {})
        self.assertTrue(d["estimation_mad"]["verified"])
        self.assertAlmostEqual(d["estimation_mad"]["confidence"], 0.7)

    def test_gonogo_budget_region(self):
        data = {"objet": "Fourniture de matériel informatique", "estimation_mad": {"value": 450000.0, "verified": True},
                "avis": {"region": ["Souss-Massa"]}, "alertes": []}
        g = evaluate(data, profile_from_a(COMPANY_A), datetime(2026, 11, 21))
        noms = [f["nom"] for f in g["facteurs"]]
        self.assertIn("Budget visé", noms)
        self.assertIn("Région", noms)
        data["estimation_mad"]["value"] = 5_000_000.0
        g2 = evaluate(data, profile_from_a(COMPANY_A), datetime(2026, 11, 21))
        self.assertTrue(any("fourchette" in n for n in g2["points_attention"]))


class TestFichiers(unittest.TestCase):
    def test_find_dce_et_dossier(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self.assertIsNone(find_dce(TENDER, tmp))
            (tmp / "1051597.zip").write_bytes(b"PK")
            self.assertEqual(find_dce(TENDER, tmp).name, "1051597.zip")
            (tmp / "1051597.zip").unlink()
            (tmp / "91_2026_DR9_C").mkdir()
            (tmp / "91_2026_DR9_C" / "RC.pdf").write_bytes(b"%PDF")
            d = find_dce(TENDER, tmp)
            self.assertTrue(d.is_dir())
            self.assertEqual([f.name for f in unpack(d, tmp / "w")], ["RC.pdf"])

    def test_lot_dce_manquant(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = run_batch([TENDER], Path(tmp) / "dce", COMPANY_A, None, Path(tmp) / "out")
            self.assertEqual(rows[0]["statut"], "DCE_MANQUANT")
            self.assertTrue((Path(tmp) / "out" / "resume_lot.csv").exists())
            rows = run_batch([TENDER], Path(tmp) / "dce", COMPANY_A, None, Path(tmp) / "out", min_relevance=70)
            self.assertEqual(rows[0]["statut"], "IGNORE_PERTINENCE")


if __name__ == "__main__":
    unittest.main()
