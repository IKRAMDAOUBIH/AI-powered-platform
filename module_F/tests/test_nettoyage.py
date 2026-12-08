"""Données fictives (SYN_) : testent le code, aucune conclusion à en tirer."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import nettoyage as n


@pytest.mark.parametrize("brut, attendu", [
    ("Sté SYN Béton S.A.R.L. A.U.", "SYN BETON"),
    ("STE SYN SARLAU", "SYN"),
    ("SYN-FI & CO SARL- AU", "SYN FI & CO"),
    ("SYN ETUDES (SE)", "SYN ETUDES"),
    ("SANOFI AUTO", "SANOFI AUTO"),  # SA et AU ne sont retirés que s'ils sont des mots entiers
    ("SA", "SA"),  # jamais de nom vide
])
def test_noms(brut, attendu):
    assert n.normaliser_entreprise(brut) == attendu


def test_groupement_independant_de_l_ordre_et_alias():
    alias = {"SYN B": "SYN BETA"}
    assert n.nom_unifie("GROUPEMENT SYN B SARL / SYN A", alias) == "SYN A + SYN BETA"
    assert n.nom_unifie("Groupement STE SYN A / SYN B", alias) == "SYN A + SYN BETA"


def offres(montants, base="non_precise", medical=False):
    return pd.DataFrame({"id_ao": "SYN_1", "montant_final": montants, "base": base, "medical": medical})


def test_base_deduite_seulement_si_toutes_les_offres_concordent():
    assert (n.deduire_base(offres([120.0, 240.0])) == "TTC").all()
    assert (n.deduire_base(offres([120.0, 100.0])) == "non_precise").all()
    assert (n.deduire_base(offres([120.0, None])) == "non_precise").all()
    assert (n.deduire_base(offres([120.0, 240.0], medical=True)) == "non_precise").all()
    assert (n.deduire_base(offres([120.0, 240.0], base="HT")) == "HT").all()


def test_conversion_tva():
    t = pd.DataFrame({"montant_final": [120.0, 100.0, 120.0, 50.0],
                      "base_retenue": ["TTC", "HT", "TTC", "non_precise"],
                      "medical": [False, False, True, False]})
    n.ajouter_ht_ttc(t)
    assert t.montant_ht.tolist()[:2] == [100, 100] and t.montant_ttc.tolist()[:3] == [120, 120, 120]
    assert t.montant_ht[2:].isna().all() and pd.isna(t.montant_ttc[3])


def test_bons_de_commande():
    ligne = {"statut": "Attribué", "publie_le": "03/12/2026 à 16:00", "reference": "SYN", "objet": "SYN",
             "acheteur": "SYN", "nb_devis_recus": 2, "entreprise_attributaire": "STE SYN A",
             "montant_ttc": "192 504,50 MAD", "filtre_categorie": "Travaux", "page_source": 1}
    vide = ligne | {"statut": "Infructueux", "entreprise_attributaire": "—", "montant_ttc": "—"}
    t = n.nettoyer_bons(pd.DataFrame([ligne, ligne | {"page_source": 2}, vide]), {})
    assert len(t) == 2
    assert t.montant_ttc_num.iloc[0] == 192504.5 and pd.isna(t.montant_ttc_num.iloc[1])
    assert t.date_publication.iloc[0] == "2026-12-03 16:00"


def test_cibles_deux_etapes():
    lots = pd.DataFrame([{"id_lot": f"SYN#{i}", "id_ao": f"SYN{i == 4}", "statut": s} for i, s in
                         enumerate(["attribue", "infructueux", "attribue", "attribue"], 1)])
    for c in ["reference", "acheteur", "objet", "procedure", "categorie", "lieu", "nb_lots", "date_publication",
              "date_limite_remise", "date_ouverture", "date_achevement", "critere_attribution", "type_montant",
              "collecte"]:
        lots[c] = "SYN"
    lots["classement"] = ["prix", "prix", "prix", "prix_identiques"]
    for c in ["estimation_administration", "estimation_source", "estimation_deduite", "prix_reference"]:
        lots[c] = None
    lignes = [("1", "A", "retenu", 1, 10, ""), ("1", "B", "ecarte_financier", 0, 20, ""),
              ("1", "C", "ecarte_admin", 0, None, ""), ("1", "D", "non_precise", 0, None, ""),
              ("2", "A", "ecarte_financier", 0, 10, ""),
              ("3", "A", "retenu", 1, 10, ""), ("3", "B", "admis_non_retenu", 0, 9, "plafond de 3 lots atteint"),
              ("4", "A", "retenu", 1, 10, ""), ("4", "B", "admis_non_retenu", 0, 10, "")]
    o = pd.DataFrame([{"id_lot": f"SYN#{l}", "id_ao": f"SYN{l == '4'}", "lot": l, "entreprise": e, "montant_avant": m,
                       "montant_apres": None, "base": "TTC", "statut": s, "motif": mo, "gagnant": g, "doute": "",
                       "a_verifier": 1} for l, e, s, g, m, mo in lignes])
    jeu = n.construire_jeu(lots, o, {}, {})
    assert jeu.cible_admis.fillna(-1).tolist() == [1, 1, 0, -1, 1, 1, 1, 1, 1]
    # lot 1 : vrai choix entre A et B ; lot 2 infructueux ; lot 3 : B écarté par le plafond, donc pas de choix ; lot 4 tiré au sort
    assert jeu.utilisable_etape2.tolist() == [1, 1, 0, 0, 0, 0, 0, 0, 0]
    assert jeu.cible_gagne.dropna().tolist() == [1, 0]
