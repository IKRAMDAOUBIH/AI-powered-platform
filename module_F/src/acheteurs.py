"""F.7 - Statistiques observées d'un acheteur public, servies par l'API.

Lit les tables de F.2 et F.3 (data/processed/jeu_propre.csv, reports/tables/acheteurs.csv). Elles décrivent
le passé et n'entrent pas dans le modèle."""
from functools import lru_cache
from pathlib import Path

import pandas as pd

from nettoyage import normaliser_acheteur

RACINE = Path(__file__).resolve().parent.parent
MINIMUM_AO = 5  # en dessous, on ne peut pas décrire les habitudes d'un acheteur
MINIMUM_RECURRENT = 2  # appels d'offres où l'entreprise a déposé, pour être un concurrent récurrent


@lru_cache
def charger() -> tuple[pd.DataFrame, pd.DataFrame]:
    def lire(chemin):
        return pd.read_csv(RACINE / chemin, sep=";", encoding="utf-8-sig", dtype={"lot": str})
    return lire("reports/tables/acheteurs.csv"), lire("data/processed/jeu_propre.csv")


def chercher(nom: str, table: pd.DataFrame) -> list[str]:
    """Nom exact (sans accents, majuscules ni ponctuation), sinon tous les acheteurs qui contiennent chaque mot."""
    cle = normaliser_acheteur(nom)
    if not cle:
        return []
    noms = table.acheteur_unifie
    if (noms == cle).any():
        return [cle]
    return [n for n in noms if set(cle.split()) <= set(n.split())]


def recurrents(t: pd.DataFrame, minimum: int = MINIMUM_RECURRENT, limite: int = 20) -> list[dict]:
    """Entreprises ayant déposé dans au moins `minimum` appels d'offres de la sélection, et leurs victoires."""
    r = t.groupby("entreprise_unifiee").agg(nom=("entreprise", "first"), appels_offres=("id_ao", "nunique"),
                                            lots_deposes=("id_lot", "nunique"), lots_gagnes=("gagnant", "sum"))
    r = r[r.appels_offres >= minimum].sort_values(["appels_offres", "lots_gagnes"], ascending=False).head(limite)
    return [{"entreprise": i, "nom_sur_un_pv": x.nom, "appels_offres": int(x.appels_offres),
             "lots_deposes": int(x.lots_deposes), "lots_gagnes": int(x.lots_gagnes)} for i, x in r.iterrows()]


def ou_vide(x):
    """NaN -> None, pour le JSON."""
    return None if pd.isna(x) else x


def statistiques(cle: str, table: pd.DataFrame, jeu: pd.DataFrame) -> dict:
    a = table.set_index("acheteur_unifie").loc[cle]
    t = jeu[jeu.acheteur_unifie == cle]
    g = t[(t.gagnant == 1) & t.montant_final.notna()].sort_values("date_reference", ascending=False)
    ecarts = 100 * (g.montant_final / g.estimation_comparable.astype(float) - 1)
    connus = ecarts.dropna()
    marches = [{"reference": r.reference, "lot": r.lot, "objet": r.objet, "categorie": r.categorie,
                "date": ou_vide(r.date_reference), "estimation": ou_vide(r.estimation_comparable),
                "prix_gagnant": r.montant_final, "base": r.base_retenue,
                "ecart_estimation_pct": None if pd.isna(e) else round(e, 1), "a_verifier": bool(r.a_verifier)}
               for r, e in zip(g.itertuples(), ecarts)]
    ao = t.drop_duplicates("id_ao")
    delai = (pd.to_datetime(ao.date_achevement) - pd.to_datetime(ao.date_ouverture)).dt.days.dropna()
    sort = t.cible_admis.dropna().astype(int)
    limites = []
    if a.nb_ao < MINIMUM_AO:
        limites.append(f"Seulement {a.nb_ao} appel(s) d'offres observé(s) : ne pas en déduire les habitudes de l'acheteur.")
    if g.a_verifier.any():
        limites.append("Une partie des prix vient de PV scannés, pas encore relus par une personne.")
    return {"acheteur": a.acheteur, "nb_appels_offres": int(a.nb_ao), "nb_lots": int(a.nb_lots),
            "periode": {"debut": ou_vide(t.date_reference.min()), "fin": ou_vide(t.date_reference.max())},
            "nb_moyen_deposants": ou_vide(a.deposants_moyen),
            "infructueux": {"lots": int(a.nb_infructueux), "taux": a.taux_infructueux, "ic95": [a.ic_bas, a.ic_haut]},
            "concurrence": {"lots_avec_au_moins_2_offres": int(a.lots_avec_concurrence),
                            "lots_gagnes_par_le_moins_cher": ou_vide(a.moins_disant_gagne)},
            "ecart_prix_gagnant_estimation_pct": {
                "lots": len(connus), "mediane": round(connus.median(), 1) if len(connus) else None},
            "delai_jugement_jours": {"appels_offres": len(delai), "median": ou_vide(delai.median()),
                                     "moyen": None if delai.empty else round(delai.mean(), 1)},
            "offres_ecartees": {"offres_jugees": len(sort), "ecartees_admin_ou_technique": int((sort == 0).sum()),
                                "taux": None if sort.empty else round(1 - sort.mean(), 3)},
            "concurrents_recurrents": recurrents(t),
            "criteres_attribution": [] if pd.isna(a.criteres) else a.criteres.split(" / "),
            "marches": marches, "limites": limites}
