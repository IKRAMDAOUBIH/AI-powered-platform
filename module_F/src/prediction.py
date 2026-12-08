"""F.5 - Prédire une offre et expliquer le résultat. Utilisé par l'API (F.7)."""
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

import regle
import variables as v

MODELE = Path(__file__).resolve().parent.parent / "models" / "modele_F.joblib"
SCENARIOS = (2, 4, 7, 15)

# Variables qui décrivent une même idée : leurs effets sont additionnés dans l'explication.
GROUPES = {"services": "catégorie", "travaux": "catégorie", "medical": "marché médical ou non",
           "simplifie": "type de procédure", "international": "type de procédure",
           "plusieurs_lots": "un ou plusieurs lots", "groupement": "offre seule ou en groupement",
           "ao_connus": "historique de l'entreprise", "taux_victoire_connu": "historique de l'entreprise",
           "montant_log10": "montant proposé"}


@lru_cache
def charger() -> dict:
    return joblib.load(MODELE)


def sigmoide(z):
    return 1 / (1 + np.exp(-z))


def contributions(modele, x: pd.DataFrame) -> pd.DataFrame:
    """Part de chaque variable dans la log-cote, par rapport à l'offre moyenne du jeu d'apprentissage.
    Constante du modèle + somme des contributions = log-cote de la probabilité annoncée."""
    return pd.DataFrame(modele["echelle"].transform(x) * modele["modele"].coef_[0], index=x.index, columns=x.columns)


def facteur(nom: str, effet: float) -> dict:
    return {"facteur": nom, "effet_points": round(100 * float(effet), 1)}


def etape(fiche: dict, nom: str, x: pd.DataFrame) -> tuple[float, list[dict]]:
    """Régression logistique : probabilité et effet de chaque groupe de variables."""
    e = fiche["etapes"][nom]
    if not e["utiliser_modele"]:
        return e["taux"], []
    c = contributions(e["modele"], x[e["variables"]]).iloc[0].groupby(GROUPES).sum()
    z = float(e["modele"]["modele"].intercept_[0] + c.sum())
    p = float(sigmoide(z))
    effets = [facteur(k, p - sigmoide(z - ci)) for k, ci in c.items()]
    return p, sorted((f for f in effets if f["effet_points"]), key=lambda f: -abs(f["effet_points"]))


def etape_prix(m: dict, ecart: float, categorie: str, n: int | None) -> tuple[float, list[dict]]:
    """Modèle de prix. Les effets s'ajoutent exactement : taux moyen + concurrence + prix = probabilité."""
    def p_de(valeur):
        return float(regle.predire(m, [ecart], [valeur], [categorie])[0])
    if n is None:
        p = float(regle.predire_sans_n(m, [ecart], [categorie])[0])
        return p, [facteur("prix proposé et concurrence habituelle de la catégorie", p - m["taux"])]
    s = m["chances_moyennes"][int(regle.classe_n(n))]  # même concurrence, prix moyen
    sans_prix = float(sigmoide(m["constante"] + m["coef"] @ [regle.logit(s), regle.logit(1 / n)]))
    p = p_de(n)
    return p, [facteur(f"concurrence supposée ({n} offres)", sans_prix - m["taux"]),
               facteur(f"prix à {100 * ecart:+.1f} % de l'estimation".replace(".", ","), p - sans_prix)]


def predire(categorie: str, montant_propose: float, procedure: str = "AOO", medical: bool = False, nb_lots: int = 1,
            groupement: bool = False, estimation: float | None = None, nb_offres: int | None = None,
            ao_connus: int = 0, ao_gagnes: int = 0, fiche: dict | None = None) -> dict:
    """estimation : celle de l'avis, dans la même base (TTC ou HT) que le montant. nb_offres : nombre total d'offres
    admises supposé, la vôtre comprise. ao_connus, ao_gagnes : participations et victoires passées déjà publiées."""
    if categorie not in regle.PLANCHERS:
        raise ValueError("categorie : fournitures, services ou travaux")
    if not montant_propose > 0 or (estimation is not None and not estimation > 0):
        raise ValueError("montant et estimation doivent être positifs")
    if not 0 <= ao_gagnes <= ao_connus:
        raise ValueError("ao_gagnes doit être compris entre 0 et ao_connus")
    if nb_offres is not None and nb_offres < 2:
        raise ValueError("nb_offres : au moins 2, votre offre comprise")
    fiche = fiche or charger()
    offre = pd.DataFrame([{"id_ao": "", "entreprise_unifiee": "", "categorie": categorie, "medical": int(medical),
                           "procedure": procedure, "nb_lots": nb_lots, "groupement": int(groupement),
                           "date_reference": "", "montant_avant": montant_propose,
                           "estimation_comparable": np.nan if estimation is None else estimation}])
    x = v.construire(offre, pd.DataFrame({"ao_connus": [ao_connus], "ao_gagnes": [ao_gagnes]}))
    p1, _ = etape(fiche, "admis", x)
    limites, scenarios, ecart, prix_gagnant = [], [], None, None
    if estimation is None:
        p2, effets = etape(fiche, "sans_estimation", x)
        methode, prouve, source = "sans estimation", False, fiche["etapes"]["sans_estimation"]
        limites.append("Estimation absente : elle doit figurer dans l'avis d'appel d'offres. Le prix n'est presque pas pris en compte.")
    else:
        source, ecart = fiche["prix"], montant_propose / estimation - 1
        p2, effets = etape_prix(source, ecart, categorie, nb_offres)
        methode, prouve = ("règle et prix, nombre d'offres supposé", fiche["gain_prouve"]["avec_n"]) if nb_offres else (
            "règle et prix, nombre d'offres inconnu", fiche["gain_prouve"]["sans_n"])
        if "gagnants" in source:  # absent des modèles antérieurs à F5-4
            q = regle.prix_gagnant(source, categorie, nb_offres)
            prix_gagnant = {"prix_median": round(estimation * (1 + q["mediane"]), 2),
                            "fourchette": [round(estimation * (1 + q["q25"]), 2), round(estimation * (1 + q["q75"]), 2)],
                            "ecart_median_pct": round(100 * q["mediane"], 1), "lots_observes": q["lots"],
                            "selection": q["selection"]}
            limites.append("Prix gagnant estimé : prix gagnants de lots passés comparables. La moitié tombe dans la fourchette. "
                           "En moyenne, il ne fait pas mieux que l'estimation elle-même pour deviner le prix gagnant.")
        for n in SCENARIOS:
            q = float(regle.predire(source, [ecart], [n], [categorie])[0])
            scenarios.append({"nb_offres": n, "probabilite_gagne_si_admis": round(q, 3), "probabilite_gagne": round(p1 * q, 3)})
        if ecart > regle.PLAFOND + regle.TOL:
            limites.append("Prix à plus de 20 % au-dessus de l'estimation : offre excessive selon l'article 44 du décret 2-22-431.")
        if ecart < regle.PLANCHERS[categorie] - regle.TOL:
            limites.append("Prix sous le seuil d'offre anormalement basse de l'article 44 du décret 2-22-431.")
        limites.append("Le calcul suppose que l'acheteur applique le prix de référence. Certains marchés vont au moins-disant, "
                       "à la meilleure note (études) ou au tirage au sort (prix identiques).")
        if nb_offres is None:
            limites.append("Nombre d'offres inconnu : voir les scénarios.")
        else:
            limites.append("Le résultat n'est valable que si votre hypothèse sur le nombre d'offres est proche de la réalité.")
    if ao_connus and estimation is not None and not fiche["etapes"]["admis"]["utiliser_modele"]:
        limites.append("Le profil de l'entreprise n'entre pas dans ce calcul : les modèles testés avec lui n'ont pas fait mieux, de façon prouvée, que le taux moyen.")
    if not prouve:
        limites.append("Dans ce mode, le modèle ne fait pas mieux, de façon prouvée, que le repère simple.")
    bas, haut = fiche["montant_min_max"]
    if not bas <= montant_propose <= haut:
        limites.append("Montant hors de la plage observée pendant l'apprentissage.")
    return {"probabilite_admis": round(p1, 3), "probabilite_gagne_si_admis": round(p2, 3),
            "probabilite_gagne": round(p1 * p2, 3), "taux_moyen_gagne": round(p1 * source["taux"], 3),
            "methode": methode, "explication": effets, "scenarios": scenarios,
            "ecart_estimation_pct": None if ecart is None else round(100 * ecart, 1), "prix_gagnant_estime": prix_gagnant,
            "confiance": "moyenne" if prouve and source["ao"] >= 50 else "faible",
            "limites": limites, "ao_apprentissage": source["ao"]}
