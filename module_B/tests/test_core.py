"""Tests du coeur du module B. Lancer : pytest -q   (ou : python -m unittest discover -s tests)"""
import json
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bpu import compute_totaux, extract_bpu, lines_from_text  # noqa: E402
from extract import chunk_pages, merge, normalize, parse_json  # noqa: E402
from gonogo import evaluate  # noqa: E402
from ingest import Page, unpack  # noqa: E402
from rules import find_rules  # noqa: E402
from sections import classify_page, split_sections  # noqa: E402
from synthese import build  # noqa: E402
from util import to_iso, to_number  # noqa: E402
from verify import coherence_alerts, excerpt_in_page, verify_sources  # noqa: E402

try:
    import pydantic  # noqa: F401
    HAS_PYDANTIC = True
except ImportError:
    HAS_PYDANTIC = False

HEADER = ["N°", "Désignation des ouvrages", "Unité", "Quantité", "Prix unitaire en chiffres (DH HT)", "Montant (DH HT)"]
TABLE1 = [HEADER, ["", "LOT 1 - TERRASSEMENTS", "", "", "", ""],
          ["1", "Déblai en terrain meuble", "m3", "1 200", "45,00", ""],
          ["2", "Remblai compacté", "m3", "800", "60,50", "48 400,00"]]
TABLE2 = [["3", "Béton armé", "m3", "25", "1 250,00", ""], ["", "TOTAL HT", "", "", "", "133 400,00"]]


class TestUtil(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(to_number("1 250 000,00 DH"), 1250000.0)
        self.assertEqual(to_number("1.250.000,50"), 1250000.5)
        self.assertEqual(to_number("12,5"), 12.5)
        self.assertIsNone(to_number("abc"))

    def test_dates(self):
        self.assertEqual(to_iso("12/03/2027 à 10h00"), "2027-03-12T10:00")
        self.assertEqual(to_iso("le 1er mars 2027"), "2027-03-01")
        self.assertEqual(to_iso("2027-03-12T09:30"), "2027-03-12T09:30")
        self.assertIsNone(to_iso("31/02/2027"))


class TestSections(unittest.TestCase):
    def test_titles_only(self):
        self.assertEqual(classify_page("RÈGLEMENT DE CONSULTATION\nArticle 1"), "RC")
        self.assertIsNone(classify_page("Article 3 : voir le CPS et le règlement de consultation"))
        self.assertEqual(classify_page("جدول الأثمان\nبيان"), "BPU")

    def test_carry_over_and_reset_per_file(self):
        pages = [Page("a.pdf", 1, "CAHIER DES PRESCRIPTIONS SPÉCIALES", "native"), Page("a.pdf", 2, "texte", "native"),
                 Page("b.pdf", 1, "texte", "native")]
        s = split_sections(pages)
        self.assertEqual(len(s["CPS"]), 2)
        self.assertEqual(len(s["AUTRE"]), 1)


class TestVerify(unittest.TestCase):
    def test_ocr_tolerance(self):
        page = "La caution provisoire est fixée à 50 000,00 dirhams."
        self.assertTrue(excerpt_in_page("La caution provisoire est fixee a 50 000,00 dirhams.", page))
        self.assertTrue(excerpt_in_page("La caution provisoire est fixée à 50 OOO,00 dirhams.", page))
        self.assertFalse(excerpt_in_page("Le délai est de 90 jours calendaires.", page))

    def test_unverified_lowers_confidence_and_alerts(self):
        data = {"delai_execution_jours": {"value": 90, "file": "a.pdf", "page": 1, "excerpt": "phrase inventée par le modèle", "confidence": 0.9}}
        verify_sources(data, {("a.pdf", 1): "un tout autre texte"})
        self.assertFalse(data["delai_execution_jours"]["verified"])
        self.assertLessEqual(data["delai_execution_jours"]["confidence"], 0.3)
        self.assertTrue(any("non retrouvés" in a for a in coherence_alerts(data)))

    def test_caution_alert(self):
        d = {"estimation_mad": {"value": 1_000_000}, "caution_provisoire": {"value": {"montant_mad": 300_000}},
             "date_limite_remise": {"value": "2027-01-01"}}
        self.assertTrue(any("hors de la plage" in a for a in coherence_alerts(d)))


class TestBPU(unittest.TestCase):
    def pages(self):
        return [Page("dce.pdf", 5, "BORDEREAU DES PRIX", "native", [TABLE1]), Page("dce.pdf", 6, "suite", "native", [TABLE2])]

    def test_tables_with_continuation_and_totals(self):
        pages = self.pages()
        r = extract_bpu(pages, split_sections(pages))
        self.assertEqual(r["methode"], "tableaux")
        self.assertEqual([l["numero"] for l in r["detail_estimatif"]], ["1", "2", "3"])
        l1 = r["detail_estimatif"][0]
        self.assertEqual((l1["quantite"], l1["prix_unitaire"], l1["montant_ht"]), (1200.0, 45.0, 54000.0))
        self.assertEqual(r["totaux_doc"]["total_ht"], 133400.0)
        self.assertIsNone(r["bpu"][0]["quantite"])
        self.assertEqual(r["bpu"][0]["prix_unitaire"], 45.0)

    def test_totaux_and_mismatch_alert(self):
        pages = self.pages()
        r = extract_bpu(pages, split_sections(pages))
        t, alerts = compute_totaux(r["detail_estimatif"], 0.2, r["totaux_doc"])
        self.assertEqual(t["total_ht"], 54000 + 48400 + 31250)
        self.assertAlmostEqual(t["total_ttc"], t["total_ht"] * 1.2, places=2)
        self.assertEqual(alerts, [])
        _, alerts = compute_totaux(r["detail_estimatif"], 0.2, {"total_ht": 200000.0})
        self.assertEqual(len(alerts), 1)

    def test_text_fallback(self):
        p = Page("scan.pdf", 1, "1.1 Déblai en terrain meuble m3 1200 45,00 54000,00\n1.2 Évacuation u 10 300,00\nbruit de page", "ocr")
        lines = lines_from_text([p])
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["quantite"], 1200.0)
        self.assertEqual(lines[1]["montant_ht"], 3000.0)


class TestExtract(unittest.TestCase):
    def test_parse_json_fences(self):
        self.assertEqual(parse_json('```json\n{"a": 1}\n```'), {"a": 1})
        with self.assertRaises(ValueError):
            parse_json("pas de json")

    def test_merge(self):
        a = {"objet": None, "estimation_mad": {"value": 10, "confidence": 0.4}, "pieces": [{"value": {"intitule": "X"}}]}
        b = {"objet": "Travaux", "estimation_mad": {"value": 12, "confidence": 0.9}, "pieces": [{"value": {"intitule": "X"}}, {"value": {"intitule": "Y"}}]}
        m = merge([a, b])
        self.assertEqual(m["objet"], "Travaux")
        self.assertEqual(m["estimation_mad"]["value"], 12)
        self.assertEqual(len(m["pieces"]), 2)

    def test_normalize(self):
        d = normalize({"estimation_mad": {"value": "1 500 000,00 DH", "page": "3", "confidence": 2},
                       "date_limite_remise": "12/03/2027 à 10h00",
                       "caution_provisoire": {"value": {"montant_mad": "30 000", "validite_jours": "120"}},
                       "mode_jugement": {"value": {"type": "Moins-disant"}},
                       "pieces": [{"value": {"dossier": "Administratif", "intitule": "Attestation fiscale"}}, {"value": {"dossier": "?", "intitule": "z"}}]})
        self.assertEqual(d["estimation_mad"]["value"], 1500000.0)
        self.assertEqual(d["estimation_mad"]["page"], 3)
        self.assertEqual(d["estimation_mad"]["confidence"], 1.0)
        self.assertEqual(d["date_limite_remise"]["value"], "2027-03-12T10:00")
        self.assertEqual(d["caution_provisoire"]["value"], {"montant_mad": 30000.0, "validite_jours": 120})
        self.assertEqual(d["mode_jugement"]["value"]["type"], "moins_disant")
        self.assertEqual(len(d["pieces"]), 1)

    def test_chunks_and_rules(self):
        pages = [Page("a", i, "x" * 4000, "native") for i in range(1, 6)]
        self.assertEqual([len(c) for c in chunk_pages(pages, 10000)], [2, 2, 1])
        p = Page("a.pdf", 2, "Le délai d'exécution est fixé à 3 (trois) mois.\nLa caution provisoire est fixée à 50 000,00 dirhams.\n"
                              "La date limite de remise des offres est le 12/03/2027 à 10h00.", "native")
        r = find_rules([p])
        self.assertEqual(r["delai_execution_jours"]["value"], 90)
        self.assertEqual(r["caution_provisoire"]["value"]["montant_mad"], 50000.0)
        self.assertEqual(r["date_limite_remise"]["value"], "2027-03-12T10:00")


def _data(**over):
    ok = lambda v: {"value": v, "verified": True, "file": "a.pdf", "page": 2}  # noqa: E731
    d = {"reference": "AO 12/2027", "acheteur": "Commune X", "objet": "Travaux de voirie et assainissement",
         "estimation_mad": ok(5_000_000.0), "caution_provisoire": ok({"montant_mad": 75000.0, "validite_jours": 90}),
         "delai_execution_jours": ok(120), "date_limite_remise": ok("2027-03-12T10:00"),
         "mode_jugement": ok({"type": "moins_disant"}), "pieces": [{"value": {"dossier": "administratif", "intitule": "CNSS"}, "verified": True}],
         "clauses_eliminatoires": [], "qualifications_exigees": [{"value": "Qualification A1 classe 3", "verified": True}],
         "references_exigees": {"value": "3 références similaires"}, "alertes": [], "bpu": [], "detail_estimatif": []}
    d.update(over)
    return d


PROFILE = {"ca_moyen_mad": 20_000_000, "capacite_caution_mad": 200000, "agrements": ["Qualification A1 classe 3"],
           "secteurs": ["voirie"], "references_similaires": 5}
NOW = datetime(2027, 2, 1)


class TestGoNoGo(unittest.TestCase):
    def test_go(self):
        g = evaluate(_data(), PROFILE, NOW)
        self.assertEqual(g["decision"], "GO")
        self.assertGreaterEqual(g["score"], 70)
        self.assertAlmostEqual(sum(f["poids_pct"] for f in g["facteurs"]), 100, delta=0.5)

    def test_missing_qualification_blocks(self):
        g = evaluate(_data(), {**PROFILE, "agrements": ["ISO 9001"]}, NOW)
        self.assertEqual(g["decision"], "NO_GO")
        self.assertLessEqual(g["score"], 39)
        self.assertTrue(g["bloquants"])

    def test_deadline_passed(self):
        g = evaluate(_data(), PROFILE, datetime(2027, 4, 1))
        self.assertEqual(g["decision"], "NO_GO")

    def test_ca_minimum(self):
        g = evaluate(_data(ca_minimum_mad={"value": 50_000_000.0, "verified": True}), PROFILE, NOW)
        self.assertTrue(any("CA moyen" in b for b in g["bloquants"]))

    def test_without_profile_is_indicative(self):
        g = evaluate(_data(), None, NOW)
        self.assertFalse(g["profil_utilise"])
        self.assertTrue(any("INDICATIF" in n for n in g["points_attention"]))
        self.assertTrue(0 <= g["score"] <= 100)


class TestSynthese(unittest.TestCase):
    def test_one_page(self):
        d = _data()
        d["gonogo"] = evaluate(d, PROFILE, NOW)
        d["clauses_eliminatoires"] = [{"value": "Absence d'échantillon " * 20, "file": "a.pdf", "page": 3, "verified": False}] * 6
        md = build(d)
        self.assertIn("GO — compatibilité", md)
        self.assertIn("5 000 000,00 MAD", md)
        self.assertLess(len(md.split()), 650)   # tient sur une page A4


class TestUnpack(unittest.TestCase):
    def test_zip_slip_and_nested(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            inner = tmp / "inner.zip"
            with zipfile.ZipFile(inner, "w") as z:
                z.writestr("annexe.txt", "x")
            outer = tmp / "dce.zip"
            with zipfile.ZipFile(outer, "w") as z:
                z.writestr("RC.pdf", b"%PDF")
                z.writestr("../evil.txt", "boom")
                z.writestr("__MACOSX/._RC.pdf", "junk")
                z.write(inner, "lot/inner.zip")
            files = unpack(outer, tmp / "w")
            names = sorted(f.name for f in files)
            self.assertEqual(names, ["RC.pdf", "annexe.txt"])
            self.assertFalse((tmp / "evil.txt").exists())


@unittest.skipUnless(HAS_PYDANTIC, "pydantic non installé")
class TestPipeline(unittest.TestCase):
    def test_end_to_end_with_fake_llm(self):
        from pipeline import analyze_pages
        from export import write_all

        class Fake:
            def complete(self, system, user):
                if "ca_minimum_mad" in user:
                    return json.dumps({"qualifications_exigees": [{"value": "Qualification A1 classe 3", "file": "dce.pdf", "page": 2,
                                       "excerpt": "Qualification A1 classe 3 exigée", "confidence": 0.9}]})
                if "estimation_mad" in user:
                    return json.dumps({"objet": "Travaux de voirie", "estimation_mad": {"value": "1 500 000,00 DH", "file": "dce.pdf", "page": 2,
                                       "excerpt": "L'estimation du maître d'ouvrage est de 1 500 000,00 DH.", "confidence": 0.9}})
                return "{}"
        pages = [Page("dce.pdf", 1, "RÈGLEMENT DE CONSULTATION\nobjet", "native"),
                 Page("dce.pdf", 2, "L'estimation du maître d'ouvrage est de 1 500 000,00 DH. Qualification A1 classe 3 exigée.\n"
                                    "La date limite de remise des offres est le 12/03/2027 à 10h00.", "native"),
                 Page("dce.pdf", 5, "BORDEREAU DES PRIX", "native", [TABLE1, TABLE2])]
        res = analyze_pages(pages, Fake(), PROFILE, now=NOW)
        self.assertEqual(res.estimation_mad.value, 1_500_000.0)
        self.assertTrue(res.estimation_mad.verified)
        self.assertEqual(res.date_limite_remise.value, "2027-03-12T10:00")
        self.assertEqual(len(res.detail_estimatif), 3)
        self.assertIn(res.gonogo.decision, ("GO", "GO_CONDITIONNEL", "NO_GO"))
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_all(res, Path(tmp))
            csv_text = paths["de_csv"].read_text(encoding="utf-8-sig")
            self.assertIn("Déblai en terrain meuble", csv_text)
            self.assertIn("54000,00", csv_text)
            self.assertTrue(json.loads(paths["json"].read_text(encoding="utf-8"))["gonogo"]["score"] >= 0)


class TestFusionFormesVariables(unittest.TestCase):
    """Régression : le LLM renvoie un champ tantôt en objet, tantôt en liste (crash réel 'dict' has no attribute 'append')."""

    def test_objet_puis_liste(self):
        p = {"dossier": "administratif", "intitule": "CNSS"}
        m = merge([{"pieces": {"value": p}}, {"pieces": [{"value": p}, {"value": {"dossier": "technique", "intitule": "CV"}}]},
                   {"pieces": None}, {"clauses_eliminatoires": "texte brut"}])
        self.assertEqual(len(m["pieces"]), 2)
        self.assertEqual(m["clauses_eliminatoires"], ["texte brut"])

    def test_champ_simple_en_liste_ou_valeur_nue(self):
        m = merge([{"estimation_mad": [{"value": 10, "confidence": 0.2}, {"value": 12, "confidence": 0.8}]},
                   {"estimation_mad": 99}, {"objet": {"value": "Travaux"}}, {"objet": ["X"]}, {"reference": ""}])
        self.assertEqual(m["estimation_mad"]["value"], 12)
        self.assertEqual(m["objet"], "Travaux")
        self.assertIsNone(m.get("reference"))

    def test_cache_evite_le_second_appel(self):
        from extract import extract_group
        calls = []

        class L:
            model = "m"

            def complete(self, s, u):
                calls.append(1)
                return '{"objet": "A"}'
        pages = [Page("a.pdf", 1, "texte du dce", "native")]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(extract_group(L(), "cles", pages, cache_dir=tmp), {"objet": "A"})
            self.assertEqual(extract_group(L(), "cles", pages, cache_dir=tmp), {"objet": "A"})
        self.assertEqual(len(calls), 1)


class TestCaracteresDeControle(unittest.TestCase):
    def test_docx_avec_caracteres_interdits(self):
        from synthese import md_to_docx
        from util import clean_text
        self.assertEqual(clean_text("a\x00b\x0bc\td\n"), "abc\td\n")
        md = "# Synthèse\x0b DCE\n\n**Objet :** travaux\x00 lot 3\n\n| A | B |\n|---|---|\n| x\x01 | y |\n"
        with tempfile.TemporaryDirectory() as tmp:
            md_to_docx(md, Path(tmp) / "s.docx")
            self.assertTrue((Path(tmp) / "s.docx").stat().st_size > 1000)


class TestFichierVerrouille(unittest.TestCase):
    def test_csv_ouvert_dans_excel(self):
        """Régression : PermissionError sur detail_estimatif.csv ouvert dans Excel faisait perdre toute l'analyse."""
        import builtins
        from unittest import mock
        from export import write_csv
        real_open = builtins.open
        with tempfile.TemporaryDirectory() as tmp:
            cible = Path(tmp) / "detail_estimatif.csv"

            def verrou(path, *a, **k):
                if Path(path) == cible:
                    raise PermissionError(13, "Permission denied")
                return real_open(path, *a, **k)
            with mock.patch("builtins.open", verrou):
                ecrit = write_csv([{"numero": "3.1.1", "designation": "Compteur", "quantite": 1.0}], cible, ["numero", "designation", "quantite"])
            self.assertEqual(ecrit.name, "detail_estimatif_1.csv")
            self.assertIn("3.1.1;Compteur;1,00", ecrit.read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
