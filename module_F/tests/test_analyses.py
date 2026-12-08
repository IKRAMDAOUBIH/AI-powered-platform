"""Données fictives (SYN_) : testent le code, aucune conclusion à en tirer."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import analyses as a


def lot(prix, gagnant):
    return pd.DataFrame({"montant_final": prix, "gagnant": [int(i == gagnant) for i in range(len(prix))]})


def test_regles():
    milieu = lot([60.0, 95.0, 100.0, 145.0], 1)  # moyenne 100 : l'offre à 100 est la plus proche sans dépasser
    assert a.gain_selon_regle(milieu, "moins_disant") == 0
    assert a.gain_selon_regle(milieu, "proche_moyenne") == 0
    assert a.gain_selon_regle(lot([60.0, 95.0, 100.0, 145.0], 2), "proche_moyenne") == 1
    assert a.gain_selon_regle(lot([10.0, 20.0], 0), "moins_disant") == 1


def test_egalite_partagee():
    egal = lot([0.1 + 0.2, 0.1 + 0.2, 0.1 + 0.2], 0)
    assert a.gain_selon_regle(egal, "moins_disant") == pytest.approx(1 / 3)
    assert a.gain_selon_regle(egal, "proche_moyenne") == pytest.approx(1 / 3)


def test_wilson():
    bas, haut = a.wilson(5, 10)
    assert bas == pytest.approx(0.2366, abs=1e-3) and haut == pytest.approx(0.7634, abs=1e-3)
    assert a.wilson(0, 8)[0] == 0 and a.wilson(0, 8)[1] > 0.3


def test_bootstrap_tire_des_ao_entiers():
    # 1 AO de 100 lots gagnés et 1 AO d'un lot perdu : l'intervalle doit rester très large
    t = pd.DataFrame({"id_ao": ["SYN_1"] * 100 + ["SYN_2"], "x": [1] * 100 + [0]})
    assert a.bootstrap_par_ao(t, "x") == (0, 1)


def test_prix_de_reference():
    t = pd.DataFrame({"id_lot": "SYN#1", "reference": "SYN", "lot": "1", "id_ao": "SYN", "estimation_comparable": 100.0,
                      "critere_attribution": "SYN",
                      "prix_reference": None, "montant_final": [90.0, 101.0, 106.0, 111.0, 10.0],
                      "statut_offre": ["admis_non_retenu", "retenu", "admis_non_retenu", "admis_non_retenu",
                                       "ecarte_financier"], "gagnant": [0, 1, 0, 0, 0]})
    r = a.verifier_prix_reference(t).iloc[0]  # moyenne des admis 102, donc P = 101
    assert r.prix_reference_calcule == 101 and r.offre_attendue == 101 and r.regle_respectee == 1
