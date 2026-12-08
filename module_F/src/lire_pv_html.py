"""F.1 - Lit les extraits de PV enregistrés en HTML depuis le portail (data/raw/pv_html).

Renvoie des fiches au même format que saisie_pv.txt. Aucun OCR : les textes et montants sont ceux de la page.
Un cas non prévu (rubrique inconnue, listes incohérentes) arrête la lecture au lieu d'être deviné.
Quand il y a plusieurs lots, la page ne donne pas les estimations : elles viennent de l'index relevé sur le portail.
"""
import csv
import html
import re
from pathlib import Path

MOIS = {m: i for i, m in enumerate("Jan Fév Mar Avr Mai Juin Juil Aoû Sep Oct Nov Déc".split(), 1)} | {
    "Jui": 6, "Jul": 7, "Août": 8, "Sept": 9, "Juillet": 7}
PROCEDURES = {"appel d'offres ouvert": "AOO", "appel d'offres ouvert simplifié": "AOOS",
              "appel d'offres ouvert international": "AOOI"}


# Article 43 du décret 2-22-431 : les études vont à la meilleure note, pas au prix.
ETUDES = re.compile(r"\b(études?|etudes?|conception architecturale|maîtrise d.?œuvre)\b", re.I)


def texte(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def montant(brut: str) -> str:
    """« 4 691 810,40 » -> « 4691810.40 » ; vide si ce n'est pas un montant."""
    chiffres = re.sub(r"\s", "", brut).replace(",", ".")
    return chiffres if re.fullmatch(r"\d+(\.\d+)?", chiffres) else ""


def date_fr(brut: str) -> str:
    m = re.search(r"(\d{1,2}) ([^\W\d]+)\.? (\d{4})", brut)
    if m:
        return f"{m[3]}-{MOIS[m[2]]:02d}-{int(m[1]):02d}"
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", brut)
    if not m:
        raise ValueError(f"date illisible : {brut}")
    return f"{m[3]}-{m[2]}-{m[1]}"


def tables(page: str, titre: str) -> list[list[str]]:
    """Lignes (hors en-têtes) des tables dont la légende, ou à défaut l'en-tête, commence par ce titre."""
    lignes = []
    for t in re.findall(r"<table\b.*?</table>", page, re.S | re.I):
        legende = re.search(r"<caption>(.*?)</caption>", t, re.S | re.I) or re.search(r"<thead>(.*?)</thead>", t, re.S | re.I)
        if legende and texte(legende[1]).startswith(titre):
            lignes += [[texte(c) for c in re.findall(r"<td\b.*?</td>", l, re.S | re.I)]
                       for l in re.findall(r"<tr\b.*?</tr>", t, re.S | re.I) if re.search(r"<td\b", l, re.I)]
    return lignes


def bloc(page: str, debut: str) -> str:
    m = re.search(rf"<!--\s*Debut Bloc {debut}.*?<!--\s*Fin Bloc {debut}", page, re.S | re.I)
    return m[0] if m else ""


def valeur(plat: str, libelle: str, suivant: str) -> str:
    m = re.search(re.escape(libelle) + r"[\s*:]*(.*?)\s*" + suivant, plat)
    if not m:
        raise ValueError(f"rubrique absente : {libelle}")
    return m[1].strip()


def lieu_execution(brut: str) -> str:
    """Le portail écrit la liste deux fois : en entier, ou coupée par « ... » puis en entier."""
    if " ... " in brut:
        brut = brut.split(" ... ", 1)[1]
    m = re.fullmatch(r"(.+?) \1", brut)
    lieux = [x.strip().title() for x in (m[1] if m else brut).split(",")]
    return " / ".join([x for x in lieux if x != "Maroc"] or lieux)


def par_lot(lignes: list[list[str]], plusieurs: bool) -> dict[tuple[str, str], list[str]]:
    """(entreprise, lot) -> autres colonnes. « 1, 2, 3 » compte pour trois lots."""
    r = {}
    for nom, *reste in lignes:
        for lot in (reste[0].split(",") if plusieurs else ["1"]):
            if (nom, lot.strip()) in r:
                raise ValueError(f"deux lignes pour {nom}, lot {lot}")
            r[nom, lot.strip()] = reste[1:] if plusieurs else reste
    return r


def lire(chemin: Path, estimations: dict[str, str] | None = None) -> dict:
    """estimations : fichier -> texte de l'index (« lot 1 : 100.00 | lot 2 : 50.00 »)."""
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", chemin.read_text(encoding="utf-8", errors="replace"), flags=re.S | re.I)
    plat = texte(page)
    plusieurs = "Numéro lot" in plat
    m = re.fullmatch(r"(.*?)[ |]*(sur offre de prix|au rabais.*)", valeur(plat, "Procédure :", "Catégorie principale").lower())
    if not m:
        raise ValueError("mode de passation illisible")
    procedure, prix_ou_rabais = m.groups()
    if procedure not in PROCEDURES:
        raise ValueError(f"procédure inconnue : {procedure}")

    evinces = "Liste des concurrents ou architectes évincés"
    admin, technique = (par_lot(tables(bloc(page, f"Dossier {b}"), evinces), plusieurs) for b in ("Administratif", "Technique"))
    admissibles = par_lot(tables(page, "Liste des concurrents ou architectes admissibles"), plusieurs)
    prix = {k: (montant(a), montant(b)) for k, (a, b) in par_lot(tables(page, "Montant des actes d'engagement"), plusieurs).items()}
    retenus = par_lot(tables(page, "Concurrents Retenus"), plusieurs)
    deposants = [l[0] for l in tables(page, "Entreprises participantes")]
    vus = list(dict.fromkeys([*admin, *admissibles, *technique, *prix, *retenus]))
    if (not deposants or {n for n, _ in vus} - set(deposants) or len({l for _, l in retenus}) < len(retenus)
            or set(retenus) - set(prix) or set(prix) & (set(admin) | set(technique))):
        raise ValueError("listes de concurrents incohérentes")
    inconnus = [(nom, "?" if plusieurs else "1") for nom in deposants if nom not in {n for n, _ in vus}]

    offres = []
    for nom, lot in sorted(vus + inconnus, key=lambda k: (deposants.index(k[0]), k[1])):
        k = (nom, lot)
        avant, apres = prix.get(k, ("", ""))
        statut = "R" if k in retenus else "A" if k in admin else "T" if k in technique else "N" if avant else "?"
        offres.append([lot, nom, statut, avant, apres, "", "", "", ""])

    if plusieurs:
        e = dict(re.findall(r"lot (\d+) : ([\d.]+)", (estimations or {}).get(chemin.name, "")))
        nb_lots = max(map(int, [*e, *(l for _, l in vus)]))
        estimation = " ; ".join(f"{l}:{v}" for l, v in e.items())
    else:
        nb_lots, estimation = 1, montant(valeur(plat, "Estimation (en Dhs TTC)", r"(?:@|Réservé)"))
    fin = plat[plat.index("Déclaration Infructueux"):].split("Date d'achèvement")[0]
    numeros = re.search(r"lot\(s\) : ([\d, ]+)", fin)
    infructueux = ([x.strip() for x in numeros[1].split(",") if x.strip()] if numeros else
                   [] if "Néant" in fin else [str(i) for i in range(1, nb_lots + 1)])
    if not plusieurs and bool(infructueux) == bool(retenus):
        raise ValueError("ni attributaire ni déclaration d'infructueux, ou les deux")
    montants = [v[0] for v in prix.values()]
    if prix_ou_rabais != "sur offre de prix" and len(set(montants)) > 1:
        raise ValueError("marché au rabais ou à majoration avec des prix différents : cas non prévu")

    objet = valeur(plat, "Objet :", "Date de mise en ligne")
    categorie = valeur(plat, "Catégorie principale :", "Lieu d'exécution").lower()
    return {"fichier": chemin.stem, "offres": offres, "doutes": [], "source": "pv", "dossier": "pv_html",
            "reference": valeur(plat, "Référence :", "Objet :"), "objet": objet,
            "acheteur": valeur(plat, "Acheteur public :", "Type d'annonce").split(" - ", 1)[-1],
            "procedure": PROCEDURES[procedure], "base": "TTC", "categorie": categorie, "nb_lots": str(nb_lots),
            "lieu": lieu_execution(valeur(plat, "Lieu d'exécution :", r"(?:Estimation \(en|Domaines d'activité)")),
            "publication": date_fr(valeur(plat, "Date de mise en ligne :", "Date et heure")),
            "limite": date_fr(valeur(plat, "limite de remise des plis :", "Modalités")),
            "achevement": date_fr(plat[plat.index("Date d'achèvement des travaux"):]),
            "estimation": estimation, "infructueux": ",".join(infructueux),
            "classement": "note" if categorie == "services" and ETUDES.search(objet) else
                          "prix" if prix_ou_rabais == "sur offre de prix" else "prix_identiques",
            "critere": " / ".join(dict.fromkeys(l[-1] for l in tables(page, "Justification du choix")))}


def lire_index(chemin: Path) -> dict[str, str]:
    if not chemin.exists():
        return {}
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        return {l["fichier"]: l["estimation_dh"] for l in csv.DictReader(f, delimiter=";")}


def lire_dossier(dossier: Path) -> list[dict]:
    fiches, estimations = [], lire_index(dossier.parent / "index_PV_lot3_html.csv")
    for chemin in sorted(dossier.glob("*.html")):
        try:
            fiches.append(lire(chemin, estimations))
        except (ValueError, KeyError, IndexError) as e:
            raise SystemExit(f"{chemin.name} : {e}")
    return fiches


if __name__ == "__main__":
    for f in lire_dossier(Path(__file__).resolve().parent.parent / "data" / "raw" / "pv_html"):
        print({k: v for k, v in f.items() if k != "offres"})
        for o in f["offres"]:
            print("   ", o[1:5])
