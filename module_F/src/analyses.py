"""F.3 et F.4 - Analyses des acheteurs, des concurrents et des prix : python src/analyses.py

Entrées : data/processed/jeu_propre.csv, appels_offres_lots.csv, bons_commande_propres.csv, agrégats Tenderly.
Sorties : reports/analyses_F3_F4.md, reports/figures/*.png, reports/tables/*.csv

Ces analyses utilisent les prix des concurrents. Elles décrivent le passé et n'entrent jamais dans le modèle.
"""
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

from nettoyage import normaliser_acheteur

if __name__ == "__main__":
    matplotlib.use("Agg")
import matplotlib.pyplot as plt

RACINE = Path(__file__).resolve().parent.parent
TRAITES, RAPPORTS = RACINE / "data" / "processed", RACINE / "reports"
# La version du ZIP est plus complète pour les appels d'offres ; ne pas la mélanger avec l'autre.
AGREGES = RACINE / "data" / "raw" / "agreges" / "version_zip_donnee"

BLEU, ORANGE, GRIS = "#257de0", "#f47230", "#c2c2c2"
ENCRE, ENCRE2, GRILLE = "#191919", "#666666", "#e7e7e7"
plt.rcParams.update({
    "font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 10, "text.color": ENCRE, "axes.labelcolor": ENCRE2,
    "xtick.color": ENCRE2, "ytick.color": ENCRE2, "axes.edgecolor": GRIS, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRILLE, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "xtick.major.size": 0, "ytick.major.size": 0, "savefig.dpi": 150,
    "savefig.bbox": "tight", "legend.frameon": False})


# ---------- calculs ----------
def charger() -> dict[str, pd.DataFrame]:
    def lire(chemin):
        return pd.read_csv(chemin, sep=";", encoding="utf-8-sig", dtype={"lot": str})
    lots = lire(TRAITES / "appels_offres_lots.csv")
    return {"jeu": lire(TRAITES / "jeu_propre.csv"), "lots": lots[lots.source == "pv"].copy(),
            "bons": lire(TRAITES / "bons_commande_propres.csv"),
            "ao_mois": lire(AGREGES / "ao_mensuel.csv"), "bc_mois": lire(AGREGES / "bc_mensuel.csv")}


def wilson(succes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalle de confiance à 95 % d'une proportion, correct même pour un petit n."""
    if n == 0:
        return (np.nan, np.nan)
    p, d = succes / n, 1 + z**2 / n
    centre, demi = (p + z**2 / (2 * n)) / d, z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / d
    return (max(0.0, centre - demi), min(1.0, centre + demi))


def bootstrap_par_ao(table: pd.DataFrame, colonne: str, tirages: int = 5000) -> tuple[float, float]:
    """Intervalle à 95 % en tirant des appels d'offres entiers : leurs lots ne sont pas indépendants."""
    g = table.groupby("id_ao")[colonne].agg(["sum", "size"]).to_numpy(float)
    choix = np.random.default_rng(0).integers(0, len(g), (tirages, len(g)))
    s = g[choix].sum(axis=1)
    return tuple(np.percentile(s[:, 0] / s[:, 1], [2.5, 97.5]))


def prix_par_offre(jeu: pd.DataFrame) -> pd.DataFrame:
    """Offres comparables (lot attribué, au moins 2 candidats), avec leur position dans le lot."""
    t = jeu[jeu.utilisable_etape2 == 1].copy()
    g = t.groupby("id_lot").montant_final
    t["rang"] = g.rank(method="min").astype(int)
    t["moyenne"] = g.transform("mean")
    t["ecart_min"] = t.montant_final / g.transform("min") - 1
    t["ecart_mediane"] = t.montant_final / g.transform("median") - 1
    t["ecart_moyenne"] = t.montant_final / t.moyenne - 1
    return t


def gain_selon_regle(lot: pd.DataFrame, regle: str) -> float:
    """Probabilité que la règle désigne le vrai gagnant (une égalité partage la probabilité)."""
    prix = lot.montant_final
    if regle == "moins_disant":
        choisis = prix == prix.min()
    else:  # la plus proche de la moyenne par en dessous ; il y a toujours une offre <= moyenne
        choisis = prix == prix[prix <= prix.mean() + 1e-6].max()
    return float(lot.gagnant[choisis].sum() / choisis.sum())


def comparer_regles(prix: pd.DataFrame) -> pd.DataFrame:
    lignes = []
    for id_lot, lot in prix.groupby("id_lot", sort=False):
        lignes.append({"id_lot": id_lot, "id_ao": lot.id_ao.iloc[0], "reference": lot.reference.iloc[0],
                       "n": len(lot), "moins_disant": gain_selon_regle(lot, "moins_disant"),
                       "proche_moyenne": gain_selon_regle(lot, "proche_moyenne"), "hasard": 1 / len(lot)})
    return pd.DataFrame(lignes)


def verifier_prix_reference(prix: pd.DataFrame) -> pd.DataFrame:
    """Lots où l'estimation ou le prix de référence est connu : P = (estimation + moyenne des offres admises) / 2.
    L'offre attendue est la plus proche de P par en dessous, sinon la plus proche au-dessus."""
    lignes = []
    for _, lot in prix[prix.statut_offre != "ecarte_financier"].groupby("id_lot", sort=False):
        r, montants = lot.iloc[0], lot.montant_final
        if pd.isna(r.estimation_comparable) and pd.isna(r.prix_reference):
            continue
        calcule = (r.estimation_comparable + montants.mean()) / 2
        p = r.prix_reference if pd.notna(r.prix_reference) else calcule
        sous = montants[montants <= p + 0.01]
        attendu = sous.max() if len(sous) else montants.min()
        gagnant = lot.loc[lot.gagnant == 1, "montant_final"].iloc[0]
        lignes.append({"id_ao": r.id_ao, "reference": r.reference, "lot": r.lot, "n": len(lot),
                       "critere": r.critere_attribution, "estimation": r.estimation_comparable,
                       "prix_reference_publie": r.prix_reference, "prix_reference_calcule": calcule,
                       "offre_attendue": attendu, "offre_gagnante": gagnant,
                       "regle_respectee": int(abs(attendu - gagnant) < 0.01)})
    return pd.DataFrame(lignes)


def regles_par_groupe(prix: pd.DataFrame, regles: pd.DataFrame) -> pd.DataFrame:
    """Réussite des règles par catégorie et selon le critère écrit dans le PV."""
    infos = prix.drop_duplicates("id_lot").set_index("id_lot")
    critere = regles.id_lot.map(infos.moins_disant_annonce).map({1: "critère écrit : moins-disant", 0: "autre critère"})
    lignes = []
    for cle in (regles.id_lot.map(infos.categorie), critere):
        for nom, t in regles.groupby(cle):
            lignes.append([nom, t.id_ao.nunique(), len(t), t.n.median(), t.moins_disant.mean(),
                           t.proche_moyenne.mean(), t.hasard.mean()])
    return pd.DataFrame(lignes, columns=["groupe", "nb_ao", "nb_lots", "offres_mediane", "moins_disant",
                                         "proche_moyenne", "hasard"])


def stats_acheteurs(lots: pd.DataFrame, regles: pd.DataFrame) -> pd.DataFrame:
    # Noms pris dans les lots : un appel d'offres infructueux sans aucune offre n'est pas dans le jeu.
    t = lots.assign(acheteur_unifie=lots.acheteur.map(normaliser_acheteur), infructueux=(lots.statut == "infructueux").astype(int))
    noms = t.drop_duplicates("id_ao").set_index("id_ao").acheteur_unifie
    r = t.groupby("acheteur_unifie").agg(
        acheteur=("acheteur", "first"), nb_ao=("id_ao", "nunique"), nb_lots=("id_lot", "size"),
        deposants_moyen=("nb_deposants", "mean"), nb_infructueux=("infructueux", "sum"),
        criteres=("critere_attribution", lambda s: " / ".join(sorted(set(s.dropna())))))
    r["taux_infructueux"] = r.nb_infructueux / r.nb_lots
    r["ic_bas"], r["ic_haut"] = zip(*[wilson(a, b) for a, b in zip(r.nb_infructueux, r.nb_lots)])
    x = regles.assign(acheteur_unifie=regles.id_ao.map(noms)).groupby("acheteur_unifie")
    r["lots_avec_concurrence"] = x.size()
    r["moins_disant_gagne"] = x.moins_disant.sum()
    r["lots_avec_concurrence"] = r.lots_avec_concurrence.fillna(0).astype(int)
    return r.round(3).sort_values(["nb_ao", "nb_lots"], ascending=False).reset_index()


def stats_concurrents(jeu: pd.DataFrame) -> pd.DataFrame:
    t = jeu[(jeu.statut_lot == "attribue") & jeu.cible_admis.notna()]
    r = t.groupby("entreprise_unifiee").agg(nb_ao=("id_ao", "nunique"), nb_lots=("id_lot", "size"),
                                            victoires=("gagnant", "sum"),
                                            lots_sans_concurrent=("deposant_unique", "sum"))
    r["taux_victoire"] = r.victoires / r.nb_lots
    r["ic_bas"], r["ic_haut"] = zip(*[wilson(a, b) for a, b in zip(r.victoires, r.nb_lots)])
    return r.round(3).sort_values(["nb_lots", "victoires"], ascending=False).reset_index()


def stats_bons(bons: pd.DataFrame) -> pd.DataFrame:
    r = bons.groupby("filtre_categorie").agg(
        nb=("attribue", "size"), taux_infructueux=("attribue", lambda s: 1 - s.mean()),
        devis_median=("nb_devis_recus", "median"), montant_median=("montant_ttc_num", "median"))
    return r.round(3).reset_index()


# ---------- figures ----------
def titre(ax, texte: str, sous: str) -> None:
    ax.set_title(sous, loc="left", fontsize=9.5, color=ENCRE2, pad=10)
    ax.annotate(texte, (0, 1), xycoords="axes fraction", xytext=(0, 28), textcoords="offset points",
                fontsize=12.5, fontweight="semibold", color=ENCRE)


def fig_concurrence(lots: pd.DataFrame, jeu: pd.DataFrame):
    medical = jeu.drop_duplicates("id_ao").set_index("id_ao").medical
    classes = pd.cut(lots.nb_deposants, [-1, 0, 1, 2, 5, 99], labels=["0", "1", "2", "3 à 5", "6 et plus"])
    t = pd.crosstab(classes, lots.id_ao.map(medical)).reindex(classes.cat.categories)
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    for i, (code, nom, couleur) in enumerate([(1, "médical", BLEU), (0, "autres", ORANGE)]):
        x = np.arange(len(t)) + (i - 0.5) * 0.36
        b = ax.bar(x, t[code], 0.33, color=couleur, label=f"{nom} ({int(t[code].sum())} lots)")
        ax.bar_label(b, padding=2, color=ENCRE, fontsize=9)
    ax.set_xticks(range(len(t)), t.index)
    ax.set(xlabel="Nombre de déposants connus du lot", ylabel="Lots")
    ax.grid(axis="x", visible=False)
    ax.legend()
    titre(ax, "Beaucoup de lots médicaux ont zéro ou un déposant",
          f"{lots.id_ao.nunique()} appels d'offres. Dans certains, des lots visés sont inconnus : le compte est un minimum.")
    return fig


def fig_position_gagnant(prix: pd.DataFrame):
    t = prix[prix.nb_candidats_lot >= 5]
    ordre = t.groupby("id_lot").size().sort_values(kind="stable").index
    fig, ax = plt.subplots(figsize=(8, 0.34 * len(ordre) + 1.2))
    for y, id_lot in enumerate(ordre):
        lot = t[t.id_lot == id_lot]
        g = lot[lot.gagnant == 1]
        ax.plot([0, lot.ecart_min.max() * 100], [y, y], color=GRILLE, lw=1.5, zorder=1)
        ax.scatter(lot.ecart_min * 100, [y] * len(lot), s=42, color=GRIS, edgecolor="white", lw=1, zorder=2,
                   label="autres offres" if y == 0 else None)
        ax.scatter(g.ecart_min * 100, [y], s=75, color=BLEU, edgecolor="white", lw=1.2, zorder=3,
                   label="offre gagnante" if y == 0 else None)
    noms = t.drop_duplicates("id_lot").set_index("id_lot")
    ax.set_yticks(range(len(ordre)), [f"{noms.reference[i]}" + (f" lot {noms.lot[i]}" if noms.nb_lots[i] > 1 else "")
                                      + f"  ({int(noms.nb_candidats_lot[i])} offres)" for i in ordre])
    ax.set_ylim(-0.8, len(ordre) - 0.2)
    ax.set_xlabel("Écart à l'offre la plus basse du lot (%)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    titre(ax, "Avec beaucoup d'offres, le gagnant est rarement le moins cher",
          f"Lots attribués avec au moins 5 offres comparables : {len(ordre)} lots, {t.id_ao.nunique()} appels d'offres")
    return fig


def resume_regles(regles: pd.DataFrame) -> pd.DataFrame:
    noms = {"moins_disant": "Le moins cher", "proche_moyenne": "Le plus proche sous la moyenne", "hasard": "Hasard"}
    lignes = []
    for groupe, t in [("2 offres", regles[regles.n == 2]), ("3 ou 4 offres", regles[regles.n.between(3, 4)]),
                      ("5 offres et plus", regles[regles.n >= 5]), ("Tous", regles)]:
        for cle, nom in noms.items():
            bas, haut = (np.nan, np.nan) if cle == "hasard" else bootstrap_par_ao(t, cle)
            if bas == haut:  # que des échecs ou que des réussites : le bootstrap ne mesure rien
                bas, haut = wilson(t[cle].sum(), len(t))
            lignes.append([groupe, t.id_ao.nunique(), len(t), nom, t[cle].mean(), bas, haut])
    return pd.DataFrame(lignes, columns=["groupe", "nb_ao", "nb_lots", "regle", "taux", "ic_bas", "ic_haut"])


def fig_regles(resume: pd.DataFrame):
    groupes = [g for g in resume.groupe.unique() if g != "Tous"]
    fig, ax = plt.subplots(figsize=(7.8, 3.9))
    for i, (regle, couleur) in enumerate([("Le moins cher", BLEU), ("Le plus proche sous la moyenne", ORANGE),
                                          ("Hasard", GRIS)]):
        t = resume[resume.regle == regle].set_index("groupe").loc[groupes]
        x = np.arange(len(groupes)) + (i - 1) * 0.27
        ax.bar(x, t.taux * 100, 0.24, color=couleur, label=regle)
        for xi, v in zip(x, t.taux * 100):
            ax.annotate(f"{v:.0f} %", (xi, v), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=9)
    t = resume.drop_duplicates("groupe").set_index("groupe").loc[groupes]
    ax.set_xticks(range(len(groupes)), [f"{g}\n{t.nb_lots[g]} lots, {t.nb_ao[g]} AO" for g in groupes])
    ax.set(ylabel="Gagnant bien désigné (%)", ylim=(0, 118), yticks=range(0, 101, 25))
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper center", ncols=3, bbox_to_anchor=(0.5, 1.02), fontsize=9)
    titre(ax, "Quelle règle simple retrouve le gagnant ?",
          "Avec 2 offres, les deux règles désignent toujours la même. Intervalles de confiance dans le rapport.")
    return fig


def fig_concurrents(conc: pd.DataFrame, minimum: int = 5):
    t = conc[conc.nb_lots >= minimum].sort_values(["taux_victoire", "nb_lots"])
    fig, ax = plt.subplots(figsize=(7.5, 0.34 * len(t) + 1.2))
    y = np.arange(len(t))
    ax.hlines(y, t.ic_bas * 100, t.ic_haut * 100, color="#9dc8f7", lw=2)
    ax.scatter(t.taux_victoire * 100, y, s=60, color=BLEU, edgecolor="white", lw=1.2, zorder=3)
    ax.set_yticks(y, [f"{r.entreprise_unifiee}  ({r.victoires}/{r.nb_lots} lots, {r.nb_ao} AO)" for r in t.itertuples()])
    ax.set(xlabel="Taux de victoire (%) et intervalle à 95 %", xlim=(-3, 103))
    ax.grid(axis="y", visible=False)
    titre(ax, "Les taux de victoire restent très incertains",
          f"Entreprises présentes sur au moins {minimum} lots attribués. Lots supposés indépendants : intervalle optimiste.")
    return fig


def fig_tendances(ao: pd.DataFrame, bc: pd.DataFrame):
    fig, axes = plt.subplots(3, 1, figsize=(8, 7.6), sharex=True, gridspec_kw={"hspace": 0.62})
    series = [(ao, ao.nb_ao_publies, "Avis d'appel d'offres publiés par mois", "{:.0f}"),
              (bc, bc.nb_infructueux / bc.nb_resultats * 100, "Bons de commande infructueux (%)", "{:.0f} %"),
              (bc, bc.devis_median, "Nombre médian de devis par bon de commande attribué", "{:.0f}")]
    for ax, (t, y, nom, f) in zip(axes, series):
        x = pd.to_datetime(t.mois)
        ax.plot(x, y, color=BLEU, lw=2, solid_capstyle="round")
        ax.scatter(x.iloc[-1:], y.iloc[-1:], s=45, color=BLEU, edgecolor="white", zorder=3)
        ax.annotate(f.format(y.iloc[-1]), (x.iloc[-1], y.iloc[-1]), xytext=(8, -3), textcoords="offset points")
        ax.set_title(nom, loc="left", fontsize=11, fontweight="semibold")
        ax.set_ylim(0)
        ax.grid(axis="x", visible=False)
    axes[-1].set_xlabel("Source : agrégats Tenderly (version du ZIP, date à confirmer)")
    return fig


# ---------- rapport ----------
def pc(x: float) -> str:
    return "" if pd.isna(x) else f"{x * 100:.0f} %"


def mad(x: float) -> str:
    return "" if pd.isna(x) else f"{x:,.2f}".replace(",", " ").replace(".", ",")


def tableau(colonnes: list[str], lignes) -> str:
    return "\n".join(["| " + " | ".join(colonnes) + " |", "|" + "---|" * len(colonnes)]
                     + ["| " + " | ".join(map(str, l)) + " |" for l in lignes])


def rapport(d, prix, regles, resume, ach, conc, bons, reference, groupes) -> str:
    jeu, lots = d["jeu"], d["lots"]
    medical = lots.id_ao.map(jeu.drop_duplicates("id_ao").set_index("id_ao").medical)
    inf = (lots.statut == "infructueux").groupby(medical).agg(["sum", "size"])
    gagnants = prix[prix.gagnant == 1]
    perd = gagnants[gagnants.ecart_min > 0].sort_values("ecart_min", ascending=False)
    tous = resume[resume.groupe == "Tous"].set_index("regle")
    basses = prix[(prix.ecart_mediane < -0.2) & (prix.nb_candidats_lot >= 3)]
    est = jeu[jeu.estimation_comparable.notna() & (jeu.gagnant == 1) & (jeu.utilisable_etape2 == 1)]
    est_ecart = est.montant_final / est.estimation_comparable - 1
    exceptions = reference[reference.regle_respectee == 0]
    publies = reference[reference.prix_reference_publie.notna() & reference.estimation.notna()]
    ecart_p = (publies.prix_reference_publie - publies.prix_reference_calcule).abs()
    moins_disant = int(exceptions.critere.fillna("").str.contains("moins", case=False).sum())
    par_taille = [(nom, t) for nom, t in (("2 offres", reference[reference.n == 2]), ("3 ou 4 offres", reference[reference.n.between(3, 4)]),
                                          ("5 offres et plus", reference[reference.n >= 5]), ("Tous", reference))]
    nombreux = gagnants[gagnants.nb_candidats_lot >= 5]
    categories = jeu.drop_duplicates("id_ao").categorie.value_counts()
    sans_choix = jeu[jeu.classement == "prix_identiques"]
    repetes = conc[conc.nb_ao >= 2]
    ao, bc = d["ao_mois"], d["bc_mois"]
    n_ach1 = int((ach.nb_ao == 1).sum())
    return f"""# Analyses des acheteurs, des concurrents et des prix (F.3 et F.4)

Généré par `src/analyses.py` ; ne pas modifier à la main.

**Volume : {jeu.id_ao.nunique()} appels d'offres avec au moins une offre, {len(lots)} lots, {len(jeu)} offres** (du {jeu.date_reference.min()} au {jeu.date_reference.max()}).
Les comparaisons de prix portent sur **{len(regles)} lots de {regles.id_ao.nunique()} appels d'offres**.
Valeurs encore à relire : {int(jeu.a_verifier.sum())} offres sur {len(jeu)}.

> Ces résultats décrivent cet échantillon ({", ".join(f"{v} AO de {k}" for k, v in categories.items())}). 20 PV de la première
> collecte ont été choisis parce qu'ils avaient plusieurs concurrents ; la seconde collecte prend des pages de résultats entières,
> mais sur quelques jours seulement (mars et avril 2026) ; la troisième prend les fins de mois d'avril à septembre 2026. Ils ne représentent pas tous les marchés publics marocains.

## 1. Acheteurs

{len(ach)} acheteurs, dont {n_ach1} avec un seul appel d'offres : on ne peut pas encore décrire leurs habitudes.
Voici ceux qui en ont au moins deux. La liste complète est dans `tables/acheteurs.csv`.

{tableau(["Acheteur", "AO", "Lots", "Déposants par lot", "Infructueux (IC 95 %)", "Le moins cher gagne"],
         [[r.acheteur, r.nb_ao, r.nb_lots, f"{r.deposants_moyen:.1f}".replace(".", ","),
           f"{r.nb_infructueux}/{r.nb_lots} ({pc(r.ic_bas)} à {pc(r.ic_haut)})",
           f"{r.moins_disant_gagne:g} sur {r.lots_avec_concurrence}" if r.lots_avec_concurrence else "aucun lot comparable"]
          for r in ach[ach.nb_ao >= 2].itertuples()])}

Lots infructueux : {inf.loc[1, 'sum']} sur {inf.loc[1, 'size']} en médical, {inf.loc[0, 'sum']} sur {inf.loc[0, 'size']} ailleurs.

![Concurrence](figures/1_concurrence.png)

## 2. Concurrents

{len(conc)} entreprises sur des lots attribués ; seulement {len(repetes)} apparaissent dans au moins deux appels d'offres.
L'historique des entreprises reste donc très mince.

![Concurrents](figures/2_concurrents.png)

Un taux de 100 % ne veut pas dire que l'entreprise bat ses concurrents : souvent, elle était **seule** sur le lot.

{tableau(["Entreprise", "Victoires", "Lots attribués", "Dont lots où elle était seule"],
         [[r.entreprise_unifiee, r.victoires, r.nb_lots, r.lots_sans_concurrent] for r in conc[conc.nb_lots >= 5].itertuples()])}

## 3. Prix

### Le moins cher gagne-t-il ?

L'offre gagnante est au prix le plus bas dans {int((gagnants.rang == 1).sum())} lots sur {len(gagnants)}, égalités comprises.

![Position du gagnant](figures/3_position_gagnant.png)

Lots où le gagnant n'est pas le moins cher ({len(perd)}) :

{tableau(["Référence", "Lot", "Rang du gagnant", "Écart au moins cher", "Écart à la médiane", "Écart à la moyenne"],
         [[r.reference, r.lot, f"{r.rang} sur {r.nb_candidats_lot}", f"{r.ecart_min * 100:+.1f} %".replace(".", ","),
           f"{r.ecart_mediane * 100:+.1f} %".replace(".", ","), f"{r.ecart_moyenne * 100:+.1f} %".replace(".", ",")]
          for r in perd.itertuples()])}

### Deux règles simples

La deuxième règle choisit l'offre la plus proche de la **moyenne** des offres, sans la dépasser. Elle imite la logique du
« prix de référence » du décret, mais sans l'estimation de l'administration. La vraie règle est testée plus bas.
Une égalité de prix compte comme un tirage au sort entre les offres concernées.

![Règles](figures/4_regles.png)

{tableau(["Lots", "AO", "Nombre de lots", "Règle", "Gagnant bien désigné", "IC 95 % (par AO)"],
         [[r.groupe, r.nb_ao, r.nb_lots, r.regle, pc(r.taux),
           "" if pd.isna(r.ic_bas) else f"{pc(r.ic_bas)} à {pc(r.ic_haut)}"] for r in resume.itertuples()])}

Sur tous les lots : le moins cher {pc(tous.taux['Le moins cher'])}, le plus proche sous la moyenne
{pc(tous.taux['Le plus proche sous la moyenne'])}, le hasard {pc(tous.taux['Hasard'])}. **Ce sont les repères à battre en F.5.**
Attention : la règle de la moyenne demande de connaître les prix des concurrents. C'est une analyse après coup, pas une entrée du modèle.

Par catégorie, et selon le critère écrit dans le PV :

{tableau(["Groupe", "AO", "Lots", "Offres par lot (médiane)", "Le moins cher", "Sous la moyenne", "Hasard"],
         [[r.groupe, r.nb_ao, r.nb_lots, f"{r.offres_mediane:g}", pc(r.moins_disant), pc(r.proche_moyenne), pc(r.hasard)]
          for r in groupes.itertuples()])}

Le critère est recopié du PV. Pour s'en servir dans le modèle, il faudra le lire dans le règlement de consultation, avant l'ouverture.

### Le prix de référence

Le décret n° 2-22-431 (Bulletin officiel n° 7184 du 6 avril 2023, articles 43 et 44) fixe la règle pour les travaux, les fournitures et
les services autres que les études : **P = (E + moyenne des offres retenues) / 2**, où E est l'estimation du maître d'ouvrage.
Gagne l'offre la plus proche de P par en dessous ; si aucune n'est sous P, la plus proche au-dessus.
Le texte a été relevé sur sgg.gov.ma ; les éventuelles modifications de l'article 23 depuis 2023 n'ont pas été vérifiées.

Dans les {len(publies)} lots où E et P sont tous deux connus, P recalculé est à moins de 10 DH du P publié dans {int((ecart_p < 10).sum())} cas.

**La règle désigne le vrai gagnant dans {int(reference.regle_respectee.sum())} lots sur {len(reference)} ({pc(reference.regle_respectee.mean())}).**

{tableau(["Lots", "AO", "Nombre de lots", "Règle du décret", "IC 95 % (par AO)"],
         [[nom, t.id_ao.nunique(), len(t), pc(t.regle_respectee.mean()),
           "{} à {}".format(*(pc(b) for b in bootstrap_par_ao(t, "regle_respectee")))] for nom, t in par_taille])}

Les {len(exceptions)} exceptions (détail de tous les lots dans `tables/prix_reference.csv`). Dans {moins_disant} cas, le PV dit que le marché va au moins-disant :

{tableau(["Référence", "Lot", "Offres admises", "Critère écrit dans le PV", "Estimation", "P calculé", "Offre attendue", "Offre gagnante"],
         [[r.reference, r.lot, r.n, "" if pd.isna(r.critere) else r.critere, mad(r.estimation), mad(r.prix_reference_calcule),
           mad(r.offre_attendue), mad(r.offre_gagnante)] for r in exceptions.itertuples()])}

Conséquence pratique : avec beaucoup de concurrents, il faut viser juste sous P, pas le prix le plus bas. Mais P dépend des prix des autres,
inconnus au moment de répondre.
Avec au moins 5 offres, la moitié des gagnants sont à moins de {nombreux.ecart_mediane.abs().median() * 100:.1f} % de la médiane des offres ({len(nombreux)} lots).

### Prix tous identiques

{sans_choix.id_ao.nunique()} marchés de nettoyage et de gardiennage ont reçu {len(sans_choix)} offres, presque toutes au même prix au centime près.
Plusieurs PV disent que le gagnant a été tiré au sort. Aucun modèle ne peut prédire ce résultat : la probabilité est 1 / nombre d'offres admises.
Ces lots sont exclus des comparaisons de prix.

### Offres très basses

Offres à plus de 20 % sous la médiane (lots d'au moins 3 offres) : {len(basses)}, dont {int(basses.gagnant.sum())} gagnante(s).
{'; '.join(f"{r.entreprise} ({r.reference}, {r.ecart_mediane * 100:.0f} %)" for r in basses.itertuples()) or 'Aucune'}.
Ce seuil est un choix d'analyse, pas le seuil légal.

### Écart à l'estimation

Estimation connue pour {len(est)} offres gagnantes : écart de {est_ecart.min() * 100:+.1f} % à {est_ecart.max() * 100:+.1f} %,
médiane {est_ecart.median() * 100:+.1f} %. La moitié des gagnants sont entre {est_ecart.quantile(.25) * 100:+.1f} % et {est_ecart.quantile(.75) * 100:+.1f} % de l'estimation.

## 4. Bons de commande

{len(d['bons'])} résultats publiés en quelques jours ({d['bons'].date_publication.min()[:10]} au {d['bons'].date_publication.max()[:10]}), 600 par catégorie avant retrait des doublons.

{tableau(["Catégorie", "Résultats", "Infructueux", "Devis (médiane)", "Montant TTC (médiane)"],
         [[r.filtre_categorie, r.nb, pc(r.taux_infructueux), f"{r.devis_median:g}", f"{r.montant_median:,.0f} MAD".replace(",", " ")]
          for r in bons.itertuples()])}

## 5. Tendances nationales

![Tendances](figures/5_tendances.png)

- Appels d'offres : {ao.mois.min()} à {ao.mois.max()} ; bons de commande : {bc.mois.min()} à {bc.mois.max()}.
- Les hausses d'avis publiés peuvent venir d'une meilleure collecte et non d'une vraie augmentation. L'autre version des
  fichiers donne des nombres très différents : cette courbe est à prendre avec prudence.
- Pour les bons de commande, les deux versions sont presque identiques.

## 6. Conséquences pour le modèle (F.5)

1. Séparer les lots à un seul déposant des lots avec un vrai choix.
2. Comparer le modèle au hasard et au moins-disant, en groupant par appel d'offres.
3. Ne pas supposer que baisser le prix augmente toujours la probabilité de gagner.
4. Utiliser l'estimation : elle entre dans le calcul du prix de référence, et l'avis la publie avant l'ouverture (article 23 du décret).
5. Traiter à part les marchés à prix identiques (nettoyage, gardiennage) : chances égales pour tous.
6. Les règles simples ci-dessus utilisent les prix des concurrents : le modèle, qui ne les voit pas, peut très bien faire moins bien.
"""


def calculer() -> dict:
    d = charger()
    prix = prix_par_offre(d["jeu"])
    regles = comparer_regles(prix)
    return {"d": d, "prix": prix, "regles": regles, "resume": resume_regles(regles),
            "ach": stats_acheteurs(d["lots"], regles), "conc": stats_concurrents(d["jeu"]),
            "bons": stats_bons(d["bons"]), "reference": verifier_prix_reference(prix),
            "groupes": regles_par_groupe(prix, regles)}


def main() -> None:
    r = calculer()
    d = r["d"]
    (RAPPORTS / "figures").mkdir(parents=True, exist_ok=True)
    (RAPPORTS / "tables").mkdir(parents=True, exist_ok=True)
    for nom, fig in {"1_concurrence": fig_concurrence(d["lots"], d["jeu"]), "2_concurrents": fig_concurrents(r["conc"]),
                     "3_position_gagnant": fig_position_gagnant(r["prix"]), "4_regles": fig_regles(r["resume"]),
                     "5_tendances": fig_tendances(d["ao_mois"], d["bc_mois"])}.items():
        fig.savefig(RAPPORTS / "figures" / f"{nom}.png")
        plt.close(fig)
    for nom, table in {"acheteurs": r["ach"], "concurrents": r["conc"], "regles_par_lot": r["regles"],
                       "regles_resume": r["resume"], "bons_commande": r["bons"],
                       "prix_reference": r["reference"], "regles_par_groupe": r["groupes"]}.items():
        table.to_csv(RAPPORTS / "tables" / f"{nom}.csv", sep=";", index=False, encoding="utf-8-sig")
    (RAPPORTS / "analyses_F3_F4.md").write_text(rapport(**r), encoding="utf-8")
    print("rapport, figures et tables écrits dans reports/")


if __name__ == "__main__":
    main()
