"""F.5 - Variables du modèle, toutes connues AVANT l'ouverture des plis.

Le modèle ne peut lire que les colonnes de ENTREES (liste blanche). Les prix des concurrents, le nombre de
candidats et le sort des offres n'y sont pas. Le seul usage des résultats est l'historique des entreprises,
limité aux appels d'offres dont le résultat était déjà achevé à la date étudiée.
"""
import numpy as np
import pandas as pd

ENTREES = ["id_ao", "entreprise_unifiee", "categorie", "medical", "procedure", "nb_lots", "groupement",
           "date_reference", "montant_avant", "estimation_comparable"]

# Étape 1 sans montant : le PV ne donne presque jamais le prix d'un dossier écarté, son absence trahirait le résultat.
VARIABLES_ADMIS = ["services", "travaux", "medical", "simplifie", "international", "plusieurs_lots",
                   "groupement", "ao_connus", "taux_victoire_connu"]
VARIABLES_GAGNE = VARIABLES_ADMIS + ["montant_log10"]

LIBELLES = {"services": "catégorie services", "travaux": "catégorie travaux", "medical": "marché médical",
            "simplifie": "procédure simplifiée (AOOS)", "international": "procédure internationale (AOOI)",
            "plusieurs_lots": "appel d'offres à plusieurs lots", "groupement": "offre en groupement",
            "ao_connus": "participations passées connues", "taux_victoire_connu": "victoires passées connues",
            "montant_log10": "montant proposé"}

POIDS_A_PRIORI = 2  # une entreprise sans historique reçoit le taux neutre ; il faut plusieurs AO pour s'en éloigner
TAUX_NEUTRE = 0.25


def taux_lisse(victoires, participations):
    return (victoires + POIDS_A_PRIORI * TAUX_NEUTRE) / (participations + POIDS_A_PRIORI)


def historique(offres: pd.DataFrame, passe: pd.DataFrame) -> pd.DataFrame:
    """Pour chaque offre : AO passés de l'entreprise et AO gagnés (au moins un lot), dont le résultat est
    strictement antérieur à la date de référence de l'offre. Un AO sans date d'achèvement n'est jamais utilisé."""
    p = passe.dropna(subset=["date_achevement"]).groupby(["entreprise_unifiee", "id_ao"]).agg(
        date_achevement=("date_achevement", "max"), gagnant=("gagnant", "max")).reset_index()
    cles = offres[["entreprise_unifiee", "id_ao", "date_reference"]].drop_duplicates()
    m = cles.merge(p, on="entreprise_unifiee", suffixes=("", "_passe"))
    m = m[(m.date_achevement < m.date_reference) & (m.id_ao != m.id_ao_passe)]
    r = m.groupby(["entreprise_unifiee", "id_ao"]).agg(ao_connus=("gagnant", "size"), ao_gagnes=("gagnant", "sum"))
    r = offres[["entreprise_unifiee", "id_ao"]].join(r, on=["entreprise_unifiee", "id_ao"])
    return r[["ao_connus", "ao_gagnes"]].fillna(0)


def construire(offres: pd.DataFrame, connu: pd.DataFrame) -> pd.DataFrame:
    """offres : colonnes ENTREES. connu : colonnes ao_connus et ao_gagnes, même index."""
    o = offres[ENTREES]
    x = pd.DataFrame(index=o.index)
    x["services"] = (o.categorie == "services").astype(float)
    x["travaux"] = (o.categorie == "travaux").astype(float)
    x["medical"] = o.medical.astype(float)
    x["simplifie"] = (o.procedure == "AOOS").astype(float)
    x["international"] = (o.procedure == "AOOI").astype(float)
    x["plusieurs_lots"] = (o.nb_lots > 1).astype(float)
    x["groupement"] = o.groupement.astype(float)
    x["ao_connus"] = np.log1p(connu.ao_connus.astype(float))
    x["taux_victoire_connu"] = taux_lisse(connu.ao_gagnes, connu.ao_connus)
    x["montant_log10"] = np.log10(o.montant_avant.astype(float))
    x["ecart_estimation"] = o.montant_avant / o.estimation_comparable.astype(float) - 1  # modèle de prix (regle.py)
    return x


# ---------- variables de l'acheteur (testées en F.6, voir modele.evaluer_acheteur) ----------
TYPES_ACHETEUR = [("sante", r"HOSPITAL|HOSPITALIER|SANITAIRE|SANTE"),
                  ("collectivite", r"^(COMMUNE|CONSEIL|REGION|PROVINCE|PREFECTURE|COLLECTIVITE|GOUVERNEUR)\b"),
                  ("etat", r"^(MINISTERE|DIRECTION|DELEGATION|ADMINISTRATION)\b")]  # sinon : établissement ou société publique
VARIABLES_ACHETEUR = ["acheteur_connu", "acheteur_offres_par_lot", "acheteur_taux_ecartes",
                      "acheteur_sante", "acheteur_collectivite", "acheteur_etat"]
POIDS_ACHETEUR = 2  # comme pour les entreprises : il faut plusieurs AO passés pour s'éloigner de la moyenne


def type_acheteur(nom_unifie: str) -> str:
    import re
    return next((t for t, motif in TYPES_ACHETEUR if re.search(motif, nom_unifie or "")), "etablissement")


def historique_acheteur(offres: pd.DataFrame, passe: pd.DataFrame) -> pd.DataFrame:
    """Pour chaque offre : AO passés du même acheteur dont le résultat est strictement antérieur à la date de référence,
    offres admises par lot et offres écartées dans ces AO. L'AO lui-même n'est jamais compté."""
    p = passe.dropna(subset=["date_achevement"])
    lots = p.groupby(["acheteur_unifie", "id_ao", "id_lot"]).agg(
        date_achevement=("date_achevement", "max"), admises=("cible_admis", lambda s: (s == 1).sum()),
        ecartees=("cible_admis", lambda s: (s == 0).sum()), jugees=("cible_admis", "count")).reset_index()
    cles = offres[["acheteur_unifie", "id_ao", "date_reference"]].drop_duplicates()
    m = cles.merge(lots, on="acheteur_unifie", suffixes=("", "_passe"))
    m = m[(m.date_achevement < m.date_reference) & (m.id_ao != m.id_ao_passe)]
    r = m.groupby(["acheteur_unifie", "id_ao"]).agg(acheteur_ao=("id_ao_passe", "nunique"), lots=("id_lot", "size"),
                                                   admises=("admises", "sum"), ecartees=("ecartees", "sum"),
                                                   jugees=("jugees", "sum"))
    r = offres[["acheteur_unifie", "id_ao"]].join(r, on=["acheteur_unifie", "id_ao"])
    return r[["acheteur_ao", "lots", "admises", "ecartees", "jugees"]].fillna(0)


def variables_acheteur(offres: pd.DataFrame, h: pd.DataFrame, moyennes: dict) -> pd.DataFrame:
    """moyennes : offres admises par lot et taux d'écartement de l'apprentissage, vers lesquels on ramène les
    acheteurs peu connus."""
    x = pd.DataFrame(index=offres.index)
    x["acheteur_connu"] = np.log1p(h.acheteur_ao)
    x["acheteur_offres_par_lot"] = (h.admises + POIDS_ACHETEUR * moyennes["offres_par_lot"]) / (h.lots + POIDS_ACHETEUR)
    x["acheteur_taux_ecartes"] = (h.ecartees + POIDS_ACHETEUR * moyennes["taux_ecartes"]) / (h.jugees + POIDS_ACHETEUR)
    t = offres.acheteur_unifie.map(type_acheteur)
    for k in ("sante", "collectivite", "etat"):
        x[f"acheteur_{k}"] = (t == k).astype(float)
    return x
