"""Données fictives (SYN_) : testent le code, aucune conclusion à en tirer."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import construire_tables as c
import lire_pv_html as h
from nettoyage import region_du_lieu


def table(titre, lignes, balise="caption"):
    corps = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in l) + "</tr>" for l in lignes)
    return f"<table><{balise}>{titre}</{balise}><tbody>{corps}</tbody></table>"


def page(retenus, infructueux="Néant"):
    evinces = "Liste des concurrents ou architectes évincés"
    return f"""<p>Référence : SYN-1 Objet : Achat SYN Date de mise en ligne : Ven 17 Avr 2026 12:31
    Date et heure limite de remise des plis : Jeu 30 Avr 2026 13:00 Modalités : x
    Acheteur public : X / Y - COMMUNE SYN Type d'annonce : Annonce Procédure : Appel d'offres ouvert simplifié Sur offre de prix
    Catégorie principale : Fournitures Lieu d'exécution : RABAT, SALE RABAT, SALE Estimation (en Dhs TTC) * : 100 000,50 Réservé</p>
    <p>Liste des concurrents ayant déposé un pli</p>{table("Entreprises participantes", [["SYN A"], ["SYN B"], ["SYN C"], ["SYN D"]], "thead")}
    <!--Debut Bloc Dossier Administratif -->{table(evinces, [["SYN A"]])}<!--Fin Bloc Dossier Administratif -->
    <!--Debut Bloc Dossier Technique -->{table(evinces, [["SYN B"]])}<!--Fin Bloc Dossier Technique -->
    {table("Montant des actes d'engagement", [["SYN C", "99 000,00", "98 000,00"], ["SYN D", "101 000,00", "101 000,00"]])}
    {table("Concurrents Retenus", [[r, "98 000,00"] for r in retenus])}
    <p>Déclaration Infructueux {infructueux} Date d'achèvement des travaux de la commission : 14/05/2026</p>"""


def test_lecture_complete(tmp_path):
    f = tmp_path / "SYN_1.html"
    f.write_text(page(["SYN C"]), encoding="utf-8")
    r = h.lire(f)
    assert [(o[1], o[2], o[3], o[4]) for o in r["offres"]] == [
        ("SYN A", "A", "", ""), ("SYN B", "T", "", ""), ("SYN C", "R", "99000.00", "98000.00"), ("SYN D", "N", "101000.00", "101000.00")]
    assert (r["estimation"], r["procedure"], r["categorie"], r["lieu"]) == ("100000.50", "AOOS", "fournitures", "Rabat / Sale")
    assert (r["publication"], r["limite"], r["achevement"]) == ("2026-04-17", "2026-04-30", "2026-05-14")


def test_sans_attributaire(tmp_path):
    f = tmp_path / "SYN_2.html"
    f.write_text(page([], "offres trop chères"), encoding="utf-8")
    assert h.lire(f)["infructueux"] == "1"
    f.write_text(page([]), encoding="utf-8")
    with pytest.raises(ValueError):  # ni gagnant ni infructueux : on ne devine pas
        h.lire(f)


def test_estimations(tmp_path):
    (tmp_path / "e.csv").write_text(
        "id_ao;reference;lot;estimation_dh;base_HT_ou_TTC;document_source;date_du_document;url_source;remarque\n"
        "SYN_1;r;unique;100.00;TTC;d;2026-01-01;u;texte ; avec ; séparateurs\nSYN_2;r;1;non trouvé;;;;;\nSYN_3;r;1;50;TTC;d;2026-03-01;u;\n",
        encoding="utf-8")
    e = c.lire_estimations(tmp_path)
    assert e.valeur.to_dict() == {"SYN_1#1": 100.0, "SYN_3#1": 50.0}
    lots = pd.DataFrame({"id_lot": ["SYN_1#1", "SYN_3#1"], "estimation_administration": [90.0, None],
                         "estimation_source": ["pv", ""], "date_ouverture": ["2026-02-01", "2026-02-01"]})
    assert c.ajouter_estimations(lots, e) == ["estimation publiée après l'ouverture : SYN_3#1"]
    assert lots.estimation_administration[0] == 90 and lots.estimation_source.tolist() == ["pv", "portail"]


def test_region():
    r = {"Rabat": "R1", "Sale": "R1", "Fes": "R2"}
    assert region_du_lieu("Rabat / Sale", r) == "R1" and region_du_lieu("Rabat / Fes", r) == "plusieurs régions"
    assert region_du_lieu(None, r) == region_du_lieu("Rabat / Inconnu", r) == "non_precise"


def test_plusieurs_lots(tmp_path):
    evinces = "Liste des concurrents ou architectes évincés"
    p = page(["SYN C"]).split("<p>Liste des concurrents")[0].replace("Estimation (en Dhs TTC) * : 100 000,50 Réservé", "Domaines d'activité : x")
    p += f"""<p>Liste des concurrents ayant déposé un pli Numéro lot</p>{table("Entreprises participantes", [["SYN A"], ["SYN B"], ["SYN C"]], "thead")}
    <!--Debut Bloc Dossier Administratif -->{table(evinces, [["SYN A", "1, 2"]])}<!--Fin Bloc Dossier Administratif -->
    {table("Montant des actes d'engagement", [["SYN B", "1", "10,00", "10,00"], ["SYN B", "2", "7,00", "7,00"], ["SYN C", "1", "9,00", "9,00"]])}
    {table("Concurrents Retenus", [["SYN C", "1", "9,00"], ["SYN B", "2", "7,00"]])}
    <p>Déclaration Infructueux infructueux pour le(s) lot(s) : 3 Date d'achèvement des travaux de la commission : 14/05/2026</p>"""
    f = tmp_path / "SYN_3.html"
    f.write_text(p, encoding="utf-8")
    r = h.lire(f, {"SYN_3.html": "lot 1 : 11.00 | lot 2 : 8.50 | lot 3 : 5.00"})
    assert [tuple(o[:4]) for o in r["offres"]] == [("1", "SYN A", "A", ""), ("2", "SYN A", "A", ""), ("1", "SYN B", "N", "10.00"),
                                                  ("2", "SYN B", "R", "7.00"), ("1", "SYN C", "R", "9.00")]
    assert (r["nb_lots"], r["infructueux"], r["estimation"]) == ("3", "3", "1:11.00 ; 2:8.50 ; 3:5.00")


def test_lieu():
    assert h.lieu_execution("MAROC, RABAT MAROC, RABAT") == "Rabat" and h.lieu_execution("A, B ... A, B, C") == "A / B / C"
