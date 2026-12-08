"""F.5 - La règle du prix de référence (décret n° 2-22-431, articles 43 et 44) rejouée sur des lots passés.

Tout est exprimé en écart à l'estimation E du maître d'ouvrage : e = prix / E - 1.
- Offre excessive : e > 20 %. Offre anormalement basse : e < -20 % (travaux) ou -25 % (fournitures, services).
- Prix de référence P = (E + moyenne des offres retenues) / 2.
- Gagne l'offre la plus proche de P par en dessous ; sinon la plus proche au-dessus.

Pour une offre à évaluer, on prend la place de chaque concurrent de lots PASSÉS et on regarde si on aurait gagné.
Les concurrents de l'appel d'offres à prédire ne sont jamais utilisés.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

# Seuils de l'article 44, versionnés hors du code (data/referentiels/decret_2_22_431.json).
DECRET = json.loads((Path(__file__).resolve().parent.parent / "data" / "referentiels" / "decret_2_22_431.json")
                    .read_text(encoding="utf-8"))
PLAFOND = DECRET["article_44"]["offre_excessive_au_dessus_de_l_estimation"]
PLANCHERS = {k: -v for k, v in DECRET["article_44"]["offre_anormalement_basse_sous_l_estimation"].items()}
PAS = 0.0005
GRILLE = np.round(np.arange(-0.30, 0.25 + PAS / 2, PAS), 4)
TOL = 1e-9


def courbe_lot(ecarts: np.ndarray, categorie: str) -> np.ndarray:
    """Pour chaque écart de GRILLE : probabilité de gagner ce lot en remplaçant un concurrent au hasard."""
    ecarts = np.asarray(ecarts, float)
    bas = PLANCHERS[categorie]
    valable = (GRILLE >= bas - TOL) & (GRILLE <= PLAFOND + TOL)
    total = np.zeros(len(GRILLE))
    for j in range(len(ecarts)):
        autres = np.delete(ecarts, j)
        autres = autres[(autres >= bas - TOL) & (autres <= PLAFOND + TOL)]
        p = (autres.sum() + GRILLE) / (len(autres) + 1) / 2  # écart du prix de référence à E
        dessous = GRILLE <= p + TOL
        if not len(autres):
            total += valable
            continue
        a = np.sort(autres)
        # Offre évaluée sous P : elle gagne si aucun concurrent n'est entre elle et P.
        entre = np.searchsorted(a, p + TOL, "right") - np.searchsorted(a, GRILLE + TOL, "right")
        # Offre évaluée au-dessus de P : elle gagne si personne n'est sous P et si elle est la moins chère.
        seule = (a[0] > p + TOL) & (GRILLE < a[0] - TOL)
        egales = np.searchsorted(a, GRILLE + TOL, "right") - np.searchsorted(a, GRILLE - TOL, "left")
        total += np.where(dessous, entre == 0, seule | ((a[0] > p + TOL) & (np.abs(GRILLE - a[0]) <= TOL))) / (1 + egales)
    return total * valable / len(ecarts)


def courbes(lots: pd.DataFrame) -> pd.DataFrame:
    """Une courbe par lot. lots : offres candidates de lots jugés (id_lot, id_ao, categorie, ecart_final)."""
    lignes, infos = [], []
    for id_lot, g in lots.groupby("id_lot", sort=False):
        lignes.append(courbe_lot(g.ecart_final, g.categorie.iloc[0]))
        infos.append((id_lot, g.id_ao.iloc[0], g.categorie.iloc[0], len(g)))
    index = pd.MultiIndex.from_tuples(infos, names=["id_lot", "id_ao", "categorie", "n"])
    return pd.DataFrame(np.array(lignes), index=index, columns=GRILLE)


def courbe_moyenne(c: pd.DataFrame) -> np.ndarray:
    """Moyenne des lots, pondérée par leur nombre d'offres : le point de vue d'une offre prise au hasard."""
    n = c.index.get_level_values("n").to_numpy(float)
    return n @ c.to_numpy() / n.sum()


def lire_courbe(courbe: np.ndarray, ecart) -> np.ndarray:
    """Chances lues sur la courbe ; 0 hors des limites du décret."""
    ecart = np.asarray(ecart, float)
    return np.where((ecart < GRILLE[0]) | (ecart > GRILLE[-1]), 0.0, np.interp(ecart, GRILLE, courbe))


# ---------- modèle de prix : P(gagne | admis, écart à l'estimation, nombre d'offres supposé) ----------
BORNES_N = [3, 5, 10]  # classes : 2 offres, 3 ou 4, 5 à 9, 10 et plus
NOMS_N = ["2 offres", "3 ou 4 offres", "5 à 9 offres", "10 offres et plus"]


def classe_n(n) -> np.ndarray:
    return np.digitize(n, BORNES_N)


def logit(p, borne=0.01):
    p = np.clip(p, borne, 1 - borne)
    return np.log(p / (1 - p))


def chances(courbes_n: dict, ecart, n, categorie) -> np.ndarray:
    """Chances lues sur la courbe de la classe de n ; 0 sous le plancher légal de la catégorie de l'offre."""
    ecart, n = np.asarray(ecart, float), np.asarray(n)
    k = classe_n(n)
    r = np.zeros(len(ecart))
    for c in np.unique(k):
        r[k == c] = lire_courbe(courbes_n[int(c)], ecart[k == c])
    return np.where(ecart < pd.Series(categorie).map(PLANCHERS).to_numpy() - TOL, 0.0, r)


LISSAGE = 0.01  # écart-type d'un point : avec 15 à 30 lots par classe, les pics plus fins sont du bruit


def lisser(courbe: np.ndarray) -> np.ndarray:
    d = np.arange(-60, 61) * PAS
    noyau = np.exp(-0.5 * (d / LISSAGE) ** 2)
    dedans = ((GRILLE >= PLANCHERS["travaux"] - TOL) & (GRILLE <= PLAFOND + TOL)).astype(float)
    bas = GRILLE < PLANCHERS["travaux"] - TOL  # zone -25 à -20 % : courbe laissée telle quelle
    return np.where(bas, courbe, dedans * np.convolve(courbe * dedans, noyau, "same")
                    / np.maximum(np.convolve(dedans, noyau, "same"), 1e-12))


def courbes_par_classe(c: pd.DataFrame) -> dict[int, np.ndarray]:
    k = classe_n(c.index.get_level_values("n").to_numpy())
    return {i: lisser(courbe_moyenne(c[k == i])) for i in range(len(NOMS_N))}


def entrainer(offres: pd.DataFrame, c: pd.DataFrame) -> dict:
    """offres : id_ao, categorie, ecart, n, cible_gagne. c : courbes des mêmes lots.
    Les chances d'une offre d'apprentissage sont lues sur les lots des AUTRES appels d'offres."""
    ao = c.index.get_level_values("id_ao")
    s = pd.Series(0.0, index=offres.index)
    for a, g in offres.groupby("id_ao"):
        s[g.index] = chances(courbes_par_classe(c[ao != a]), g.ecart, g.n, g.categorie)
    x = np.c_[logit(s), logit(1 / offres.n)]
    lr = LogisticRegression(C=1.0).fit(x, offres.cible_gagne.astype(int))
    lots = c.index.to_frame(index=False)
    g = offres[offres.cible_gagne == 1]
    return {"courbes": courbes_par_classe(c), "coef": lr.coef_[0], "constante": float(lr.intercept_[0]),
            "tailles": {k: g.n.to_numpy() for k, g in lots.groupby("categorie")},
            "chances_moyennes": s.groupby(classe_n(offres.n)).mean().to_dict(),
            # Prix gagnants des lots passés (après vérification), pour le prix gagnant estimé.
            "gagnants": {"ecart": g.ecart_final.to_numpy(float), "classe": classe_n(g.n.to_numpy()),
                         "categorie": g.categorie.to_numpy()}}


def predire(m: dict, ecart, n, categorie) -> np.ndarray:
    s = chances(m["courbes"], ecart, n, categorie)
    z = m["constante"] + np.c_[logit(s), logit(1 / np.asarray(n, float))] @ m["coef"]
    return 1 / (1 + np.exp(-z))


MIN_LOTS_PRIX = 10  # en dessous, on élargit la sélection de lots passés


def prix_gagnant(m: dict, categorie: str, n=None) -> dict:
    """Écart à l'estimation des prix gagnants de lots passés : quartiles et nombre de lots.
    Nombre d'offres donné : lots de la même classe de concurrence ; sinon : lots de la même catégorie."""
    g = m["gagnants"]
    choix = g["classe"] == classe_n(n) if n else g["categorie"] == categorie
    selection = f"lots de {NOMS_N[int(classe_n(n))]}" if n else f"lots de {categorie}"
    if choix.sum() < MIN_LOTS_PRIX:
        choix, selection = np.ones(len(g["ecart"]), bool), "tous les lots"
    q25, q50, q75 = np.percentile(g["ecart"][choix], [25, 50, 75])
    return {"q25": float(q25), "mediane": float(q50), "q75": float(q75), "lots": int(choix.sum()), "selection": selection}


def predire_sans_n(m: dict, ecart, categorie) -> np.ndarray:
    """Nombre d'offres inconnu : moyenne sur les tailles de lots déjà vues dans la catégorie (point de vue d'une offre)."""
    ecart, categorie = np.asarray(ecart, float), np.asarray(categorie)
    r = np.zeros(len(ecart))
    for c in np.unique(categorie):
        ici = categorie == c
        tailles = m["tailles"].get(c, np.concatenate(list(m["tailles"].values())))
        valeurs, effectifs = np.unique(tailles, return_counts=True)
        poids = valeurs * effectifs / (valeurs * effectifs).sum()
        r[ici] = sum(w * predire(m, ecart[ici], np.full(ici.sum(), v), categorie[ici]) for v, w in zip(valeurs, poids))
    return r
