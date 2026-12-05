"""F.5 et F.6 - Entraînement et évaluation : python src/modele.py   (quelques minutes)

Entrée  : data/processed/jeu_propre.csv
Sorties : models/modele_F.joblib, reports/rapport_F.md, reports/tables/modele_*.csv, reports/figures/6_*.png et 7_*.png

Deux étapes : P(admis), puis P(gagne | admis). P(gagne) = produit des deux.
L'étape 2 livrée rejoue la règle du prix de référence sur des lots passés (regle.py) ; elle demande l'estimation
publiée dans l'avis et, si possible, un nombre d'offres supposé.
Chaque mesure vient d'appels d'offres que le modèle n'a pas vus (GroupKFold par AO, plusieurs découpages).
"""
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GridSearchCV, GroupKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

if __name__ == "__main__":
    matplotlib.use("Agg")
import matplotlib.pyplot as plt

import regle
import variables as v
from analyses import BLEU, ENCRE2, GRIS, RACINE, RAPPORTS, TRAITES, titre

PLIS, REPETITIONS, TIRAGES = 5, 20, 2000
COUPURE = "2026-07-01"  # validation temporelle : apprentissage avant, test après
GRILLE_C = [0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0]
EPS = 1e-6


# ---------- modèles ----------
def logistique(x, y, groupes):
    """Régression logistique ; la force de régularisation est choisie par validation interne groupée."""
    pipe = Pipeline([("echelle", StandardScaler()), ("modele", LogisticRegression(max_iter=1000))])
    interne = GroupKFold(PLIS, shuffle=True, random_state=0)
    return GridSearchCV(pipe, {"modele__C": GRILLE_C}, scoring="neg_log_loss", cv=interne).fit(
        x, y, groups=groupes).best_estimator_


def arbre(x, y, groupes):
    return DecisionTreeClassifier(max_depth=3, min_samples_leaf=40, random_state=0).fit(x, y)


def boosting(x, y, groupes=None):
    """Gradient boosting peu profond, proposé par la fiche technique. Réglages fixés à l'avance, sans recherche :
    une recherche sur si peu de données ajouterait surtout du surapprentissage."""
    return GradientBoostingClassifier(n_estimators=150, max_depth=2, learning_rate=0.05, subsample=0.8,
                                      min_samples_leaf=20, random_state=0).fit(x, y)


def x_boosting(x: pd.DataFrame, d: pd.DataFrame, n=None) -> pd.DataFrame:
    """Variables de la fiche technique : nature du marché, montant, profil (historique), écart à l'estimation, et le
    nombre d'offres s'il est supposé. Jamais les prix des concurrents."""
    t = x.loc[d.index, v.VARIABLES_GAGNE].assign(ecart_estimation=d.ecart.to_numpy())
    return t if n is None else t.assign(log_n=np.log(np.asarray(n, float)))


def logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def calibreur(modele, x, y, groupes):
    """Calibration de Platt, apprise sur des prédictions hors échantillon."""
    p = cross_val_predict(modele, x, y, groups=groupes, method="predict_proba",
                          cv=GroupKFold(PLIS, shuffle=True, random_state=1))[:, 1]
    return LogisticRegression(C=1e6).fit(logit(p)[:, None], y)


def proba(modele, x):
    return modele.predict_proba(x)[:, 1]


# ---------- validation ----------
def decoupages(n, groupes, repetitions=REPETITIONS):
    for r in range(repetitions):
        for a, b in GroupKFold(PLIS, shuffle=True, random_state=r).split(np.zeros(n), groups=groupes):
            yield r, a, b


def taux_par_groupe(cle, y, a, b):
    """Taux observé dans l'échantillon d'apprentissage pour chaque valeur de la clé (taux global si inconnue)."""
    taux = pd.Series(y[a]).groupby(np.asarray(cle)[a]).mean()
    return pd.Series(np.asarray(cle)[b]).map(taux).fillna(y[a].mean()).to_numpy()


def valider(x, y, groupes, categorie, reperes: dict) -> dict[str, np.ndarray]:
    """Prédictions hors échantillon : {nom: tableau (répétitions, offres)}."""
    noms = ["Taux global", "Taux par catégorie", "Régression logistique", "Logistique calibrée (Platt)",
            "Arbre (profondeur 3)", "Gradient boosting"]
    sorties = {n: np.zeros((REPETITIONS, len(y))) for n in
               noms + list(reperes)}
    for r, a, b in decoupages(len(y), groupes):
        xa, ya, ga, xb = x.iloc[a], y[a], groupes[a], x.iloc[b]
        m = logistique(xa, ya, ga)
        p = proba(m, xb)
        sorties["Taux global"][r, b] = ya.mean()
        sorties["Taux par catégorie"][r, b] = taux_par_groupe(categorie, y, a, b)
        sorties["Régression logistique"][r, b] = p
        sorties["Logistique calibrée (Platt)"][r, b] = proba(calibreur(m, xa, ya, ga), logit(p)[:, None])
        sorties["Arbre (profondeur 3)"][r, b] = proba(arbre(xa, ya, ga), xb)
        sorties["Gradient boosting"][r, b] = proba(boosting(xa, ya), xb)
        for nom, cle in reperes.items():
            sorties[nom][r, b] = taux_par_groupe(cle, y, a, b)
    return sorties


# ---------- mesures ----------
def pertes(y, p):
    p = np.clip(p, EPS, 1 - EPS)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p)), (p - y) ** 2


def tirages_par_ao(groupes, tirages=TIRAGES):
    """Poids de chaque offre quand on retire au sort des appels d'offres entiers."""
    codes, uniques = pd.factorize(np.asarray(groupes))
    g = np.random.default_rng(0)
    for _ in range(tirages):
        yield np.bincount(g.integers(0, len(uniques), len(uniques)), minlength=len(uniques))[codes]


def mesurer(y, sorties, groupes, reference="Taux global") -> pd.DataFrame:
    poids = np.array(list(tirages_par_ao(groupes)))
    total = poids.sum(1)
    ll = {n: pertes(y, p)[0].mean(0) for n, p in sorties.items()}
    br = {n: pertes(y, p)[1].mean(0) for n, p in sorties.items()}
    lignes = []
    for nom, p in sorties.items():
        ecarts = poids @ (ll[nom] - ll[reference]) / total
        if nom == "Taux global":  # une constante ne classe rien : AUC 0,5 par définition
            auc, auc_ic = 0.5, (np.nan, np.nan)
        else:
            auc = np.mean([roc_auc_score(y, q) for q in p])
            auc_ic = np.percentile([roc_auc_score(y, p[i % len(p)], sample_weight=w)
                                    for i, w in enumerate(poids) if 0 < w @ y < w.sum()], [2.5, 97.5])
        lignes.append({"methode": nom, "auc": auc, "auc_bas": auc_ic[0], "auc_haut": auc_ic[1],
                       "log_loss": ll[nom].mean(), "brier": br[nom].mean(),
                       "gain_log_loss": -(ll[nom] - ll[reference]).mean(),
                       "gain_bas": -np.percentile(ecarts, 97.5), "gain_haut": -np.percentile(ecarts, 2.5)})
    return pd.DataFrame(lignes)


def seuil(y, p, positif=1) -> tuple[float, float, float]:
    """Alerte quand la probabilité du cas cherché dépasse sa fréquence moyenne : part signalée, précision, rappel."""
    cible, score = (y, p) if positif else (1 - y, 1 - p)
    s = score > cible.mean()
    trouves = (s * cible).sum(1)
    return s.mean(), np.mean(trouves / np.maximum(s.sum(1), 1)), np.mean(trouves / cible.sum())


def bon_gagnant(lots, y, p) -> pd.Series:
    """Pour chaque lot, probabilité que l'offre la mieux notée soit la gagnante (égalités partagées)."""
    r = []
    for q in np.round(p, 9):
        t = pd.DataFrame({"lot": lots, "y": y, "q": q})
        t = t[t.q == t.groupby("lot").q.transform("max")]
        r.append(t.groupby("lot").y.mean())
    return pd.concat(r, axis=1).mean(axis=1)


def calibration(y, p, classes=5) -> pd.DataFrame:
    """Probabilité annoncée (moyenne des découpages) et fréquence observée, par classes d'effectifs proches."""
    t = pd.DataFrame({"y": y, "p": p.mean(0)})
    t["classe"] = pd.qcut(t.p, classes, duplicates="drop")
    return t.groupby("classe", observed=True).agg(annonce=("p", "mean"), observe=("y", "mean"), offres=("y", "size"))


def ic_classes(y, p, groupes, classes=5):
    codes = pd.qcut(p.mean(0), classes, duplicates="drop", labels=False)
    valeurs = [[np.average(y[codes == k], weights=w[codes == k]) if w[codes == k].sum() else np.nan
                for k in range(codes.max() + 1)] for w in tirages_par_ao(groupes)]
    return np.nanpercentile(valeurs, [2.5, 97.5], axis=0)


def coefficients(modele, x, y, groupes, tirages=500) -> pd.DataFrame:
    """Effet de chaque variable (log-cotes, variable standardisée) et intervalle par tirage d'AO entiers."""
    c = modele["modele"].C
    z = (x - modele["echelle"].mean_) / modele["echelle"].scale_
    b = np.array([LogisticRegression(C=c, max_iter=1000).fit(z, y, sample_weight=w).coef_[0]
                  for w in tirages_par_ao(groupes, tirages) if 0 < w @ y < w.sum()])
    bas, haut = np.percentile(b, [2.5, 97.5], axis=0)
    return pd.DataFrame({"variable": [v.LIBELLES[n] for n in x], "effet": modele["modele"].coef_[0],
                         "bas": bas, "haut": haut, "offres_concernees": [int((x[n] != x[n].mode()[0]).sum()) for n in x]})


# ---------- évaluation complète ----------
def evaluer_etape(jeu, x, masque, cible, variables, reperes):
    d = jeu[masque]
    y, g = d[cible].astype(int).to_numpy(), d.id_ao.to_numpy()
    sorties = valider(x.loc[masque, variables], y, g, d.categorie, {n: c[masque] for n, c in reperes.items()})
    modele = logistique(x.loc[masque, variables], y, g)
    return {"d": d, "y": y, "g": g, "sorties": sorties, "mesures": mesurer(y, sorties, g), "modele": modele,
            "coefs": coefficients(modele, x.loc[masque, variables], y, g)}


def offres_prix(jeu: pd.DataFrame, masque) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Offres de l'étape 2 dont l'estimation est connue, et courbe de la règle pour chacun de leurs lots.
    ecart : prix proposé par l'offre évaluée. ecart_final : prix des concurrents après vérification, lots passés seulement."""
    d = jeu[masque & jeu.estimation_comparable.notna()].copy()
    d["ecart"] = d.montant_avant / d.estimation_comparable - 1
    d["ecart_final"] = d.montant_final / d.estimation_comparable - 1
    d["n"] = d.groupby("id_lot").id_lot.transform("size")
    return d, regle.courbes(d)


PRIX_GAGNANT = ["Estimation (écart 0)", "Médiane de tous les lots", "Médiane, même catégorie", "Médiane, même nombre d'offres"]


def predire_prix_gagnant(m: dict, cat, n) -> dict[str, np.ndarray]:
    """Écart gagnant prévu pour chaque lot selon chaque méthode ; quartiles pour les deux méthodes livrées."""
    tous = float(np.median(m["gagnants"]["ecart"]))
    pc = [regle.prix_gagnant(m, c) for c in cat]
    pn = [regle.prix_gagnant(m, c, k) for c, k in zip(cat, n)]
    r = {"Estimation (écart 0)": np.zeros(len(cat)), "Médiane de tous les lots": np.full(len(cat), tous),
         "Médiane, même catégorie": np.array([q["mediane"] for q in pc]),
         "Médiane, même nombre d'offres": np.array([q["mediane"] for q in pn])}
    r["quartiles_categorie"] = np.array([[q["q25"], q["q75"]] for q in pc])
    r["quartiles_n"] = np.array([[q["q25"], q["q75"]] for q in pn])
    return r


def mesurer_prix_gagnant(vrai, prevu: dict, groupes, couvert: dict) -> pd.DataFrame:
    """Erreur absolue moyenne, en points d'écart à l'estimation ; gain par rapport à l'estimation seule,
    intervalle par tirage d'AO entiers ; part des vrais prix gagnants dans la fourchette annoncée."""
    poids = np.array(list(tirages_par_ao(groupes)))
    erreurs = {k: np.abs(p - vrai).mean(0) for k, p in prevu.items()}  # moyenne des découpages, par lot
    base = erreurs[PRIX_GAGNANT[0]]
    lignes = []
    for k, e in erreurs.items():
        gains = poids @ (base - e) / poids.sum(1)
        lignes.append({"methode": k, "erreur_moyenne": e.mean(), "erreur_mediane": np.median(e),
                       "gain": (base - e).mean(), "gain_bas": np.percentile(gains, 2.5), "gain_haut": np.percentile(gains, 97.5),
                       "dans_fourchette": couvert.get(k, np.nan)})
    return pd.DataFrame(lignes)


def evaluer_prix(d: pd.DataFrame, c: pd.DataFrame, x: pd.DataFrame) -> dict:
    """Deux questions : sans rien savoir de la concurrence, puis avec un nombre d'offres supposé (juste ou faux)."""
    y, g, n, cat = d.cible_gagne.astype(int).to_numpy(), d.id_ao.to_numpy(), d.n.to_numpy(), d.categorie.to_numpy()
    e, ao = d.ecart.to_numpy(), c.index.get_level_values("id_ao")
    bas = (d.montant_final == d.groupby("id_lot").montant_final.transform("min")).to_numpy()
    x = x.loc[d.index, v.VARIABLES_GAGNE]
    sans = {k: np.zeros((REPETITIONS, len(y))) for k in
            ["Taux global", "Taux par catégorie", "Logistique sans estimation", "Règle et prix", "Gradient boosting"]}
    avec = {k: np.zeros((REPETITIONS, len(y))) for k in
            ["1 chance sur n", "Règle et prix, n juste", "Règle et prix, n deux fois trop grand",
             "Règle et prix, n deux fois trop petit", "Gradient boosting, n juste", "Le moins-disant gagne *"]}
    # Prix gagnant estimé : une ligne par lot (son gagnant).
    gagne = y == 1
    lots_g, vrai = d[gagne], d.ecart_final.to_numpy()[gagne]
    rang = np.full(len(y), -1)
    rang[gagne] = np.arange(gagne.sum())
    pg = {k: np.zeros((REPETITIONS, gagne.sum())) for k in PRIX_GAGNANT}
    dedans = {k: np.zeros((REPETITIONS, gagne.sum())) for k in ("Médiane, même catégorie", "Médiane, même nombre d'offres")}
    xs, xn = x_boosting(x, d), x_boosting(x, d, n)
    for r, a, b in decoupages(len(y), g):
        m = regle.entrainer(d.iloc[a], c[ao.isin(set(g[a]))])
        sans["Taux global"][r, b] = y[a].mean()
        sans["Taux par catégorie"][r, b] = taux_par_groupe(cat, y, a, b)
        sans["Logistique sans estimation"][r, b] = proba(logistique(x.iloc[a], y[a], g[a]), x.iloc[b])
        sans["Règle et prix"][r, b] = regle.predire_sans_n(m, e[b], cat[b])
        avec["1 chance sur n"][r, b] = 1 / n[b]
        for nom, faux in (("n juste", n), ("n deux fois trop grand", 2 * n), ("n deux fois trop petit", np.maximum(2, n // 2))):
            avec[f"Règle et prix, {nom}"][r, b] = regle.predire(m, e[b], faux[b], cat[b])
        sans["Gradient boosting"][r, b] = proba(boosting(xs.iloc[a], y[a]), xs.iloc[b])
        avec["Gradient boosting, n juste"][r, b] = proba(boosting(xn.iloc[a], y[a]), xn.iloc[b])
        bg = b[gagne[b]]
        j = rang[bg]
        prevu = predire_prix_gagnant(m, cat[bg], n[bg])
        for k in PRIX_GAGNANT:
            pg[k][r, j] = prevu[k]
        for k, q in (("Médiane, même catégorie", "quartiles_categorie"), ("Médiane, même nombre d'offres", "quartiles_n")):
            dedans[k][r, j] = (prevu[q][:, 0] <= vrai[j]) & (vrai[j] <= prevu[q][:, 1])
        avec["Le moins-disant gagne *"][r, b] = taux_par_groupe(
            np.char.add(bas.astype(str), regle.classe_n(n).astype(str)), y, a, b)
    return {"d": d, "y": y, "g": g, "n": n, "sans": sans, "avec": avec, "mesures_sans": mesurer(y, sans, g),
            "mesures_avec": mesurer(y, avec, g, reference="1 chance sur n"), "modele": regle.entrainer(d, c),
            "prix_gagnant": mesurer_prix_gagnant(vrai, pg, lots_g.id_ao.to_numpy(),
                                                 {k: t.mean() for k, t in dedans.items()}),
            "lots_prix_gagnant": int(gagne.sum())}


def moyennes_acheteur(jeu_a: pd.DataFrame) -> dict:
    admis = jeu_a.groupby("id_lot").cible_admis.apply(lambda s: (s == 1).sum())
    return {"offres_par_lot": float(admis.mean()), "taux_ecartes": float((jeu_a.cible_admis == 0).mean())}


def n_habituel(h: pd.DataFrame) -> np.ndarray:
    """Offres admises par lot chez l'acheteur, dans ses AO passés ; 0 si l'acheteur n'a pas d'AO passé."""
    return np.where(h.lots > 0, np.maximum(2, np.round(h.admises / h.lots.where(h.lots > 0, 1))), 0).astype(int)


def evaluer_acheteur(jeu, x, m1, d, c, coupure=COUPURE) -> dict:
    """Variables de l'acheteur proposées par la fiche technique : type d'acheteur, et son historique (AO passés, offres
    admises par lot, offres écartées), calculé seulement sur ses AO déjà jugés. Validation croisée, puis temporelle."""
    h = v.historique_acheteur(jeu, jeu)
    r = {"connus": (float((h.acheteur_ao[m1] > 0).mean()), float((h.acheteur_ao.loc[d.index] > 0).mean())),
         "types": jeu[m1].drop_duplicates("id_ao").acheteur_unifie.map(v.type_acheteur).value_counts().to_dict()}
    type_a = jeu.acheteur_unifie.map(v.type_acheteur).to_numpy()

    def xa(index, apprentissage):
        return pd.concat([x.loc[index], v.variables_acheteur(jeu.loc[index], h.loc[index],
                                                             moyennes_acheteur(jeu.loc[apprentissage]))], axis=1)

    # Étape 1
    d1 = jeu[m1]
    y1, g1 = d1.cible_admis.astype(int).to_numpy(), d1.id_ao.to_numpy()
    noms1 = ["Taux global", "Régression logistique", "Taux par type d'acheteur", "Logistique + acheteur"]
    s1 = {k: np.zeros((REPETITIONS, len(y1))) for k in noms1}
    va = v.VARIABLES_ADMIS + v.VARIABLES_ACHETEUR
    for rep, a, b in decoupages(len(y1), g1):
        ia, ib = d1.index[a], d1.index[b]
        s1["Taux global"][rep, b] = y1[a].mean()
        s1["Régression logistique"][rep, b] = proba(logistique(x.loc[ia, v.VARIABLES_ADMIS], y1[a], g1[a]), x.loc[ib, v.VARIABLES_ADMIS])
        s1["Taux par type d'acheteur"][rep, b] = taux_par_groupe(type_a[m1.to_numpy()], y1, a, b)
        s1["Logistique + acheteur"][rep, b] = proba(logistique(xa(ia, ia)[va], y1[a], g1[a]), xa(ib, ia)[va])
    r["etape1"] = mesurer(y1, s1, g1)

    # Étape 2, nombre d'offres inconnu
    y, g, cat, e = d.cible_gagne.astype(int).to_numpy(), d.id_ao.to_numpy(), d.categorie.to_numpy(), d.ecart.to_numpy()
    nh = n_habituel(h.loc[d.index])
    ao = c.index.get_level_values("id_ao")
    vg = v.VARIABLES_GAGNE + v.VARIABLES_ACHETEUR + ["ecart_estimation"]
    noms2 = ["Taux global", "Règle et prix", "Règle et prix, n habituel de l'acheteur", "Logistique + acheteur"]
    s2 = {k: np.zeros((REPETITIONS, len(y))) for k in noms2}
    for rep, a, b in decoupages(len(y), g):
        m = regle.entrainer(d.iloc[a], c[ao.isin(set(g[a]))])
        ia, ib = d.index[a], d.index[b]
        sans = regle.predire_sans_n(m, e[b], cat[b])
        s2["Taux global"][rep, b] = y[a].mean()
        s2["Règle et prix"][rep, b] = sans
        connu = nh[b] > 0
        s2["Règle et prix, n habituel de l'acheteur"][rep, b] = np.where(
            connu, regle.predire(m, e[b], np.where(connu, nh[b], 2), cat[b]), sans)
        s2["Logistique + acheteur"][rep, b] = proba(logistique(xa(ia, ia)[vg], y[a], g[a]), xa(ib, ia)[vg])
    r["etape2"] = mesurer(y, s2, g)

    # Validation temporelle des mêmes méthodes
    date_ao = jeu.groupby("id_ao").date_reference.min()
    t1 = (d1.id_ao.map(date_ao) < coupure).to_numpy()
    ia, ib = d1.index[t1], d1.index[~t1]
    st1 = {"Taux global": np.full((1, (~t1).sum()), y1[t1].mean()),
           "Taux par type d'acheteur": taux_par_groupe(type_a[m1.to_numpy()], y1, np.flatnonzero(t1), np.flatnonzero(~t1))[None],
           "Logistique + acheteur": proba(logistique(xa(ia, ia)[va], y1[t1], g1[t1]), xa(ib, ia)[va])[None]}
    t2 = (d.id_ao.map(date_ao) < coupure).to_numpy()
    m = regle.entrainer(d[t2], c[ao.isin(set(g[t2]))])
    ia, ib = d.index[t2], d.index[~t2]
    sans = regle.predire_sans_n(m, e[~t2], cat[~t2])
    connu = nh[~t2] > 0
    st2 = {"Taux global": np.full((1, (~t2).sum()), y[t2].mean()), "Règle et prix": sans[None],
           "Règle et prix, n habituel de l'acheteur": np.where(connu, regle.predire(m, e[~t2], np.where(connu, nh[~t2], 2), cat[~t2]), sans)[None],
           "Logistique + acheteur": proba(logistique(xa(ia, ia)[vg], y[t2], g[t2]), xa(ib, ia)[vg])[None]}
    r["temporel"] = {"etape1": mesurer(y1[~t1], st1, g1[~t1]), "etape2": mesurer(y[~t2], st2, g[~t2]),
                     "n_connu_test": float(connu.mean())}
    return r


def evaluer_temporel(jeu, x, m1, d, c, coupure=COUPURE) -> dict:
    """Validation temporelle (section 10 de la fiche technique) : apprentissage sur les AO ouverts avant la coupure,
    test sur ceux d'après. Un seul découpage : les intervalles viennent du tirage des AO de test."""
    date_ao = jeu.groupby("id_ao").date_reference.min()
    avant = jeu.id_ao.map(date_ao) < coupure
    r = {"coupure": coupure}
    a1, b1 = m1 & avant, m1 & ~avant
    y1a, y1b = jeu.cible_admis[a1].astype(int).to_numpy(), jeu.cible_admis[b1].astype(int).to_numpy()
    xa, xb = x.loc[a1, v.VARIABLES_ADMIS], x.loc[b1, v.VARIABLES_ADMIS]
    s1 = {"Taux global": np.full((1, len(y1b)), y1a.mean()),
          "Régression logistique": proba(logistique(xa, y1a, jeu.id_ao[a1].to_numpy()), xb)[None],
          "Gradient boosting": proba(boosting(xa, y1a), xb)[None]}
    g1 = jeu.id_ao[b1].to_numpy()
    r["etape1"] = {"mesures": mesurer(y1b, s1, g1), "ao": (jeu.id_ao[a1].nunique(), len(set(g1))), "offres": (len(y1a), len(y1b)),
                   "taux": (y1a.mean(), y1b.mean())}
    ta = d.id_ao.map(date_ao).to_numpy() < coupure
    da, db = d[ta], d[~ta]
    ao_c = c.index.get_level_values("id_ao")
    m = regle.entrainer(da, c[ao_c.isin(set(da.id_ao))])
    y, ya, n, cat, e = db.cible_gagne.astype(int).to_numpy(), da.cible_gagne.astype(int).to_numpy(), db.n.to_numpy(), \
        db.categorie.to_numpy(), db.ecart.to_numpy()
    xs, xn = x_boosting(x, da), x_boosting(x, da, da.n)
    sans = {"Taux global": np.full((1, len(y)), ya.mean()), "Règle et prix": regle.predire_sans_n(m, e, cat)[None],
            "Gradient boosting": proba(boosting(xs, ya), x_boosting(x, db))[None]}
    avec = {"1 chance sur n": (1 / n)[None], "Règle et prix, n juste": regle.predire(m, e, n, cat)[None],
            "Gradient boosting, n juste": proba(boosting(xn, ya), x_boosting(x, db, n))[None]}
    g = db.id_ao.to_numpy()
    gagne = y == 1
    vrai = db.ecart_final.to_numpy()[gagne]
    prevu = predire_prix_gagnant(m, cat[gagne], n[gagne])
    couvert = {"Médiane, même catégorie": np.mean((prevu["quartiles_categorie"][:, 0] <= vrai) & (vrai <= prevu["quartiles_categorie"][:, 1])),
               "Médiane, même nombre d'offres": np.mean((prevu["quartiles_n"][:, 0] <= vrai) & (vrai <= prevu["quartiles_n"][:, 1]))}
    r["etape2"] = {"sans": mesurer(y, sans, g), "avec": mesurer(y, avec, g, reference="1 chance sur n"),
                   "prix_gagnant": mesurer_prix_gagnant(vrai, {k: prevu[k][None] for k in PRIX_GAGNANT}, g[gagne], couvert),
                   "ao": (da.id_ao.nunique(), db.id_ao.nunique()), "offres": (len(da), len(db)), "lots": (da.id_lot.nunique(), db.id_lot.nunique()),
                   "taux": (ya.mean(), y.mean()), "annonce": (sans["Règle et prix"].mean(), avec["Règle et prix, n juste"].mean()),
                   "periode_test": (jeu.date_reference[~avant].min(), jeu.date_reference[~avant].max())}
    return r


def evaluer_combine(jeu, x, m1, m2) -> dict:
    """P(admis) x P(gagne | admis) contre un modèle direct, sur toutes les offres des lots avec concurrence.
    Le montant des dossiers écartés est inconnu : il est remplacé par la médiane d'apprentissage."""
    lots = jeu.id_lot[m2].unique()
    masque = jeu.id_lot.isin(lots) & jeu.cible_admis.notna() & (jeu.elimine_par_plafond == 0)
    d = jeu[masque]
    y, g = d.gagnant.to_numpy(), d.id_ao.to_numpy()
    noms = ["Taux global", "Deux étapes", "Taux d'admission x étape 2", "Modèle direct"]
    sorties = {n: np.zeros((REPETITIONS, len(y))) for n in noms}
    for r, a, b in decoupages(len(y), g):
        ao_test = set(g[b])
        dehors = ~jeu.id_ao.isin(ao_test)
        a1, a2 = m1 & dehors, m2 & dehors
        e1 = logistique(x.loc[a1, v.VARIABLES_ADMIS], jeu.cible_admis[a1].astype(int).to_numpy(), jeu.id_ao[a1].to_numpy())
        e2 = logistique(x.loc[a2, v.VARIABLES_GAGNE], jeu.cible_gagne[a2].astype(int).to_numpy(), jeu.id_ao[a2].to_numpy())
        xb = x.loc[d.index[b]]
        sans_prix = xb.assign(montant_log10=xb.montant_log10.fillna(x.montant_log10[a2].median()))
        sorties["Taux global"][r, b] = y[a].mean()
        gagne = proba(e2, sans_prix[v.VARIABLES_GAGNE])
        sorties["Deux étapes"][r, b] = proba(e1, xb[v.VARIABLES_ADMIS]) * gagne
        sorties["Taux d'admission x étape 2"][r, b] = jeu.cible_admis[a1].astype(float).mean() * gagne
        direct = logistique(x.loc[d.index[a], v.VARIABLES_ADMIS], y[a], g[a])
        sorties["Modèle direct"][r, b] = proba(direct, xb[v.VARIABLES_ADMIS])
    return {"d": d, "y": y, "g": g, "sorties": sorties, "mesures": mesurer(y, sorties, g)}


# ---------- figures ----------
def fig_calibration(prix):
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 4.5), gridspec_kw={"wspace": 0.28})
    for ax, p, nom, lim in ((axes[0], prix["sans"]["Règle et prix"], "Nombre d'offres inconnu", (0, 45)),
                            (axes[1], prix["avec"]["Règle et prix, n juste"], "Nombre d'offres bien supposé", (0, 100))):
        t, (bas, haut) = calibration(prix["y"], p), ic_classes(prix["y"], p, prix["g"])
        ax.plot(lim, lim, color=GRIS, lw=1.2, zorder=1)
        ax.vlines(t.annonce * 100, bas * 100, haut * 100, color="#9dc8f7", lw=2, zorder=2)
        ax.scatter(t.annonce * 100, t.observe * 100, s=60, color=BLEU, edgecolor="white", lw=1.2, zorder=3)
        ax.set(xlim=lim, ylim=lim, xlabel="Probabilité annoncée (%)", ylabel="Fréquence observée (%)")
        ax.set_title(nom, loc="left", fontsize=10, color=ENCRE2)
    axes[0].annotate("Les probabilités de gagner sont-elles justes ?", (0, 1), xycoords="axes fraction",
                     xytext=(0, 46), textcoords="offset points", fontsize=12.5, fontweight="semibold")
    axes[0].annotate(f"Étape 2, {len(prix['y'])} offres en cinq classes. Ligne grise : calibration parfaite. "
                     "Traits : intervalle à 95 % par appel d'offres.",
                     (0, 1), xycoords="axes fraction", xytext=(0, 28), textcoords="offset points", fontsize=9.5, color=ENCRE2)
    return fig


def fig_courbes(prix):
    """Probabilité annoncée selon l'écart à l'estimation, pour quatre niveaux de concurrence."""
    e = np.arange(-0.15, 0.2001, 0.0025)
    fig, axes = plt.subplots(1, 4, figsize=(11, 3.5), sharex=True, gridspec_kw={"wspace": 0.3})
    lots = prix["d"].drop_duplicates("id_lot")
    for k, (ax, n) in enumerate(zip(axes, (2, 4, 7, 15))):
        p = regle.predire(prix["modele"], e, np.full(len(e), n), np.full(len(e), "travaux")) * 100
        ax.axhline(100 / n, color=GRIS, lw=1.2)
        ax.axvline(0, color=GRIS, lw=0.8)
        ax.plot(e * 100, p, color=BLEU, lw=2)
        ax.set_ylim(0, max(p.max(), 100 / n) * 1.15)
        ax.set_title(f"{n} offres ({int((regle.classe_n(lots.n) == k).sum())} lots vus)", loc="left", fontsize=10, color=ENCRE2)
        ax.set_xlabel("Écart à l'estimation (%)")
    axes[0].set_ylabel("P(gagne si admis) (%)")
    axes[0].annotate("Plus il y a d'offres, plus il faut être près de l'estimation", (0, 1), xycoords="axes fraction",
                     xytext=(0, 46), textcoords="offset points", fontsize=12.5, fontweight="semibold")
    axes[0].annotate("Modèle livré. Ligne grise horizontale : 1 chance sur n. L'échelle verticale change d'un graphique à l'autre.",
                     (0, 1), xycoords="axes fraction", xytext=(0, 28), textcoords="offset points", fontsize=9.5, color=ENCRE2)
    return fig


def preparer(jeu: pd.DataFrame):
    x = v.construire(jeu, v.historique(jeu, jeu))
    m1 = jeu.cible_admis.notna()
    m2 = (jeu.utilisable_etape2 == 1) & jeu.montant_avant.notna()
    return x, m1, m2


def main() -> None:
    from rapport_modele import rediger
    jeu = pd.read_csv(TRAITES / "jeu_propre.csv", sep=";", encoding="utf-8-sig", low_memory=False, dtype={"lot": str})
    x, m1, m2 = preparer(jeu)

    e1 = evaluer_etape(jeu, x, m1, "cible_admis", v.VARIABLES_ADMIS, {})
    print("étape 1 évaluée")
    d, c = offres_prix(jeu, m2)
    prix = evaluer_prix(d, c, x)
    print("étape 2 évaluée")
    combine = evaluer_combine(jeu, x, m1, m2)
    temporel = evaluer_temporel(jeu, x, m1, d, c)
    print("validation temporelle faite")
    acheteur = evaluer_acheteur(jeu, x, m1, d, c)
    print("variables de l'acheteur évaluées")

    gains = {"admis": e1["mesures"].set_index("methode").gain_log_loss["Régression logistique"],
             "sans_n": prix["mesures_sans"].set_index("methode").gain_bas["Règle et prix"],
             "avec_n": prix["mesures_avec"].set_index("methode").gain_bas["Règle et prix, n juste"]}
    y2 = jeu.cible_gagne[m2].astype(int).to_numpy()
    fiche = {"version": "F5-4", "periode": [jeu.date_reference.min(), jeu.date_reference.max()],
             "montant_min_max": [float(jeu.montant_avant[m2].min()), float(jeu.montant_avant[m2].max())],
             "gain_prouve": {"sans_n": bool(gains["sans_n"] > 0), "avec_n": bool(gains["avec_n"] > 0)},
             "etapes": {"admis": {"modele": e1["modele"], "variables": v.VARIABLES_ADMIS, "taux": float(e1["y"].mean()),
                                  # Un modèle qui fait moins bien que le taux moyen n'est pas utilisé.
                                  "utiliser_modele": bool(gains["admis"] > 0), "ao": int(e1["d"].id_ao.nunique())},
                        "sans_estimation": {"modele": logistique(x.loc[m2, v.VARIABLES_GAGNE], y2, jeu.id_ao[m2].to_numpy()),
                                            "variables": v.VARIABLES_GAGNE, "taux": float(y2.mean()),
                                            "utiliser_modele": True, "ao": int(jeu.id_ao[m2].nunique())}},
             "prix": prix["modele"] | {"ao": int(d.id_ao.nunique()), "lots": int(d.id_lot.nunique()), "taux": float(prix["y"].mean())}}
    (RACINE / "models").mkdir(exist_ok=True)
    joblib.dump(fiche, RACINE / "models" / "modele_F.joblib")

    for nom, t in (("etape1", e1["mesures"]), ("etape2_sans_n", prix["mesures_sans"]), ("etape2_avec_n", prix["mesures_avec"]),
                   ("combine", combine["mesures"]), ("coefficients_etape1", e1["coefs"]), ("prix_gagnant", prix["prix_gagnant"]),
                   ("temporel_etape1", temporel["etape1"]["mesures"]), ("temporel_sans_n", temporel["etape2"]["sans"]),
                   ("temporel_avec_n", temporel["etape2"]["avec"]), ("temporel_prix_gagnant", temporel["etape2"]["prix_gagnant"]),
                   ("acheteur_etape1", acheteur["etape1"]), ("acheteur_etape2", acheteur["etape2"]),
                   ("acheteur_temporel_etape1", acheteur["temporel"]["etape1"]),
                   ("acheteur_temporel_etape2", acheteur["temporel"]["etape2"])):
        t.round(4).to_csv(RAPPORTS / "tables" / f"modele_{nom}.csv", sep=";", index=False, encoding="utf-8-sig")
    for nom, fig in (("6_calibration", fig_calibration(prix)), ("7_courbes_prix", fig_courbes(prix))):
        fig.savefig(RAPPORTS / "figures" / f"{nom}.png")
        plt.close(fig)
    (RAPPORTS / "rapport_F.md").write_text(rediger(jeu, e1, prix, combine, fiche, temporel, acheteur), encoding="utf-8")
    print("modèle et rapport écrits")


if __name__ == "__main__":
    main()
