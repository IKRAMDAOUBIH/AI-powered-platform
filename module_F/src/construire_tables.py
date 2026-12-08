"""F.1 - Construit les deux tables à partir des saisies (saisie_pv.txt, saisie_pv_lot2.txt), des PV en HTML
(data/raw/pv_html) et des estimations relevées sur le portail (data/raw/estimations).

Usage : python src/construire_tables.py
Écrit dans data/processed/ :
  - appels_offres_lots.csv       une ligne par lot
  - offres_soumissionnaires.csv  une ligne par soumissionnaire et par lot
  - a_verifier.csv               liste de relecture ; les colonnes verifie, montant_corrige et
                                 commentaire remplies à la main sont conservées et appliquées
                                 à chaque relance (sauf si le fichier est ouvert dans Excel).
"""
import csv
import re
from pathlib import Path

import pandas as pd

from lire_pv_html import lire_dossier

RACINE = Path(__file__).resolve().parent.parent
TRAITES = RACINE / "data" / "processed"
BRUT = RACINE / "data" / "raw"

STATUTS = {
    "R": "retenu", "N": "admis_non_retenu", "A": "ecarte_admin",
    "T": "ecarte_technique", "F": "ecarte_financier", "?": "non_precise",
}
ECARTES = ("ecarte_admin", "ecarte_technique", "ecarte_financier")
CLE = ["id_lot", "entreprise"]
SAISIE_HUMAINE = ["verifie", "montant_corrige", "commentaire"]
SAISIES = {"lot1": "saisie_pv.txt", "lot2": "saisie_pv_lot2.txt"}
DOUBLONS = {"SERV_13_4DR6-2026": "SERV_12_4DR6-2026"}  # même PV publié deux fois sur le portail


def lire_saisie(chemin: Path) -> list[dict]:
    fiches: list[dict] = []
    for numero, brute in enumerate(chemin.read_text(encoding="utf-8").splitlines(), 1):
        ligne = brute.strip()
        if not ligne or ligne.startswith("#"):
            continue
        if ligne.startswith("@"):
            fiches.append({"fichier": ligne[1:].strip(), "offres": [], "doutes": []})
            continue
        cle = re.match(r"([a-z_]+)\s*=\s*(.*)$", ligne)
        if cle and cle.group(1) == "doute":
            lot, entreprise, texte = (x.strip() for x in cle.group(2).split("|", 2))
            fiches[-1]["doutes"].append((lot, entreprise, texte))
        elif cle:
            fiches[-1][cle.group(1)] = cle.group(2).strip()
        else:
            morceaux = [x.strip() for x in ligne.split("|")]
            if len(morceaux) < 3 or morceaux[2] not in STATUTS:
                raise ValueError(f"ligne {numero} illisible : {ligne}")
            fiches[-1]["offres"].append(morceaux + [""] * (9 - len(morceaux)))
    return fiches


def nombre(texte: str) -> float | None:
    return float(texte) if texte else None


def valeurs_par_lot(texte: str, nb_lots: int) -> dict[str, float]:
    """« 1500.00 » vaut pour tous les lots ; « 1:1500.00 ; 2:900.00 » donne une valeur par lot."""
    if not texte:
        return {}
    if ":" not in texte:
        return {str(i): float(texte) for i in range(1, nb_lots + 1)}
    return {lot.strip(): float(v) for lot, v in (x.split(":") for x in texte.split(";"))}


def deduire_estimation(prix_reference: float, offres: list[dict]) -> float | None:
    """Prix de référence = (estimation + moyenne des offres admises) / 2, donc estimation = 2 P - moyenne.
    Formule retrouvée dans les PV qui publient l'estimation et le prix de référence."""
    prix = [o["montant_apres"] if o["montant_apres"] is not None else o["montant_avant"]
            for o in offres if o["statut"] in ("retenu", "admis_non_retenu")]
    if not prix or None in prix:
        return None
    return round(2 * prix_reference - sum(prix) / len(prix), 2)


def fichier_source(fiche: dict) -> Path | None:
    """Les PV sont en PDF, sauf quelques-uns fournis en Word."""
    dossier = BRUT / fiche.get("dossier", fiche.get("source", "pv"))
    return next((dossier / (fiche["fichier"] + ext) for ext in (".pdf", ".docx", ".doc", ".html")
                 if (dossier / (fiche["fichier"] + ext)).exists()), None)


def liste_lots(texte: str) -> list[str]:
    return [x.strip() for x in texte.split(",")] if texte else []


def offres_de(fiche: dict) -> list[dict]:
    lignes = []
    for lots, entreprise, statut, avant, apres, min_avant, min_apres, annexe, motif in fiche["offres"]:
        for lot in liste_lots(lots):
            doutes = [t for (l, e, t) in fiche["doutes"] if l == lot and e == entreprise]
            lignes.append({
                "id_lot": f"{fiche['fichier']}#{lot}", "id_ao": fiche["fichier"], "lot": lot,
                "entreprise": entreprise,
                "montant_avant": nombre(avant),
                "montant_apres": nombre(avant if apres == "=" else apres),
                "montant_min_avant": nombre(min_avant),
                "montant_min_apres": nombre(min_avant if min_apres == "=" else min_apres),
                "montant_annexe": nombre(annexe),
                "base": fiche.get("base", ""),
                "statut": STATUTS[statut], "motif": motif, "gagnant": int(statut == "R"),
                "doute": " ; ".join(doutes),
            })
    return lignes


def lots_de(fiche: dict, offres: list[dict]) -> list[dict]:
    nb_lots = int(fiche.get("nb_lots", 1))
    infructueux, annules = liste_lots(fiche.get("infructueux", "")), liste_lots(fiche.get("annule", ""))
    lots_inconnus = [o for o in offres if o["lot"] == "?"]
    source = fiche.get("source", "pv")
    document = fichier_source(fiche)
    estimations, references, deduites = (valeurs_par_lot(fiche.get(c, ""), nb_lots)
                                         for c in ("estimation", "prix_reference", "estimation_deduite"))
    lignes = []
    for lot in map(str, range(1, nb_lots + 1)):
        du_lot = [o for o in offres if o["lot"] == lot]
        gagnants = [o for o in du_lot if o["gagnant"]]
        statut = ("annule" if lot in annules else "infructueux" if lot in infructueux
                  else "attribue" if gagnants or fiche.get("attributaire") else "non_precise")
        gagnant = gagnants[0] if gagnants else {}
        montant = gagnant.get("montant_apres")
        if montant is None:
            montant = gagnant.get("montant_avant")
        if fiche.get("montant_retenu"):
            montant = float(fiche["montant_retenu"])
        sans_concurrents = source != "pv"
        doutes = [t for (l, e, t) in fiche["doutes"] if not e and l in ("", lot)]
        deduite = deduites.get(lot)
        if deduite is None and lot in references and lot not in estimations:
            deduite = deduire_estimation(references[lot], du_lot)
        lignes.append({
            "id_lot": f"{fiche['fichier']}#{lot}", "id_ao": fiche["fichier"],
            "reference": fiche["reference"], "acheteur": fiche["acheteur"], "objet": fiche["objet"],
            "procedure": fiche.get("procedure", ""), "categorie": fiche["categorie"],
            "lieu": fiche.get("lieu", ""), "lot": lot, "nb_lots": nb_lots,
            "date_publication": fiche.get("publication", ""),
            "date_limite_remise": fiche.get("limite", ""),
            "date_ouverture": fiche.get("ouverture", ""),
            "date_achevement": fiche.get("achevement", ""),
            "nb_deposants": None if sans_concurrents else len(du_lot),
            "nb_ecartes": None if sans_concurrents else sum(o["statut"] in ECARTES for o in du_lot),
            "nb_admis": None if sans_concurrents else
                sum(o["statut"] in ("retenu", "admis_non_retenu") for o in du_lot),
            "nb_avec_prix": None if sans_concurrents else
                sum(o["montant_avant"] is not None for o in du_lot),
            # 1 si des concurrents de l'AO visent des lots inconnus : nb_deposants est alors un minimum
            "nb_deposants_minimum": int(bool(lots_inconnus)),
            "statut": statut, "attributaire": gagnant.get("entreprise", fiche.get("attributaire", "")),
            "montant_retenu": montant,
            "base_montant_retenu": fiche.get("base_retenu", fiche.get("base", "")) if montant is not None else "",
            "type_montant": fiche.get("type_montant", "total"),
            "estimation_administration": estimations.get(lot),
            "estimation_source": "pv" if lot in estimations else "",
            "estimation_deduite": deduite,
            "prix_reference": references.get(lot),
            "classement": fiche.get("classement", "prix"),
            "critere_attribution": fiche.get("critere", ""),
            "motif_statut": fiche.get("motif_infructueux", "") if statut == "infructueux" else "",
            "source": source, "collecte": fiche.get("collecte", ""),
            "fichier_source": document.relative_to(RACINE).as_posix() if document else
                f"data/raw/{source}/{fiche['fichier']}.pdf",
            "doute": " ; ".join(doutes),
        })
    return lignes


def lire_estimations(dossier: Path) -> pd.DataFrame:
    """Estimations (TTC) relevées sur les fiches du portail. La dernière colonne peut contenir des « ; »."""
    lignes = []
    for chemin in sorted(dossier.glob("*.csv")):
        entete, *reste = [l.split(";", 8) for l in chemin.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
        lignes += [dict(zip(entete, l)) for l in reste]
    t = pd.DataFrame(lignes)
    t["valeur"] = pd.to_numeric(t.estimation_dh, errors="coerce")  # « non trouvé » -> vide
    t["id_lot"] = t.id_ao + "#" + t.lot.replace("unique", "1")
    t = t.dropna(subset=["valeur"])
    if t.id_lot.duplicated().any() or (t.base_HT_ou_TTC != "TTC").any():
        raise SystemExit("estimations : lot en double ou base autre que TTC")
    return t.set_index("id_lot")


def ajouter_estimations(lots: pd.DataFrame, estimations: pd.DataFrame) -> list[str]:
    """Complète sans jamais remplacer une estimation écrite dans le PV. Renvoie les anomalies."""
    pb = [f"estimation pour un lot inconnu : {i}" for i in estimations.index.difference(lots.id_lot)]
    manque = lots.estimation_administration.isna() & lots.id_lot.isin(estimations.index)
    e = estimations.reindex(lots.id_lot[manque])
    tardives = e.date_du_document.to_numpy() > lots.date_ouverture[manque].replace("", "9999").to_numpy()
    pb += [f"estimation publiée après l'ouverture : {i}" for i in e.index[tardives]]
    lots.loc[manque, "estimation_administration"] = e.valeur.to_numpy()
    lots.loc[manque, "estimation_source"] = "portail"
    return pb


def controler(fiches: list[dict], lots: pd.DataFrame, offres: pd.DataFrame) -> list[str]:
    """Contrôles internes : renvoie la liste des anomalies (vide si tout est cohérent)."""
    pb = []
    if lots.id_lot.duplicated().any():
        pb.append("id_lot en double")
    doubles = offres[offres.duplicated(CLE, keep=False)]
    pb += [f"offre en double : {r.id_lot} {r.entreprise}" for r in doubles.itertuples()]
    inconnus = set(offres[offres.lot != "?"].id_lot) - set(lots.id_lot)
    pb += [f"lot hors de nb_lots : {x}" for x in sorted(inconnus)]
    gagnants = offres.groupby("id_lot").gagnant.sum()
    par_note = set(lots[lots.classement == "note"].id_lot)  # certains jurys ne publient que des notes
    pb += [f"plusieurs gagnants : {x}" for x in gagnants[gagnants > 1].index]
    for r in lots.itertuples():
        if r.statut != "attribue" and r.attributaire:
            pb.append(f"lot {r.statut} avec un attributaire : {r.id_lot}")
    for r in offres.itertuples():
        if r.gagnant and pd.isna(r.montant_avant) and r.id_lot not in par_note:
            pb.append(f"gagnant sans prix : {r.id_lot}")
        if pd.notna(r.montant_min_avant) and r.montant_min_avant > r.montant_avant:
            pb.append(f"minimum > maximum : {r.id_lot} {r.entreprise}")
    for f in fiches:
        if fichier_source(f) is None:
            pb.append(f"document source introuvable : {f['fichier']}")
        cibles = {(o[1], l) for o in f["offres"] for l in liste_lots(o[0])}
        pb += [f"doute sans offre : {f['fichier']} {d}" for d in f["doutes"] if d[1] and (d[1], d[0]) not in cibles]
    saisis = {f["fichier"] for f in fiches if f.get("source", "pv") == "pv"} | set(DOUBLONS)
    pb += [f"PV non saisi : {p.stem}" for p in sorted((BRUT / "pv").iterdir())
           if p.suffix in (".pdf", ".docx", ".doc") and p.stem not in saisis]
    return pb


def montants_absents_de_l_ocr(fiche: str, montant: float | None) -> bool:
    """Vrai si le montant saisi n'apparaît pas dans le texte OCR : à relire en priorité."""
    if montant is None or pd.isna(montant):
        return False
    if not (TRAITES / "texte_pv" / f"{fiche}.txt").exists():  # PV en HTML : pas d'OCR
        return False
    texte = (TRAITES / "texte_pv" / f"{fiche}.txt").read_text(encoding="utf-8")
    chiffres = re.sub(r"[ .,  ]", "", texte)
    return f"{montant:.2f}".replace(".", "") not in chiffres


def lire_relecture(chemin: Path) -> pd.DataFrame:
    if not chemin.exists():
        return pd.DataFrame(columns=CLE + SAISIE_HUMAINE)
    # Excel peut réenregistrer en cp1252 : on accepte les deux encodages.
    for encodage in ("utf-8-sig", "cp1252"):
        try:
            ancien = pd.read_csv(chemin, sep=";", dtype=str, encoding=encodage, keep_default_na=False)
            return ancien[CLE + SAISIE_HUMAINE]
        except UnicodeDecodeError:
            continue
    raise ValueError(f"encodage illisible : {chemin}")


def construire_relecture(lots: pd.DataFrame, offres: pd.DataFrame, ancien: pd.DataFrame) -> pd.DataFrame:
    lignes = []
    documents = lots.drop_duplicates("id_ao").set_index("id_ao").fichier_source
    for o in offres.itertuples():
        if documents[o.id_ao].endswith(".html"):
            continue  # texte du portail, pas une lecture de scan
        raisons = [o.doute] if o.doute else []
        if montants_absents_de_l_ocr(o.id_ao, o.montant_avant):
            raisons.append("montant lu sur l'image mais non retrouvé par l'OCR")
        lignes.append([o.id_lot, o.entreprise, "haute" if raisons else "normale", o.statut,
                       o.montant_avant, o.montant_apres, " ; ".join(raisons), documents[o.id_ao]])
    vus = set()
    for l in lots[lots.doute != ""].itertuples():
        # un doute général n'est listé qu'une fois par appel d'offres
        nouveaux = [d for d in l.doute.split(" ; ") if (l.id_ao, d) not in vus]
        vus.update((l.id_ao, d) for d in nouveaux)
        if nouveaux:
            lignes.append([l.id_lot, "(appel d'offres)", "haute", l.statut, None, None,
                           " ; ".join(nouveaux), l.fichier_source])
    table = pd.DataFrame(lignes, columns=CLE + ["priorite", "statut", "montant_avant", "montant_apres",
                                                "raison", "fichier_source"])
    table = table.merge(ancien, on=CLE, how="left")
    table[SAISIE_HUMAINE] = table[SAISIE_HUMAINE].fillna("")
    return table.sort_values(["priorite", "id_lot"], kind="stable")


def appliquer_relecture(lots: pd.DataFrame, offres: pd.DataFrame, relecture: pd.DataFrame) -> None:
    """verifie = oui, ou un montant_corrige, lève a_verifier ; montant_corrige remplace le montant
    après rectification."""
    html = set(lots[lots.fichier_source.str.endswith(".html")].id_ao)
    offres["a_verifier"], lots["a_verifier"] = (~offres.id_ao.isin(html)).astype(int), 1
    relu = (relecture.verifie.str.strip().str.lower().isin(("oui", "o", "1", "x"))
            | (relecture.montant_corrige.str.strip() != ""))
    for r in relecture[relu].itertuples():
        cible = (offres.id_lot == r.id_lot) & (offres.entreprise == r.entreprise)
        offres.loc[cible, "a_verifier"] = 0
        if r.montant_corrige.strip():
            valeur = float(re.sub(r"[   ]", "", r.montant_corrige).replace(",", "."))
            offres.loc[cible, "montant_apres"] = valeur
            if offres.loc[cible, "gagnant"].any():
                lots.loc[lots.id_lot == r.id_lot, "montant_retenu"] = valeur
    reste = relecture[~relu]
    avec_offres = lots.id_lot.isin(offres.id_lot)
    lots.loc[avec_offres & ~lots.id_lot.isin(reste.id_lot), "a_verifier"] = 0


def main() -> None:
    fiches = []
    for collecte, nom in SAISIES.items():
        fiches += [f | {"collecte": collecte} for f in lire_saisie(TRAITES / nom)]
    connues = {f["reference"] for f in fiches}
    for f in lire_dossier(BRUT / "pv_html"):
        if f["reference"] in connues:
            print("référence déjà présente, à vérifier :", f["fichier"], f["reference"])
        fiches.append(f | {"collecte": "lot3"})
    toutes_offres, tous_lots = [], []
    for fiche in fiches:
        offres = offres_de(fiche)
        toutes_offres += offres
        tous_lots += lots_de(fiche, offres)
    lots, offres = pd.DataFrame(tous_lots), pd.DataFrame(toutes_offres)

    anomalies = controler(fiches, lots, offres) + ajouter_estimations(lots, lire_estimations(BRUT / "estimations"))
    if anomalies:
        raise SystemExit("Saisie incohérente :\n- " + "\n- ".join(anomalies))

    chemin = TRAITES / "a_verifier.csv"
    relecture = construire_relecture(lots, offres, lire_relecture(chemin))
    appliquer_relecture(lots, offres, relecture)
    for colonne in ("nb_deposants", "nb_ecartes", "nb_admis", "nb_avec_prix"):
        lots[colonne] = lots[colonne].astype("Int64")

    for table, nom in ((lots, "appels_offres_lots"), (offres, "offres_soumissionnaires"), (relecture, "a_verifier")):
        table.to_csv(TRAITES / f"{nom}.csv", sep=";", index=False, encoding="utf-8-sig",
                     quoting=csv.QUOTE_MINIMAL)
    print(f"{lots.id_ao.nunique()} appels d'offres, {len(lots)} lots, {len(offres)} offres")
    print(f"à relire : {len(relecture)} lignes, dont {(relecture.priorite == 'haute').sum()} en priorité haute")


if __name__ == "__main__":
    main()
