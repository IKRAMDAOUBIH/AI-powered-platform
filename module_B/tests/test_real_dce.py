"""Non-régression sur un vrai DCE (AOO 008/2026, Académie du Royaume du Maroc, lot 3 Fluides) : extraits réels."""
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bpu import extract_bpu  # noqa: E402
from checks import document_events, fr_to_int, visit_date_conflicts, words_vs_digits  # noqa: E402
from gonogo import evaluate  # noqa: E402
from ingest import Page  # noqa: E402
from rules import find_rules  # noqa: E402
from sections import classify_page, split_sections  # noqa: E402

AVIS = ("AVIS D'APPEL D'OFFRE OUVERT N°008/2026\nLe jeudi 22 octobre 2026 à 11h 00mn, il sera procédé en séance publique à l'ouverture des plis. "
        "Le cautionnement provisoire est fixé à la somme de Deux Cent Vingt-Sept Mille Huit Cents Dirhams (227.800,00 DH) "
        "L'estimation des coûts des prestations établies par le maitre d'ouvrage est fixée à la somme de Quinze Millions Cent "
        "Quatre-Vingt-Six Mille Six Cent Cinquante-Six Dirhams et Quarante Centimes Toutes Taxes Comprises (15.186.656,40 DH TTC)\n"
        "LA VISITE DES LIEUX EST PROGRAMMÉE POUR LE LUNDI 12 OCTOBRE 2026 À 11H00MN.")
RC4 = ("ARTICLE 9 : VISITE DU SITE\nLa visite des lieux est obligatoire et programmée pour le Lundi 05 octobre 2026 à 11 h à l’adresse du projet.\n"
       "Le maître d'ouvrage du marché qui sera passé à la suite du présent appel d'offres est L'ACADEMIE DU ROYAUME DU MAROC.")
RC11 = "Toute offre technique ayant obtenu une note technique inférieure à quatre-vingt (< 70) points sera écartée."
CPS11 = "9.2 – Délai d'exécution\nLe délai global de la réalisation de l'ensemble des travaux du présent marché est fixé à (16) SEIZE MOIS."
RC_MODIF = ("elles seront communiquées à tous les concurrents ayant retiré ledit dossier.\nLorsque les modifications nécessitent la publication "
            "d'un avis rectificatif, celui-ci est publié.")
H = ["N°", "Désignations", "U", "Quantité", "Prix Unitaires H.T en DH (H.T.V.A.)", "Total H.T"]
T1 = [H, ["", "LOT N° 3 - PLOMBERIE", "", "", "", ""], ["SECTION N°1 - ALIMENTATION", "", "", "", "", ""],
      ["3.1", "ALIMENTATION PLOMBERIE", "", "", "", ""],
      ["3.1.1", "Equipement compteur général L' ensemble:", "Ens", "1,00", "", ""],
      ["3.1.5", "Coffret et collecteur de distrubution", "", "", "", ""],
      ["3.1.5.1", "Collecteur 2 Départs", "", "", "", ""]]
T2 = [["", "L' unité:", "U", "30,00", "", ""],                                     # rangée coupée par le saut de page
      ["3.1.5.2", "Collecteur 3 Départs L' unité:", "U", "14,00", "", ""],
      ["3.2.1.1", "Tuyauterie en PVC diamétre DN 200 Le métre linéaire:", "ML", "", "", ""],
      ["", "", "", "68,00", "", ""],                                                # quantité sur la rangée suivante
      ["3.6.15.5.9", "Gaine circulaires Ø 450 à 560 Le métre linéaire: ML", "", "188,00", "", ""],
      ["3.6.15.6", "Gaine double peau Le métre carré: M2 572,00", "", "", "", ""],
      ["3.6.15.7", "Fléxible calorifugé", "", "", "", ""],
      ["3.6.15.7.2", "Ø200 L' unité:", "U", "6,00", "", ""]]


class TestReglesSurVraisTextes(unittest.TestCase):
    def test_avis_caution_et_estimation_dans_la_meme_phrase(self):
        r = find_rules([Page("avis.pdf", 1, AVIS, "ocr")])
        self.assertEqual(r["reference"], "008/2026")
        self.assertEqual(r["caution_provisoire"]["value"]["montant_mad"], 227800.0)
        self.assertEqual(r["estimation_mad"]["value"], 15186656.40)
        self.assertTrue(r["estimation_mad"]["ttc"])
        self.assertEqual(r["date_limite_remise"]["value"], "2026-10-22T11:00")

    def test_acheteur_delai_clauses(self):
        r = find_rules([Page("rc.pdf", 4, RC4, "native"), Page("cps.pdf", 11, CPS11, "native"), Page("rc.pdf", 11, RC11, "native")])
        self.assertEqual(r["acheteur"], "L'ACADEMIE DU ROYAUME DU MAROC")
        self.assertEqual(r["delai_execution_jours"]["value"], 480)
        self.assertEqual(len(r["clauses_eliminatoires"]), 2)

    def test_titres_cps(self):
        self.assertEqual(classify_page("CAHIER DE PRESCRIPTIONS SPECIALES\n(CPS)"), "CPS")
        self.assertEqual(classify_page("CHAPITRE IV – BORDEREAU DES PRIX – DETAILS ESTIMATIFS"), "BPU")


class TestControlesDossier(unittest.TestCase):
    def test_visites_contradictoires(self):
        a = visit_date_conflicts([Page("avis.pdf", 1, AVIS, "ocr"), Page("rc.pdf", 4, RC4, "native")])
        self.assertEqual(len(a), 1)
        self.assertIn("2026-10-05", a[0])
        self.assertIn("2026-10-12", a[0])

    def test_mot_contre_chiffre(self):
        self.assertEqual(fr_to_int("quatre-vingt"), 80)
        self.assertEqual(fr_to_int("Deux Cent Vingt Sept Mille Huit Cent"), 227800)
        self.assertEqual(fr_to_int("soixante"), 60)
        a = words_vs_digits([Page("rc.pdf", 11, RC11, "native")])
        self.assertEqual(len(a), 1)
        self.assertIn("80", a[0])
        self.assertEqual(words_vs_digits([Page("cps.pdf", 11, CPS11, "native")]), [])
        self.assertEqual(words_vs_digits([Page("rc.pdf", 19, "pendant un délai de soixante (60) jours et sept (7) jours", "native")]), [])

    def test_annulation_autre_marche_vs_ce_marche(self):
        t = "MINISTERE DE L'INTERIEUR\nCOMMUNE D'IZEMMOUREN\nDECISION D'ANNULATION\nSuite à l'avis d'appel d'offre N° 6/2026"
        a, b = document_events([Page("decision.pdf", 1, t, "native")], "008/2026")
        self.assertEqual((len(a), b), (1, []))
        a, b = document_events([Page("decision.pdf", 1, t, "native")], "6/2026")
        self.assertEqual(len(b), 1)

    def test_pas_de_faux_rectificatif(self):
        a, b = document_events([Page("rc.pdf", 4, RC_MODIF, "native"),
                                Page("cps.pdf", 18, "ARTICLE 22 - AJOURNEMENT OU CESSATION DES TRAVAUX\ntexte", "native")], "008/2026")
        self.assertEqual((a, b), ([], []))


class TestBPUReel(unittest.TestCase):
    def test_rangees_coupees_et_cellules_decalees(self):
        pages = [Page("cps.pdf", 103, "BORDEREAU DES PRIX", "native", [T1]), Page("cps.pdf", 104, "suite", "native", [T2])]
        r = extract_bpu(pages, split_sections(pages))
        de = {l["numero"]: l for l in r["detail_estimatif"]}
        self.assertEqual(set(de), {"3.1.1", "3.1.5.1", "3.1.5.2", "3.2.1.1", "3.6.15.5.9", "3.6.15.6", "3.6.15.7.2"})
        self.assertEqual(de["3.1.1"]["designation"], "Equipement compteur général")
        self.assertEqual((de["3.1.5.1"]["quantite"], de["3.1.5.1"]["unite"]), (30.0, "U"))   # parent de la page précédente
        self.assertEqual(de["3.2.1.1"]["quantite"], 68.0)
        self.assertEqual((de["3.6.15.5.9"]["unite"], de["3.6.15.5.9"]["quantite"]), ("ML", 188.0))
        self.assertEqual((de["3.6.15.6"]["unite"], de["3.6.15.6"]["quantite"]), ("M2", 572.0))
        self.assertEqual(de["3.6.15.7.2"]["designation"], "Fléxible calorifugé - Ø200")
        self.assertTrue(all(l["prix_unitaire"] is None for l in de.values()))   # prix vierges : à remplir par le candidat
        self.assertEqual(len(r["bpu"]), 7)


class TestGoNoGoIncomplet(unittest.TestCase):
    def test_analyse_incomplete_jamais_go(self):
        ok = lambda v: {"value": v, "verified": True}  # noqa: E731
        d = {"objet": "Travaux", "date_limite_remise": ok("2026-10-22T11:00"), "estimation_mad": ok(1e6), "alertes": []}
        g = evaluate(d, {"ca_moyen_mad": 5e7, "agrements": [], "secteurs": ["travaux"]}, datetime(2026, 9, 29))
        self.assertNotEqual(g["decision"], "GO")
        self.assertTrue(any("incomplète" in n for n in g["points_attention"]))

    def test_bloquant_annulation(self):
        d = {"objet": "x", "bloquants_externes": ["Marché annulé"], "alertes": []}
        self.assertEqual(evaluate(d, None, datetime(2026, 9, 29))["decision"], "NO_GO")


class TestSectionsParFichier(unittest.TestCase):
    def test_titre_apres_neuf_lignes_et_nom_de_fichier(self):
        cover = "\n".join(["PROJET DE DEMOLITION", "EXISTANT EN CENTRE", "APPEL D'OFFRES OUVERT N°008/2026", "LOT N° 3 – FLUIDES",
                           "PLOMBERIE SANITAIRE", "PROTECTION CONTRE L'INCENDIE", "CLIMATISATION, VENTILATION", "Septembre 2026",
                           "REGLEMENT DE CONSULTATION (RC)"])
        self.assertEqual(classify_page(cover), "RC")
        from sections import file_hint
        self.assertEqual(file_hint("1-RC-SEPTEMBRE-2026.pdf"), "RC")
        self.assertEqual(file_hint("2-CPS-LOT-FLUIDES-SEPT-2026.pdf"), "CPS")
        self.assertEqual(file_hint("DPGF lot 3.xlsx"), "BPU")
        self.assertIsNone(file_hint("00-appel-doffr-9mm-125-mm-28-sept-2026-2.pdf"))
        pages = [Page("DCE\\1-RC-SEPT.pdf", 1, "texte sans titre", "native"), Page("DCE\\2-CPS-LOT.pdf", 1, "texte sans titre", "native"),
                 Page("DCE\\avis.pdf", 1, "texte", "native")]
        s = split_sections(pages)
        self.assertEqual({k: len(v) for k, v in s.items()}, {"RC": 1, "CPS": 1, "AUTRE": 1})


class TestRobustesseLLM(unittest.TestCase):
    def test_delai_mois_et_jours(self):
        from util import to_days
        self.assertEqual(to_days("16 mois"), 480)
        self.assertEqual(to_days("(16) SEIZE MOIS"), 480)
        self.assertEqual(to_days(16, "est fixé à (16) SEIZE MOIS"), 480)
        self.assertEqual(to_days(90, "délai de 90 jours calendaires"), 90)
        self.assertEqual(to_days("8 semaines"), 56)
        self.assertIsNone(to_days(None))

    def test_mode_jugement_par_regle(self):
        r = find_rules([Page("rc.pdf", 12, "L’offre la mieux-disante, à proposer au maitre d’ouvrage, est celle qui est la plus proche du prix de référence.", "native")])
        self.assertEqual(r["mode_jugement"]["value"]["type"], "mieux_disant")

    def test_regle_verifiee_remplace_llm_non_verifie(self):
        from rules import fill_missing, prefer_verified_rules
        rules = {"date_limite_remise": {"value": "2026-10-22T11:00", "file": "avis.pdf", "page": 1, "excerpt": "Le jeudi 22 octobre 2026", "confidence": 0.5}}
        data = {"date_limite_remise": {"value": "2026-11-01", "verified": False}, "mode_jugement": {"value": {"type": "moins_disant"}, "verified": True}}
        self.assertEqual(prefer_verified_rules(data, rules), ["date_limite_remise"])
        self.assertEqual(data["date_limite_remise"]["value"], "2026-10-22T11:00")
        self.assertTrue(data["date_limite_remise"]["verified"])
        d2 = {"clauses_eliminatoires": [{"value": "Visite des lieux obligatoire"}]}
        fill_missing(d2, [], {"clauses_eliminatoires": [{"value": "Visite des lieux obligatoire"}, {"value": "Toute offre non conforme sera écartée."}]})
        self.assertEqual(len(d2["clauses_eliminatoires"]), 2)


class TestFiabiliteDesCitations(unittest.TestCase):
    def test_mauvais_numero_de_page_corrige(self):
        from verify import verify_sources
        pages = {("rc.pdf", 1): "page de garde", ("rc.pdf", 5): "Le montant du cautionnement provisoire est fixé à la somme de 227 800 dirhams.",
                 ("cps.pdf", 5): "autre texte"}
        d = {"caution_provisoire": {"value": 227800, "file": "rc.pdf", "page": 1,
                                    "excerpt": "Le montant du cautionnement provisoire est fixé à la somme de 227 800 dirhams."},
             "inventee": {"value": 1, "file": "rc.pdf", "page": 1, "excerpt": "phrase qui n'existe nulle part dans le dossier"}}
        verify_sources(d, pages)
        self.assertEqual((d["caution_provisoire"]["page"], d["caution_provisoire"]["verified"]), (5, True))
        self.assertFalse(d["inventee"]["verified"])
        self.assertLessEqual(d["inventee"]["confidence"], 0.3)

    def test_champs_hors_schema_conserves_a_part(self):
        from extract import normalize
        from verify import coherence_alerts
        d = normalize({"objet": "x", "retenue_garantie": {"value": "10 %", "page": 3, "excerpt": "inventé"}, "nantissement": "oui"})
        self.assertNotIn("retenue_garantie", d)
        self.assertEqual(set(d["autres_champs"]), {"retenue_garantie", "nantissement"})
        d["date_limite_remise"] = {"value": "2026-10-22"}
        self.assertFalse(any("non retrouvés" in a for a in coherence_alerts(d)))

    def test_valeurs_non_verifiees_ne_bloquent_pas(self):
        ok = lambda v: {"value": v, "verified": True}  # noqa: E731
        d = {"objet": "Travaux", "estimation_mad": ok(1e7), "date_limite_remise": ok("2026-10-22T11:00"),
             "ca_minimum_mad": {"value": 5e8, "verified": False},
             "qualifications_exigees": [{"value": "Qualification X classe 9", "verified": False}], "alertes": []}
        g = evaluate(d, {"ca_moyen_mad": 2e7, "agrements": [], "secteurs": ["travaux"]}, datetime(2026, 9, 29))
        self.assertEqual(g["bloquants"], [])
        self.assertTrue(any("non retrouvé" in n for n in g["points_attention"]))

    def test_resume_facultatif_ne_bloque_jamais(self):
        from synthese import resume_llm

        class Lent:
            def complete(self, s, u, timeout=None):
                assert timeout and timeout <= 120
                raise TimeoutError("Request timed out.")
        self.assertIsNone(resume_llm({"objet": "x"}, Lent()))


RC5 = "\n".join(["ARTICLE 11 : CONTENU DU DOSSIER DES CONCURRENTS :", "Conformément aux dispositions de l’article 28 du décret, chaque concurrent est tenu",
                 "de présenter un dossier administratif et technique.", "I.", "DOSSIER ADMINISTRATIF", "Pour chaque concurrent, au moment de la présentation des offres :",
                 "1.", "La ou les pièces justifiant les pouvoirs conférés à la personne agissant au nom du concurrent. Ces",
                 "pièces varient selon la forme juridique du concurrent :", "x S’il s’agit d’un auto-entrepreneur, aucune pièce n’est exigée ;",
                 "2. Une déclaration sur l'honneur, en un exemplaire unique, qui doit comporter les indications et les",
                 "engagements précisés dans le modèle joint en annexe ;",
                 "3. L'original du récépissé du cautionnement provisoire ou l'attestation de la caution personnelle et",
                 "solidaire en tenant lieu, le cas échéant ;",
                 "Le montant du cautionnement provisoire est fixé à la somme de Deux Cent Vingt Sept Mille Huit Cent Dirhams (227 800, 00 DHS).",
                 "4. La convention constitutive du groupement prévue à l’article 150, lorsque le concurrent est un groupement.",
                 "II. DOSSIER TECHNIQUE :", "a) Une note indiquant les moyens humains et technique du concurrent ;",
                 "b) Les attestations de référence originales ou leurs copies certifiées conformes ;",
                 "9 Le CPS signé et cacheté à la dernière page avec la mention manuscrite « lu et accepté » et paraphé",
                 "sur toutes les pages ;", "9 L’attestation de visite des lieux signée et cachetée par le représentant du Maître d’Ouvrage.",
                 "III. DOSSIER OFFRE TECHNIQUE :", "I. La liste des références des travaux similaires :", "Les références doivent être appuyées par...",
                 "II. Un organigramme du personnel qui sera affecté aux travaux du projet :", "IV. DOSSIER OFFRE FINANCIERE :",
                 "9 L’acte d’engagement conformément au modèle ci-joint (annexe I),",
                 "9 Le montant total de l’acte d’engagement doit être libellé en chiffres et en toutes lettres.", "9 Le bordereau des prix - détail estimatif.",
                 "ARTICLE 12 : PRESENTATION DES DOSSIERS DES OFFRES DES CONCURRENTS", "1. Le dossier à présenter par chaque concurrent est mis dans un pli fermé"])
CPS13 = ("9.4 – Pénalités et amendes\na) Pénalités de retard dans l’achèvement des travaux\nA défaut par l'entrepreneur d'avoir terminé les travaux à la date prescrite, "
         "il lui sera appliqué sans mise en demeure\npréalable une pénalité d’un pour mille (1%°) par Jour\ncalendaire de retard du montant du marché initial.\n"
         "Cette pénalité sera plafonnée à 08% du montant du marché initial.")


class TestPiecesEtPenalites(unittest.TestCase):
    def test_pieces_du_rc(self):
        from rules import find_pieces
        pcs = find_pieces([Page("rc.pdf", 5, RC5, "native")])
        by = {}
        for p in pcs:
            by.setdefault(p["value"]["dossier"], []).append(p["value"])
        self.assertEqual({k: len(v) for k, v in by.items()}, {"administratif": 4, "technique": 4, "offre_technique": 2, "offre_financiere": 2})
        self.assertTrue(by["administratif"][0]["intitule"].startswith("La ou les pièces justifiant les pouvoirs"))
        self.assertEqual([p["obligatoire"] for p in by["administratif"]], [True, True, True, False])   # récépissé de caution : exigé ; convention de groupement : « lorsque »
        self.assertIn("Le CPS signé", by["technique"][2]["intitule"])
        self.assertEqual(by["offre_financiere"][1]["intitule"], "Le bordereau des prix - détail estimatif")
        from util import norm
        self.assertTrue(all(norm(p["excerpt"]) in norm(RC5) for p in pcs))   # chaque extrait est retrouvé dans la page (espaces normalisés)

    def test_penalites_chiffrees(self):
        r = find_rules([Page("cps.pdf", 13, CPS13, "native")])
        self.assertEqual(r["penalites_retard"]["value"], "1 pour mille par jour calendaire de retard, plafonnée à 8 % du montant du marché")


class TestSortiesDuModeleDeLUtilisateur(unittest.TestCase):
    """Sorties réelles de Llama 3.1 8B observées sur ce DCE."""

    def test_valeurs_recopiees_et_noms_de_fichier(self):
        from extract import normalize
        d = normalize({"reference": "DCE\\1-RC-SEPTEMBRE-2026.pdf", "objet": "...",
                       "ca_minimum_mad": {"value": 0, "page": 9}, "estimation_mad": {"value": 0},
                       "references_exigees": {"value": "aucune mention de références exigées"},
                       "qualifications_exigees": [{"value": "qualification, classification ou agrément exigé"},
                                                  {"value": "aucune mention de qualification ou classification exigée"}, {"value": "ISO 9001"}],
                       "clauses_eliminatoires": [{"value": "Les concurrents qui n'ont pas donné leur accord à la prorogation sont libérés"},
                                                 {"value": "Toute offre non conforme sera écartée."}],
                       "caution_provisoire": {"value": {"montant_mad": 0, "validite_jours": 0}}})
        self.assertIsNone(d["reference"])
        self.assertIsNone(d["objet"])
        self.assertIsNone(d["ca_minimum_mad"]["value"])
        self.assertIsNone(d["estimation_mad"]["value"])
        self.assertIsNone(d["references_exigees"]["value"])
        self.assertIsNone(d["caution_provisoire"]["value"])
        self.assertEqual([q["value"] for q in d["qualifications_exigees"]], ["ISO 9001"])
        self.assertEqual(len(d["clauses_eliminatoires"]), 1)

    def test_estimation_ttc_detectee_et_dossiers_offre(self):
        from extract import normalize
        d = normalize({"estimation_mad": {"value": "15 186 656,40", "excerpt": "(15.186.656,40 DH TTC)"},
                       "pieces": [{"value": {"dossier": "offre technique", "intitule": "Mémoire"}}]})
        self.assertTrue(d["estimation_mad"]["ttc"])
        self.assertEqual(d["pieces"][0]["value"]["dossier"], "offre_technique")


class TestLectureBPUDegradee(unittest.TestCase):
    def test_alerte_sur_les_numeros_deformes_du_csv_reel(self):
        from bpu import quality_alerts
        bad = [{"numero": "3121 . . .", "designation": "Tuyauterie en tube PEHD PN 16 DN 75 A 90", "quantite": 1800.0},
               {"numero": "311 . .", "designation": "Equipementcompteurgénéral", "quantite": 100.0}]
        a = quality_alerts(bad)
        self.assertEqual(len(a), 1)
        self.assertIn("NON FIABLES", a[0])
        good = [{"numero": "3.1.1", "designation": "Equipement compteur général", "quantite": 1.0}]
        self.assertEqual(quality_alerts(good), [])


class TestRetoursDeLaSecondeLecture(unittest.TestCase):
    def test_pieces_de_l_attributaire_et_cas_echeant(self):
        from rules import find_pieces
        txt = "\n".join(["I. DOSSIER ADMINISTRATIF", "1. Une déclaration sur l'honneur, en un exemplaire unique ;",
                          "2. L'original du récépissé du cautionnement provisoire ou l'attestation de caution, le cas échéant ;",
                          "3. La convention constitutive du groupement, lorsque le concurrent est un groupement.",
                          "Pour le concurrent auquel il est envisagé d’attribuer le marché :",
                          "1) une attestation fiscale délivrée depuis moins d’un an ;", "2) une attestation CNSS ;",
                          "4) des copies certifiées conformes des autorisations requises, le cas échéant ;", "II. DOSSIER TECHNIQUE :",
                          "a) Une note indiquant les moyens humains, mentionnant, le cas échéant, le lieu des prestations ;"])
        pcs = [p["value"] for p in find_pieces([Page("rc.pdf", 5, txt, "native")])]
        g = lambda prefix: next(v for v in pcs if v["intitule"].startswith(prefix))  # noqa: E731
        self.assertTrue(g("Une déclaration")["obligatoire"])
        self.assertTrue(g("L'original du récépissé")["obligatoire"])
        self.assertFalse(g("La convention")["obligatoire"])
        self.assertEqual(g("Une attestation fiscale")["quand"], "attributaire")
        self.assertEqual(g("Une attestation CNSS")["quand"], "attributaire")
        self.assertEqual(g("Une déclaration")["quand"], "depot")
        self.assertFalse(g("Des copies certifiées")["obligatoire"])
        self.assertTrue(g("Une note indiquant")["obligatoire"])
        self.assertEqual(g("Une note indiquant")["quand"], "depot")

    def test_qualifications_vraies_seulement(self):
        from extract import normalize
        d = normalize({"qualifications_exigees": [{"value": "Connaissance des règles de calcul des installations de plomberie"},
                                                  {"value": "Connaissance des normes de l'AFNOR ou de l'UTE"},
                                                  {"value": "Qualification A1 classe 3"}, {"value": "Certification ISO 9001"}]})
        self.assertEqual([q["value"] for q in d["qualifications_exigees"]], ["Qualification A1 classe 3", "Certification ISO 9001"])


if __name__ == "__main__":
    unittest.main()
