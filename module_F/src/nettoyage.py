"""F.2 - Nettoyage : python src/nettoyage.py

Entrées  : data/processed/appels_offres_lots.csv et offres_soumissionnaires.csv (F.1),
           data/raw/bons_commande/*.csv, data/referentiels/*.csv
Sorties  : data/processed/jeu_propre.csv                   une ligne par entreprise et par lot
           data/processed/bons_commande_propres.csv        analyses seulement, pas le modèle
           data/processed/correspondance_entreprises.csv   nom d'origine -> nom unifié
           reports/qualite_F2.md                           rapport de qualité

Les colonnes d'origine ne sont jamais modifiées : les valeurs nettoyées sont dans de nouvelles colonnes.
"""
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

RACINE = Path(__file__).resolve().parent.parent
TRAITES, REFERENTIELS = RACINE / "data" / "processed", RACINE / "data" / "referentiels"
BONS = RACINE / "data" / "raw" / "bons_commande" / "bc_resultats_portail_1800_2026-12-03.csv"
TVA = 0.20

FORMES = re.compile(r"\b(STES?|SOCIETES?|SARLAU|SARL|AU|SA)\b")
MEDICAL = re.compile(r"M[EÉ]DICAMENT|R[EÉ]ACTIF|BIOM[EÉ]DICA", re.I)


# ---------- noms ----------
def sans_accents(texte: str) -> str:
    return unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().upper()


def normaliser_entreprise(nom: str) -> str:
    """Majuscules, sans accents, ponctuation, sigle entre parenthèses ni forme juridique."""
    texte = re.sub(r"\([^)]*\)", " ", sans_accents(nom)).replace(".", "")
    texte = " ".join(re.sub(r"[^A-Z0-9&+]", " ", texte).split())
    return " ".join(FORMES.sub(" ", texte).split()) or texte


def normaliser_acheteur(nom: str) -> str:
    return " ".join(re.sub(r"[^A-Z0-9]", " ", sans_accents(nom)).split())


def decouper_groupement(nom: str) -> list[str]:
    """Membres d'un groupement ; une entreprise seule donne une liste d'un élément."""
    if not re.match(r"\s*GROUPEMENT\b", sans_accents(nom)) or "/" not in nom:
        return [nom]
    return re.sub(r"^\s*groupement\b", "", nom, flags=re.I).split("/")


def nom_unifie(nom: str, alias: dict[str, str]) -> str:
    membres = [normaliser_entreprise(m) for m in decouper_groupement(nom)]
    return " + ".join(sorted(alias.get(m, m) for m in membres))


# ---------- montants ----------
def deduire_base(offres: pd.DataFrame) -> pd.Series:
    """Base non précisée : TTC déduite si toutes les offres de l'AO (au moins 2) donnent
    un montant HT en dirhams entiers une fois divisées par 1,20. Sinon elle reste non précisée."""
    entier = ((offres.montant_final / (1 + TVA)).round(4) % 1 == 0)[offres.montant_final.notna()]
    par_ao = entier.groupby(offres.id_ao).agg(["all", "size"])
    deduits = par_ao.index[par_ao["all"] & (par_ao["size"] >= 2)]
    base = offres.base.where(offres.base.isin(["HT", "TTC"]), "non_precise")
    return base.mask((base == "non_precise") & offres.id_ao.isin(deduits) & ~offres.medical, "TTC")


def region_du_lieu(lieu, regions: dict[str, str]) -> str:
    """« Figuig / Errachidia » : région commune, sinon « plusieurs régions »."""
    if pd.isna(lieu):
        return "non_precise"
    if lieu in regions:
        return regions[lieu]
    trouvees = {regions.get(x) for x in lieu.split(" / ")}
    return "non_precise" if None in trouvees else trouvees.pop() if len(trouvees) == 1 else "plusieurs régions"


def ajouter_ht_ttc(t: pd.DataFrame) -> None:
    """Conversion à 20 %. Produits médicaux : taux incertain, donc aucune conversion."""
    ttc, ht, convertible = t.base_retenue == "TTC", t.base_retenue == "HT", ~t.medical
    t["montant_ttc"] = np.where(ttc, t.montant_final,
                                np.where(ht & convertible, t.montant_final * (1 + TVA), np.nan)).round(2)
    t["montant_ht"] = np.where(ht, t.montant_final,
                               np.where(ttc & convertible, t.montant_final / (1 + TVA), np.nan)).round(2)
    t["conversion_tva"] = np.where(t.montant_final.isna() | (t.base_retenue == "non_precise"), "",
                                   np.where(convertible, "20 %", "non convertie (médical)"))


# ---------- jeu propre ----------
def construire_jeu(lots: pd.DataFrame, offres: pd.DataFrame, alias: dict, regions: dict) -> pd.DataFrame:
    contexte = ["id_ao", "reference", "acheteur", "objet", "procedure", "categorie", "lieu", "nb_lots",
                "date_publication", "date_limite_remise", "date_ouverture", "date_achevement",
                "critere_attribution", "type_montant", "classement", "collecte"]
    t = offres.rename(columns={"statut": "statut_offre", "doute": "doute_offre"}).merge(
        lots[contexte].drop_duplicates("id_ao"), on="id_ao", how="left", validate="many_to_one")
    t = t.merge(lots[["id_lot", "statut", "estimation_administration", "estimation_source", "estimation_deduite",
                     "prix_reference"]].rename(
        columns={"statut": "statut_lot"}), on="id_lot", how="left", validate="many_to_one")
    t["statut_lot"] = t.statut_lot.fillna("lot_inconnu")

    t["entreprise_unifiee"] = t.entreprise.map(lambda n: nom_unifie(n, alias))
    t["groupement"] = t.entreprise.str.match(r"\s*groupement\b", case=False).astype(int)
    t["acheteur_unifie"] = t.acheteur.map(normaliser_acheteur)
    t["region"] = t.lieu.map(lambda l: region_du_lieu(l, regions))
    t["medical"] = t.objet.str.contains(MEDICAL)

    # Date de référence pour l'ordre chronologique (historique des entreprises en F.5).
    t["date_reference"] = t.date_ouverture.fillna(t.date_limite_remise).fillna(t.date_achevement)
    t["date_reference_origine"] = np.select(
        [t.date_ouverture.notna(), t.date_limite_remise.notna()], ["ouverture", "limite"], "achevement")

    t["montant_final"] = t.montant_apres.astype(float).fillna(t.montant_avant)
    # Taux d'honoraires (%) et redevances ne sont pas des prix : pas de montant comparable.
    t.loc[t.type_montant.fillna("").str.contains("taux|redevance"), "montant_final"] = np.nan
    t["base_retenue"] = deduire_base(t)
    t["base_deduite"] = ((t.base_retenue == "TTC") & (t.base != "TTC")).astype(int)
    ajouter_ht_ttc(t)
    # Estimation du portail : toujours TTC. Celle d'un PV est dans la base du PV. Offres HT : estimation ramenée en HT.
    t["estimation_comparable"] = t.estimation_administration.where(
        ~((t.estimation_source == "portail") & (t.base_retenue == "HT")), t.estimation_administration / (1 + TVA))

    # Études : le décret (art. 43) attribue à la meilleure note technico-financière, pas au prix.
    t.loc[(t.classement == "prix") & t.critere_attribution.fillna("").str.contains(r"\bnote\b", case=False), "classement"] = "note"

    # Cas particuliers.
    t["moins_disant_annonce"] = t.critere_attribution.fillna("").str.contains(r"moins[- ]disant", case=False).astype(int)
    t["elimine_par_plafond"] = t.motif.fillna("").str.contains("plafond").astype(int)
    t["tirage_au_sort"] = t.motif.fillna("").str.contains("tirage au sort").astype(int)
    t["montant_douteux"] = t.doute_offre.fillna("").str.contains("montant|minimum").astype(int)

    # Étape 1 : dossier administratif et technique accepté. Une offre écartée pour son prix a passé
    # cette étape. Sort non précisé : cible vide.
    t["cible_admis"] = t.statut_offre.map({"retenu": 1, "admis_non_retenu": 1, "ecarte_financier": 1,
                                           "ecarte_admin": 0, "ecarte_technique": 0}).astype("Int64")
    # Étape 2 : gagner sachant admis, seulement si le lot a été attribué et qu'il y avait un vrai choix.
    candidat = ((t.statut_lot == "attribue") & (t.cible_admis == 1).fillna(False)
                & t.montant_final.notna() & (t.elimine_par_plafond == 0)
                & (t.classement == "prix"))  # ni note technique, ni tirage au sort entre prix identiques
    t["nb_candidats_lot"] = candidat.groupby(t.id_lot).transform("sum")
    t["utilisable_etape2"] = (candidat & (t.nb_candidats_lot >= 2)).astype(int)
    t["cible_gagne"] = t.gagnant.where(t.utilisable_etape2 == 1).astype("Int64")

    t["deposant_unique"] = ((t.groupby("id_lot").entreprise.transform("size") == 1) & (t.lot != "?")).astype(int)
    t["medical"] = t.medical.astype(int)
    premieres = ["id_lot", "id_ao", "reference", "lot", "entreprise", "entreprise_unifiee", "groupement",
                 "acheteur", "acheteur_unifie"]
    return t[premieres + [c for c in t.columns if c not in premieres]]


def nettoyer_bons(brut: pd.DataFrame, alias: dict) -> pd.DataFrame:
    t = brut.drop(columns="page_source").drop_duplicates().copy()
    t["attribue"] = (t.statut == "Attribué").astype(int)
    t["date_publication"] = pd.to_datetime(t.publie_le, format="%d/%m/%Y à %H:%M").dt.strftime("%Y-%m-%d %H:%M")
    texte = t.montant_ttc.str.replace(r"[^\d,]", "", regex=True).str.replace(",", ".")
    t["montant_ttc_num"] = pd.to_numeric(texte.replace("", np.nan))
    t["entreprise_unifiee"] = [nom_unifie(n, alias) if a else "" for n, a in
                               zip(t.entreprise_attributaire, t.attribue)]
    t["acheteur_unifie"] = t.acheteur.map(normaliser_acheteur)
    return t


def table_correspondance(jeu: pd.DataFrame, bons: pd.DataFrame, alias: dict) -> pd.DataFrame:
    a = jeu[["entreprise", "entreprise_unifiee"]].assign(source="pv")
    b = bons[bons.attribue == 1][["entreprise_attributaire", "entreprise_unifiee"]].rename(
        columns={"entreprise_attributaire": "entreprise"}).assign(source="bons_commande")
    t = pd.concat([a, b]).groupby(["entreprise", "entreprise_unifiee", "source"]).size().rename("nb_lignes").reset_index()

    def methode(nom: str) -> str:
        if len(decouper_groupement(nom)) > 1:
            return "groupement découpé"
        return "alias manuel" if normaliser_entreprise(nom) in alias else "règle automatique"

    t["methode"] = t.entreprise.map(methode)
    return t.sort_values(["entreprise_unifiee", "source"])


# ---------- contrôles et rapport ----------
def controler(jeu: pd.DataFrame, offres: pd.DataFrame, regions: dict) -> list[str]:
    pb = []
    if len(jeu) != len(offres):
        pb.append("nombre de lignes modifié par les jointures")
    origine = ["montant_avant", "montant_apres", "base", "entreprise"]
    if not jeu[origine].reset_index(drop=True).equals(offres[origine].reset_index(drop=True)):
        pb.append("une colonne d'origine a été modifiée")
    if jeu.duplicated(["id_lot", "entreprise_unifiee"]).any():
        pb.append("une entreprise unifiée apparaît deux fois sur le même lot")
    if (jeu[jeu.utilisable_etape2 == 1].groupby("id_lot").cible_gagne.sum() != 1).any():
        pb.append("un lot utilisable n'a pas exactement un gagnant")
    inconnus = {x for l in jeu.lieu.dropna() if l not in regions for x in l.split(" / ")} - set(regions)
    if inconnus:
        pb.append(f"lieux absents de regions.csv : {sorted(inconnus)}")
    return pb


def tableau(donnees: pd.DataFrame) -> str:
    lignes = ["| " + " | ".join(map(str, donnees.columns)) + " |", "|" + "---|" * donnees.shape[1]]
    return "\n".join(lignes + ["| " + " | ".join(map(str, r)) + " |" for r in donnees.itertuples(index=False)])


def fr(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")


def rapport(jeu, lots, bons, nb_bons_bruts, corr, alias_table) -> str:
    utile = jeu[jeu.utilisable_etape2 == 1]
    etape1 = jeu[jeu.cible_admis.notna()]
    avec_prix = jeu[jeu.montant_final.notna()]

    ao = jeu.drop_duplicates("id_ao")
    autres = jeu[jeu.classement != "prix"].groupby("classement").agg(ao=("id_ao", "nunique"), offres=("id_ao", "size"))
    collectes = pd.DataFrame([[c, g.id_ao.nunique(), len(g), int(g.utilisable_etape2.sum()),
                               g[g.utilisable_etape2 == 1].id_ao.nunique()] for c, g in jeu.groupby("collecte")],
                             columns=["Collecte", "Appels d'offres", "Offres", "Offres à l'étape 2", "AO à l'étape 2"])
    estimes = pd.DataFrame([[c, utile.drop_duplicates("id_lot")[c].notna().sum()] for c in
                            ["estimation_administration", "estimation_deduite"]], columns=["Information", "Lots de l'étape 2"])
    manquants = pd.DataFrame([[c, int(ao[c].isna().sum()), len(ao)] for c in
                              ["estimation_administration", "prix_reference", "date_publication", "date_ouverture",
                               "lieu", "critere_attribution"]], columns=["Information", "Absente", "Sur (AO)"])
    pv = lots[lots.source == "pv"]
    groupes = pd.DataFrame([[c, g.id_ao.nunique(), g.id_lot.nunique(), len(g)]
                            for c, g in utile.groupby(utile.categorie.where(utile.medical == 0, "fournitures médicales"))],
                           columns=["Catégorie", "Appels d'offres", "Lots", "Offres"])

    mediane = utile.groupby("id_lot").montant_final.transform("median")
    ecart = utile.montant_final / mediane - 1
    extremes = utile.assign(ecart=ecart)[(ecart.abs() > 0.2) & (utile.nb_candidats_lot >= 3)].sort_values("ecart")
    extremes = pd.DataFrame([[r.reference, r.lot, r.entreprise, fr(r.montant_final), f"{r.ecart:+.0%}", r.statut_offre]
                             for r in extremes.itertuples()],
                            columns=["Référence", "Lot", "Entreprise", "Montant", "Écart à la médiane", "Statut"])

    fusions = corr.groupby("entreprise_unifiee").entreprise.nunique()
    communs = set(corr[corr.source == "pv"].entreprise_unifiee) & set(corr[corr.source == "bons_commande"].entreprise_unifiee)
    attente = alias_table[alias_table.valide != "oui"]
    doutes_base = ao[ao.base_deduite == 1].reference.tolist()
    sans_base = avec_prix[avec_prix.base_retenue == "non_precise"].drop_duplicates("id_ao").reference.tolist()
    return f"""# Rapport de qualité (F.2)

Généré par `src/nettoyage.py` ; ne pas modifier à la main.

## 1. Volumes

- Appels d'offres avec PV : **{jeu.id_ao.nunique()}**, {len(pv)} lots, {len(jeu)} offres, dont {len(avec_prix)} avec prix.
- Période (date de référence) : du {jeu.date_reference.min()} au {jeu.date_reference.max()}.
- Étape 1, P(admis) : {len(etape1)} offres de {etape1.id_ao.nunique()} appels d'offres, dont {int((etape1.cible_admis == 0).sum())} écartées.
- Étape 2, P(gagne | admis) : **{len(utile)} offres, {utile.id_lot.nunique()} lots, {utile.id_ao.nunique()} appels d'offres**.
- Lignes non relues par une personne : {int(jeu.a_verifier.sum())} sur {len(jeu)}.

Offres utilisables à l'étape 2 :

{tableau(groupes)}

Par collecte (lot1 : 20 PV sur 36 choisis pour leur concurrence ; lot2 : une page entière de résultats par catégorie, sans tri ; lot3 : PV en page web, d'avril à septembre 2026) :

{tableau(collectes)}

Les lots d'un même appel d'offres se ressemblent : l'effectif qui compte est le nombre d'appels d'offres.

## 2. Informations manquantes

{tableau(manquants)}

Estimation connue à l'étape 2, sur {utile.id_lot.nunique()} lots (déduite = calculée avec le prix de référence publié) :

{tableau(estimes)}

- Offres sans prix : {len(jeu) - len(avec_prix)}. C'est normal pour un dossier écarté avant l'ouverture du prix.
- Sort non précisé dans le PV : {int(jeu.cible_admis.isna().sum())} offres (cible vide, exclues des deux étapes).
- Lot visé inconnu : {int((jeu.lot == '?').sum())} offres.

## 3. Doublons

- Offres en double dans les PV : {int(jeu.duplicated(['id_lot', 'entreprise_unifiee']).sum())}.
- Bons de commande : {nb_bons_bruts} lignes, {nb_bons_bruts - len(bons)} doublons retirés, {len(bons)} gardées, dont {int((bons.attribue == 0).sum())} infructueuses.

## 4. Noms d'entreprises

- PV : {corr[corr.source == 'pv'].entreprise.nunique()} noms d'origine, {corr[corr.source == 'pv'].entreprise_unifiee.nunique()} noms unifiés.
- {int((fusions > 1).sum())} noms unifiés regroupent plusieurs écritures (PV et bons de commande).
- {len(communs)} entreprises sont présentes dans les deux sources. Le lien repose sur le nom seul : des homonymes sont possibles.
- Groupements : {int(jeu.groupement.sum())} offres. Les membres sont séparés par « + ».

Fusions en attente de ta décision (mettre `oui` dans `data/referentiels/alias_entreprises.csv`) :

{tableau(attente[['nom_normalise', 'nom_canonique', 'justification']])}

## 5. HT et TTC

- Taux supposé : 20 %, comme dans la consigne. Les PV ne donnent pas le taux.
- Produits médicaux : pas de conversion, car le taux peut être différent. `montant_ht` reste vide ({int(((jeu.medical == 1) & jeu.montant_final.notna()).sum())} offres).
- TTC déduite, car toutes les offres divisées par 1,20 tombent sur des dirhams entiers : {', '.join(doutes_base) or 'aucune'}.
- Base inconnue, montants HT et TTC vides : {', '.join(sans_base) or 'aucune'}.
- Pour comparer les offres **d'un même lot**, utiliser `montant_final`, toujours rempli quand il y a un prix.
- Ne pas comparer `montant_final` entre appels d'offres sans regarder `type_montant` (total, annuel, maximum de marché-cadre).

## 6. Cas particuliers

| Cas | Nombre | Traitement |
|---|---|---|
| Lots infructueux | {int((pv.statut == 'infructueux').sum())} lots | gardés pour l'étape 1, exclus de l'étape 2 |
| Lots sans statut | {int((pv.statut == 'non_precise').sum())} lots | exclus de l'étape 2 |
| Lots annulés | {int((lots.statut == 'annule').sum())} lots | aucun concurrent connu, absents du jeu |
| Déposant unique | {int(jeu.deposant_unique.sum())} lots | exclus de l'étape 2 : pas de concurrence |
| Plafond de lots par gagnant | {int(jeu.elimine_par_plafond.sum())} offres | exclues de l'étape 2 : elles n'ont pas perdu sur leur offre |
| Tirage au sort | {int(jeu.tirage_au_sort.sum())} offres | gardées et signalées |
| Classement par note | {autres.offres.get('note', 0)} offres, {autres.ao.get('note', 0)} AO | exclues de l'étape 2 : le prix ne suffit pas |
| Prix tous identiques | {autres.offres.get('prix_identiques', 0)} offres, {autres.ao.get('prix_identiques', 0)} AO | exclues de l'étape 2 : départage au tirage au sort |
| Redevance (le plus haut gagne) | {autres.offres.get('redevance', 0)} offres, {autres.ao.get('redevance', 0)} AO | exclues de l'étape 2 |
| Montant douteux | {int(jeu.montant_douteux.sum())} offres | gardées et signalées, à relire |
| Résultats définitifs sans PV | {lots[lots.source != 'pv'].id_ao.nunique()} appels d'offres | absents du jeu : perdants inconnus |

## 7. Montants à contrôler

Offres à plus de 20 % de la médiane de leur lot (lots de 3 candidats ou plus). Ce ne sont pas forcément des erreurs.

{tableau(extremes)}
"""


def lire(nom: str) -> pd.DataFrame:
    return pd.read_csv(TRAITES / nom, sep=";", encoding="utf-8-sig", dtype={"lot": str})


def lire_referentiel(nom: str) -> pd.DataFrame:
    """Fichier modifiable à la main : Excel peut l'enregistrer en UTF-8 ou en cp1252."""
    try:
        return pd.read_csv(REFERENTIELS / nom, sep=";", encoding="utf-8-sig", keep_default_na=False)
    except UnicodeDecodeError:
        return pd.read_csv(REFERENTIELS / nom, sep=";", encoding="cp1252", keep_default_na=False)


def main() -> None:
    lots, offres = lire("appels_offres_lots.csv"), lire("offres_soumissionnaires.csv")
    alias_table = lire_referentiel("alias_entreprises.csv")
    alias_table["valide"] = alias_table.valide.str.strip().str.lower()
    valides = alias_table[alias_table.valide == "oui"]
    alias = dict(zip(valides.nom_normalise, valides.nom_canonique))
    regions = lire_referentiel("regions.csv").set_index("lieu").region.to_dict()
    bruts = pd.read_csv(BONS, sep=None, engine="python", encoding="utf-8-sig")

    jeu = construire_jeu(lots, offres, alias, regions)
    bons = nettoyer_bons(bruts, alias)
    anomalies = controler(jeu, offres, regions)
    if (bons.attribue == 1).sum() != bons.montant_ttc_num.notna().sum():
        anomalies.append("bon de commande attribué sans montant lisible")
    if anomalies:
        raise SystemExit("Nettoyage arrêté :\n- " + "\n- ".join(anomalies))

    corr = table_correspondance(jeu, bons, alias)
    for table, nom in ((jeu, "jeu_propre"), (bons, "bons_commande_propres"), (corr, "correspondance_entreprises")):
        table.to_csv(TRAITES / f"{nom}.csv", sep=";", index=False, encoding="utf-8-sig")
    (RACINE / "reports" / "qualite_F2.md").write_text(
        rapport(jeu, lots, bons, len(bruts), corr, alias_table), encoding="utf-8")
    print(f"jeu_propre : {len(jeu)} offres, {int(jeu.utilisable_etape2.sum())} utilisables à l'étape 2")


if __name__ == "__main__":
    main()
