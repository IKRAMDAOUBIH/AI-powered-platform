"""Données fictives (SYN_) : testent le code, aucune conclusion à en tirer."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import modele as m
import prediction as p
import regle
import variables as v

INTERDITES = {"statut_offre", "statut_lot", "motif", "gagnant", "montant_apres", "montant_min_apres", "montant_final",
              "montant_ttc", "montant_ht", "elimine_par_plafond", "tirage_au_sort", "deposant_unique",
              "nb_candidats_lot", "utilisable_etape2", "prix_reference", "estimation_deduite", "classement",
              "doute_offre", "montant_douteux", "a_verifier", "cible_admis", "cible_gagne"}


def jeu_fictif(n_ao=40, par_ao=5):
    g = np.random.default_rng(0)
    n = n_ao * par_ao
    ao = np.repeat(np.arange(n_ao), par_ao)
    dates = pd.DatetimeIndex(np.datetime64("2026-01-01", "D") + ao.astype("timedelta64[D]"))
    t = pd.DataFrame({"id_ao": [f"SYN_{i:02d}" for i in ao], "entreprise_unifiee": [f"SYN E{i}" for i in g.integers(0, 30, n)],
                      "categorie": g.choice(["fournitures", "services", "travaux"], n_ao)[ao], "medical": 0,
                      "procedure": g.choice(["AOO", "AOOS", "AOOI"], n_ao)[ao], "nb_lots": 1, "groupement": 0,
                      "date_reference": dates.strftime("%Y-%m-%d"),
                      "date_achevement": (dates + np.timedelta64(3, "D")).strftime("%Y-%m-%d"),
                      "montant_avant": g.uniform(1e5, 1e6, n), "estimation_comparable": 5e5,
                      "gagnant": (np.arange(n) % par_ao == 0).astype(int), "synthetique": 1})
    return t


def test_liste_blanche_sans_colonne_interdite():
    assert not INTERDITES & set(v.ENTREES)
    assert "montant_log10" not in v.VARIABLES_ADMIS  # son absence trahit les dossiers écartés


def test_variables_insensibles_aux_concurrents_et_au_resultat_de_l_ao():
    t = jeu_fictif()
    x = v.construire(t, v.historique(t, t))
    i = 100
    ao = t.id_ao[i]
    autre = t.copy()
    concurrents = (t.id_ao == ao) & (t.index != i)
    autre.loc[concurrents, "montant_avant"] *= 0.5
    autre.loc[t.id_ao >= ao, "gagnant"] = 1 - autre.loc[t.id_ao >= ao, "gagnant"]  # cet AO et tous les suivants
    y = v.construire(autre, v.historique(autre, autre))
    pd.testing.assert_series_equal(x.loc[i], y.loc[i])


def test_historique_seulement_resultats_deja_connus():
    t = pd.DataFrame({"id_ao": ["SYN_A", "SYN_B", "SYN_C", "SYN_D"], "entreprise_unifiee": "SYN E",
                      "date_reference": ["2026-01-01", "2026-01-05", "2026-01-10", "2026-01-11"],
                      "date_achevement": ["2026-01-05", "2026-01-20", None, "2026-01-30"], "gagnant": [1, 1, 1, 0]})
    h = v.historique(t, t)
    # A s'achève le jour de B (pas strictement avant) ; B pas encore connu pour D ; C sans date
    assert h.ao_connus.tolist() == [0, 0, 1, 1] and h.ao_gagnes.tolist() == [0, 0, 1, 1]


def test_aucun_ao_partage_entre_apprentissage_et_test():
    g = jeu_fictif().id_ao.to_numpy()
    vus = np.zeros(len(g))
    for _, a, b in m.decoupages(len(g), g, repetitions=2):
        assert not set(g[a]) & set(g[b])
        vus[b] += 1
    assert (vus == 2).all()


def test_mesures_connues():
    y, g = np.array([1, 0, 1, 0]), np.array(["a", "b", "c", "d"])
    t = m.mesurer(y, {"Taux global": np.full((1, 4), 0.5), "parfait": np.array([[0.9, 0.1, 0.9, 0.1]])}, g).set_index("methode")
    assert t.log_loss["Taux global"] == pytest.approx(np.log(2)) and t.brier["parfait"] == pytest.approx(0.01)
    assert t.auc["parfait"] == 1 and t.gain_bas["parfait"] > 0
    assert m.bon_gagnant(["l"] * 4, np.array([1, 0, 0, 0]), np.full((1, 4), 0.2)).mean() == 0.25  # égalité partagée


def lots_fictifs():
    """Lots de 2, 4, 7 et 12 offres jugés par la règle du décret."""
    g = np.random.default_rng(1)
    lignes = []
    for i in range(48):
        n = (2, 4, 7, 12)[i % 4]
        e = g.uniform(-0.1, 0.15, n)
        ref = e.mean() / 2
        gagnant = np.where(e <= ref, e, -9).argmax() if (e <= ref).any() else e.argmin()
        lignes += [{"id_lot": f"SYN_{i}#1", "id_ao": f"SYN_{i}", "categorie": "travaux", "ecart": x, "ecart_final": x,
                    "n": n, "cible_gagne": int(j == gagnant)} for j, x in enumerate(e)]
    return pd.DataFrame(lignes)


def modele_prix():
    d = lots_fictifs()
    return regle.entrainer(d, regle.courbes(d)) | {"ao": 60, "lots": 60, "taux": float(d.cible_gagne.mean())}


def gagne_reel(moi, autres):
    """Règle écrite naïvement, pour contrôler la version rapide."""
    tous = np.array([moi, *[a for a in autres if -0.2 <= a <= 0.2]])
    ref = tous.mean() / 2
    dessous = tous[tous <= ref + 1e-12]
    return float(not -0.2 <= moi <= 0.2 or moi != (dessous.max() if len(dessous) else tous.min())) == 0


def test_courbe_identique_a_la_regle_naive():
    g = np.random.default_rng(3)
    for n in (2, 3, 8):
        e = g.uniform(-0.25, 0.25, n)
        c = regle.courbe_lot(e, "travaux")
        for i in range(3, len(regle.GRILLE), 37):
            moi = regle.GRILLE[i]
            attendu = np.mean([gagne_reel(moi, np.delete(e, j)) for j in range(n)])
            assert c[i] == pytest.approx(attendu), (n, moi)


def test_lissage_garde_une_constante():
    assert np.allclose(regle.lisser(np.full(len(regle.GRILLE), 0.3))[(regle.GRILLE <= 0.2)], 0.3)


def test_seuils_du_decret():
    c = regle.courbe_lot(np.array([0.0, 0.05]), "travaux")
    assert regle.lire_courbe(c, 0.21) == 0 and regle.lire_courbe(c, -0.21) == 0 and regle.lire_courbe(c, -0.2) > 0
    # plancher de la catégorie de l'offre : -22 % possible en services, pas en travaux
    plein = {k: np.ones(len(regle.GRILLE)) for k in range(4)}
    assert regle.chances(plein, [-0.22, -0.22], [2, 2], ["services", "travaux"]).tolist() == [1, 0]


def test_chances_d_apprentissage_sans_le_meme_ao():
    """Changer les prix des concurrents d'un AO ne change pas les chances calculées pour cet AO."""
    d = lots_fictifs()
    c = regle.courbes(d)
    ici = d.id_ao == "SYN_5"
    autre = d.copy()
    autre.loc[ici, "ecart_final"] = 0.19
    c2 = regle.courbes(autre)
    f = lambda t: regle.courbes_par_classe(t[t.index.get_level_values("id_ao") != "SYN_5"])
    a, b = (regle.chances(f(t), d.ecart[ici], d.n[ici], d.categorie[ici]) for t in (c, c2))
    assert (a == b).all() and not c.equals(c2)


@pytest.fixture(scope="module")
def fiche():
    t = jeu_fictif()
    x = v.construire(t, v.historique(t, t))
    y, g = t.gagnant.to_numpy(), t.id_ao.to_numpy()
    def e(variables, utiliser):
        return {"modele": m.logistique(x[variables], y, g), "variables": variables, "taux": 0.8, "ao": 40,
                "offres": 200, "utiliser_modele": utiliser}
    return {"etapes": {"admis": e(v.VARIABLES_ADMIS, False), "sans_estimation": e(v.VARIABLES_GAGNE, True)},
            "prix": modele_prix(), "gain_prouve": {"sans_n": False, "avec_n": True}, "montant_min_max": [1e5, 1e6]}


def test_contributions_redonnent_la_probabilite(fiche):
    t = jeu_fictif()
    x = v.construire(t, v.historique(t, t))[v.VARIABLES_GAGNE]
    modele = fiche["etapes"]["sans_estimation"]["modele"]
    z = modele["modele"].intercept_[0] + p.contributions(modele, x).sum(axis=1)
    assert np.allclose(p.sigmoide(z), modele.predict_proba(x)[:, 1])
    assert set(p.GROUPES) == set(v.VARIABLES_GAGNE)  # aucune variable oubliée dans l'explication


def test_predire_avec_estimation(fiche):
    r = p.predire("travaux", 500_000, estimation=500_000, nb_offres=4, fiche=fiche)
    assert r["probabilite_admis"] == 0.8  # étape 1 : taux moyen car modèle non utilisé
    assert r["probabilite_gagne"] == pytest.approx(0.8 * r["probabilite_gagne_si_admis"], abs=1e-3)
    # les effets s'ajoutent : taux moyen + concurrence + prix = probabilité
    total = 100 * fiche["prix"]["taux"] + sum(f["effet_points"] for f in r["explication"])
    assert total == pytest.approx(100 * r["probabilite_gagne_si_admis"], abs=0.2)
    assert r["confiance"] == "moyenne" and r["scenarios"][1]["probabilite_gagne"] == r["probabilite_gagne"]
    g = r["prix_gagnant_estime"]
    assert g["fourchette"][0] <= g["prix_median"] <= g["fourchette"][1] and g["lots_observes"] > 0
    cher = p.predire("travaux", 625_000, estimation=500_000, nb_offres=4, fiche=fiche)
    assert any("excessive" in l for l in cher["limites"])
    assert cher["probabilite_gagne"] < r["probabilite_gagne"]


def test_predire_sans_estimation_ou_sans_concurrence(fiche):
    r = p.predire("travaux", 500_000, fiche=fiche)
    assert r["confiance"] == "faible" and r["scenarios"] == [] and r["ecart_estimation_pct"] is None
    assert r["prix_gagnant_estime"] is None
    r = p.predire("travaux", 500_000, estimation=480_000, fiche=fiche)
    assert r["confiance"] == "faible" and len(r["scenarios"]) == 4
    assert any("hors de la plage" in l for l in p.predire("travaux", 5, fiche=fiche)["limites"])


@pytest.mark.parametrize("erreur", [{"categorie": "autre"}, {"montant_propose": 0}, {"estimation": -1},
                                    {"ao_connus": 1, "ao_gagnes": 2}, {"nb_offres": 1}])
def test_entrees_refusees(fiche, erreur):
    with pytest.raises(ValueError):
        p.predire(**({"categorie": "travaux", "montant_propose": 1000.0, "fiche": fiche} | erreur))


def test_seuils_lus_dans_le_fichier_du_decret():
    assert regle.PLAFOND == 0.20 and regle.PLANCHERS == {"travaux": -0.20, "fournitures": -0.25, "services": -0.25}
    assert regle.DECRET["version"] and regle.DECRET["source"].startswith("https://")


def test_prix_gagnant_par_concurrence_puis_par_categorie():
    m = {"gagnants": {"ecart": np.r_[np.full(12, -0.10), np.full(12, 0.05)],
                      "classe": np.r_[np.zeros(12, int), np.full(12, 2)], "categorie": np.array(["travaux"] * 6 + ["services"] * 18)}}
    assert regle.prix_gagnant(m, "travaux", 2)["mediane"] == pytest.approx(-0.10)   # lots à 2 offres
    assert regle.prix_gagnant(m, "travaux", 7)["mediane"] == pytest.approx(0.05)    # lots de 5 à 9 offres
    r = regle.prix_gagnant(m, "services")                                          # 18 lots de services
    assert r["lots"] == 18 and r["q25"] <= r["mediane"] <= r["q75"]
    assert regle.prix_gagnant(m, "travaux")["selection"] == "tous les lots"        # 6 lots : trop peu


def test_boosting_sans_prix_des_concurrents():
    t = jeu_fictif()
    x = v.construire(t, v.historique(t, t))
    d = t.assign(ecart=0.0)
    colonnes = set(m.x_boosting(x, d, np.full(len(d), 4)))
    assert colonnes == set(v.VARIABLES_GAGNE) | {"ecart_estimation", "log_n"} and not colonnes & INTERDITES


def test_historique_acheteur_seulement_ao_deja_juges():
    t = pd.DataFrame({"id_ao": ["SYN_A", "SYN_A", "SYN_B", "SYN_C", "SYN_D"], "id_lot": ["A1", "A1", "B1", "C1", "D1"],
                      "acheteur_unifie": ["COMMUNE SYN"] * 4 + ["AGENCE SYN"],
                      "date_reference": ["2026-01-01", "2026-01-01", "2026-02-01", "2026-01-10", "2026-03-01"],
                      "date_achevement": ["2026-01-05", "2026-01-05", "2026-02-10", "2026-02-20", "2026-03-05"],
                      "cible_admis": [1, 0, 1, 1, 1]})
    h = v.historique_acheteur(t, t)
    # B et C voient A (jugé le 5/01) ; B ne voit pas C (jugé le 20/02) ; D est un autre acheteur
    assert h.acheteur_ao.tolist() == [0, 0, 1, 1, 0]
    assert h.loc[2, ["admises", "ecartees"]].tolist() == [1, 1]
    # changer le sort des offres d'un AO ne change pas ses propres variables
    autre = t.assign(cible_admis=[0, 0, 0, 0, 0])
    assert v.historique_acheteur(autre, autre).loc[0].tolist() == h.loc[0].tolist()


def test_type_acheteur():
    assert [v.type_acheteur(n) for n in ["COMMUNE DE SYN", "CENTRE HOSPITALIER SYN", "DIRECTION REGIONALE SYN",
                                         "RABAT REGION AMENAGEMENT", "AGENCE SYN"]] == \
        ["collectivite", "sante", "etat", "etablissement", "etablissement"]
