"""F.6 - Test à l'aveugle : python src/evaluation_aveugle.py

Le modèle figé le 04/12/2026 (models/modele_F_gele_2026-12-04.joblib) prédit les PV collectés après lui.
Aucun réglage n'est fait ici. Les repères utilisent seulement les données d'apprentissage du modèle figé.
Sortie : reports/test_aveugle_F.md
"""
import joblib
import numpy as np
import pandas as pd

import modele as m
import regle
from analyses import RACINE, RAPPORTS, TRAITES, bootstrap_par_ao, prix_par_offre, verifier_prix_reference
from nettoyage import tableau
from rapport_modele import pc, table_calibration, table_mesures

# Les 5 premiers PV en page web étaient dans l'apprentissage du modèle figé.
DEJA_VUS = {"FOUR_01_5-2026-BR", "FOUR_02_20-2026-DRANEFDT-DPANEFOZ", "FOUR_03_01-2026-BR", "SERV_101_20-2026-ABHGZR",
            "TRAV_101_18-2026-ABHGZR"}


def evaluer() -> dict:
    jeu = pd.read_csv(TRAITES / "jeu_propre.csv", sep=";", encoding="utf-8-sig", low_memory=False, dtype={"lot": str})
    f = joblib.load(RACINE / "models" / "modele_F_gele_2026-12-04.joblib")
    neuf = (jeu.collecte == "lot3") & ~jeu.id_ao.isin(DEJA_VUS)
    ancien = (jeu.collecte != "lot3") | jeu.id_ao.isin(DEJA_VUS)
    _, m1, m2 = m.preparer(jeu)
    d, _ = m.offres_prix(jeu, m2 & neuf)
    passe, _ = m.offres_prix(jeu, m2 & ancien)
    y, g, n, cat = d.cible_gagne.astype(int).to_numpy(), d.id_ao.to_numpy(), d.n.to_numpy(), d.categorie.to_numpy()
    taux_cat = passe.groupby("categorie").cible_gagne.mean()
    sans = {"Taux global": np.full(len(y), f["prix"]["taux"]), "Taux par catégorie": d.categorie.map(taux_cat).to_numpy(float),
            "Règle et prix": regle.predire_sans_n(f["prix"], d.ecart, cat)}
    avec = {"1 chance sur n": 1 / n, "Règle et prix, n juste": regle.predire(f["prix"], d.ecart, n, cat),
            "Règle et prix, n deux fois trop grand": regle.predire(f["prix"], d.ecart, 2 * n, cat),
            "Règle et prix, n deux fois trop petit": regle.predire(f["prix"], d.ecart, np.maximum(2, n // 2), cat)}
    sans, avec = ({k: np.asarray(p, float)[None] for k, p in s.items()} for s in (sans, avec))
    e1 = jeu[m1 & neuf]
    return {"d": d, "y": y, "g": g, "sans": sans, "avec": avec, "mesures_sans": m.mesurer(y, sans, g),
            "mesures_avec": m.mesurer(y, avec, g, reference="1 chance sur n"),
            "admis": (int(e1.cible_admis.sum()), len(e1), e1.id_ao.nunique(), bootstrap_par_ao(e1.assign(v=e1.cible_admis.astype(float)), "v")),
            "taux_admis": f["etapes"]["admis"]["taux"], "taux": f["prix"]["taux"],
            "regle": verifier_prix_reference(prix_par_offre(jeu[neuf]))}


def rediger(r: dict) -> str:
    d, lots = r["d"], r["d"].id_lot.to_numpy()
    taille = d.groupby("id_lot").size()
    groupes = [("2 offres", taille == 2), ("3 ou 4", taille.between(3, 4)), ("5 et plus", taille >= 5), ("Tous", taille > 0)]
    bas = (d.montant_final == d.groupby("id_lot").montant_final.transform("min")).to_numpy(float)[None]
    lignes = []
    for nom, p in (("Hasard", r["avec"]["1 chance sur n"]), ("Règle et prix, n juste", r["avec"]["Règle et prix, n juste"]),
                   ("Règle et prix, n inconnu", r["sans"]["Règle et prix"]), ("Le moins-disant gagne *", bas)):
        b = m.bon_gagnant(lots, r["y"], p)
        lignes.append([nom, *(pc(b[q].mean()) for _, q in groupes)])
    ref = r["regle"]
    lignes.append(["Règle du décret *", *(pc(ref[q].regle_respectee.mean()) for q in
                                         (ref.n == 2, ref.n.between(3, 4), ref.n >= 5, ref.n > 0))])
    k, n, ao, (ic_bas, ic_haut) = r["admis"]
    exceptions = ref[ref.regle_respectee == 0]
    return f"""# Test à l'aveugle du modèle (F.6)

Généré par `src/evaluation_aveugle.py` ; ne pas modifier à la main.

Le modèle a été figé le 04/12/2026, **avant** la lecture de ces PV. Rien n'a été réglé sur eux.
Nouveaux PV : 45 appels d'offres (AO), dont {d.id_ao.nunique()} utilisables à l'étape 2 ({d.id_lot.nunique()} lots, {len(d)} offres), ouverts du {d.date_reference.min()} au {d.date_reference.max()}.
Les lignes avec * utilisent les prix des concurrents : repères après coup.

## Étape 1 : P(admis)

Le modèle annonce {pc(r['taux_admis'])} pour tout le monde. Observé : {k} offres admises sur {n}, soit {pc(k / n)} (IC 95 % : {pc(ic_bas)} à {pc(ic_haut)}, {ao} AO).

## Étape 2, nombre d'offres inconnu

Taux de victoire observé : {pc(r['y'].mean())} ; taux d'apprentissage : {pc(r['taux'])}.

{table_mesures(r['mesures_sans'], 'Taux global')}

## Étape 2, nombre d'offres supposé

{table_mesures(r['mesures_avec'], '1 chance sur n')}

## L'offre la mieux notée du lot est-elle la gagnante ?

{tableau(pd.DataFrame(lignes, columns=["Méthode", *(f"{a} ({int(q.sum())} lots)" for a, q in groupes)]))}

## Calibration, nombre d'offres bien supposé

{table_calibration(r['y'], r['avec']['Règle et prix, n juste'], r['g'])}

## Lots où la règle du décret ne désigne pas le gagnant ({len(exceptions)} sur {len(ref)})

{tableau(exceptions[["reference", "lot", "n", "critere", "estimation", "prix_reference_calcule", "offre_attendue", "offre_gagnante"]].round(2))}
"""


if __name__ == "__main__":
    (RAPPORTS / "test_aveugle_F.md").write_text(rediger(evaluer()), encoding="utf-8")
    print("reports/test_aveugle_F.md écrit")
