"""Données fictives (SYN_) : testent le code, aucune conclusion à en tirer."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import construire_tables as ct

SAISIE = """
@ SYN_1
reference = SYN_REF
acheteur = SYN_ACHETEUR
objet = SYN
categorie = travaux
base = TTC
nb_lots = 3
infructueux = 2
1 | SYN_A | R | 100.00 | =
1 | SYN_B | N | 90.00 | 95.00
1,2 | SYN_C | A
? | SYN_D | T
"""


@pytest.fixture
def tables(tmp_path):
    chemin = tmp_path / "saisie.txt"
    chemin.write_text(SAISIE, encoding="utf-8")
    fiche = ct.lire_saisie(chemin)[0]
    offres = ct.offres_de(fiche)
    return pd.DataFrame(ct.lots_de(fiche, offres)), pd.DataFrame(offres)


def relecture(offres, **saisie):
    table = offres[ct.CLE].assign(verifie="", montant_corrige="", commentaire="")
    for colonne, valeur in saisie.items():
        table.loc[table.entreprise == "SYN_A", colonne] = valeur
    return table


def test_lots_et_offres(tables):
    lots, offres = tables
    assert lots.statut.tolist() == ["attribue", "infructueux", "non_precise"]
    assert lots.nb_deposants.tolist() == [3, 1, 0]
    assert lots.attributaire[0] == "SYN_A" and lots.montant_retenu[0] == 100
    assert len(offres) == 5 and offres.gagnant.sum() == 1
    assert offres.set_index("entreprise").montant_apres["SYN_B"] == 95


def test_relecture_vide_ne_leve_rien(tables):
    lots, offres = tables
    ct.appliquer_relecture(lots, offres, relecture(offres))
    assert offres.a_verifier.all() and lots.a_verifier.all()


@pytest.mark.parametrize("verifie", ["oui", ""])
def test_montant_corrige_applique_partout(tables, verifie):
    lots, offres = tables
    ct.appliquer_relecture(lots, offres, relecture(offres, verifie=verifie, montant_corrige="1 234,50"))
    gagnant = offres[offres.entreprise == "SYN_A"].iloc[0]
    assert gagnant.montant_apres == 1234.5 and gagnant.a_verifier == 0
    assert lots.montant_retenu[0] == 1234.5
    assert lots.a_verifier[0] == 1  # les autres offres du lot ne sont pas relues


def test_code_statut_inconnu_refuse(tmp_path):
    chemin = tmp_path / "s.txt"
    chemin.write_text("@ SYN_1\n1 | SYN_A | X | 10.00", encoding="utf-8")
    with pytest.raises(ValueError):
        ct.lire_saisie(chemin)


def test_valeurs_par_lot():
    assert ct.valeurs_par_lot("", 2) == {}
    assert ct.valeurs_par_lot("10.50", 2) == {"1": 10.5, "2": 10.5}
    assert ct.valeurs_par_lot("1:10.00 ; 3:30.00", 3) == {"1": 10, "3": 30}


def test_estimation_deduite_ignore_les_ecartes():
    offre = {"montant_avant": 100.0, "montant_apres": None, "statut": "retenu"}
    offres = [offre, offre | {"montant_apres": 120.0, "statut": "admis_non_retenu"},
              offre | {"montant_avant": 500.0, "statut": "ecarte_financier"}]
    assert ct.deduire_estimation(105.0, offres) == 100  # moyenne 110 : 2 x 105 - 110
    assert ct.deduire_estimation(105.0, [offre | {"montant_avant": None}]) is None
