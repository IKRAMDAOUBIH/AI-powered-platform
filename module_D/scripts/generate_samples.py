"""Générateur des jeux de données de test pour le Module D (CSV, XLSX, PDF)."""

from __future__ import annotations

import csv
from pathlib import Path
from fpdf import FPDF
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


SAMPLES_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"

SAMPLE_ROWS = [
    # numero_prix, lot, categorie, designation, unite, quantite, prix_unitaire_ht
    ("1.1", "Lot 1 - Gros Oeuvre", "Génie civil", "Terrassement en déblais terrain ordinaire", "m3", 120.0, 82.0),
    ("1.2", "Lot 1 - Gros Oeuvre", "Génie civil", "Béton armé B25 pour fondations et semelles", "m3", 45.0, 1280.0),
    ("1.3", "Lot 1 - Gros Oeuvre", "Génie civil", "Acier haute adhérence FeE500 pour ferraillage", "kg", 3500.0, 14.0),
    ("1.4", "Lot 1 - Gros Oeuvre", "Génie civil", "Maçonnerie en agglos creux épaisseur 20 cm", "m2", 210.0, 140.0),
    ("2.1", "Lot 2 - Équipement IT", "Informatique", "Poste de travail complet i7 16Go RAM SSD 512Go", "U", 15.0, 8400.0),
    ("2.2", "Lot 2 - Équipement IT", "Informatique", "Câblage réseau Catégorie 6A fourni et posé", "ml", 400.0, 34.0),
    ("3.1", "Lot 3 - Services", "Services", "Formation et accompagnement des utilisateurs", "jour", 8.0, 2750.0),
]


def generate_csv(path: Path) -> None:
    """Crée un fichier BPU d'exemple au format CSV (séparateur point-virgule)."""
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(
            ["N° Prix", "Lot", "Catégorie", "Désignation", "Unité", "Quantité", "Prix Unitaire HT"]
        )
        for row in SAMPLE_ROWS:
            writer.writerow(row)


def generate_bpu_xlsx(path: Path) -> None:
    """Crée un fichier BPU d'exemple au format Excel (.xlsx)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "BPU"

    headers = ["N° Prix", "Lot", "Catégorie", "Désignation", "Unité", "Quantité", "Prix Unitaire HT"]
    ws.append(headers)
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font

    for row in SAMPLE_ROWS:
        ws.append(list(row))

    wb.save(path)


def generate_dqe_xlsx(path: Path) -> None:
    """Crée un fichier Détail Quantitatif Estimatif (DQE) avec colonne Montant HT."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Detail_Estimatif"

    headers = [
        "N° Prix",
        "Lot",
        "Catégorie",
        "Désignation",
        "Unité",
        "Quantité",
        "Prix Unitaire HT",
        "Montant HT",
    ]
    ws.append(headers)
    for row in SAMPLE_ROWS:
        qty = row[5]
        pu = row[6]
        ws.append([*row, round(qty * pu, 2)])

    wb.save(path)


def generate_bpu_pdf(path: Path) -> None:
    """Crée un document PDF contenant un tableau BPU lisible par pdfplumber."""
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 10, "Bordereau des Prix Unitaires (BPU) - Exemple", ln=True)
    pdf.ln(3)

    col_widths = [20, 42, 115, 18, 25, 35, 35]
    headers = ["N° Prix", "Lot", "Designation", "Unite", "Quantite", "PU HT", "Montant HT"]

    pdf.set_font("Helvetica", "B", 9)
    for w, h in zip(col_widths, headers):
        pdf.cell(w, 8, h, border=1)
    pdf.ln()

    pdf.set_font("Helvetica", "", 8)
    for num, lot, _cat, desig, unite, qty, pu in SAMPLE_ROWS:
        montant = round(qty * pu, 2)
        # Remplacer les caractères non-latin1 éventuels pour Helvetica standard
        clean_lot = lot.encode("latin-1", "replace").decode("latin-1")
        clean_des = desig.encode("latin-1", "replace").decode("latin-1")
        vals = [num, clean_lot, clean_des, unite, f"{qty:.2f}", f"{pu:.2f}", f"{montant:.2f}"]
        for w, v in zip(col_widths, vals):
            pdf.cell(w, 7, v, border=1)
        pdf.ln()

    pdf.output(str(path))


def main() -> None:
    """Génère tous les fichiers d'exemple dans data/samples."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    generate_csv(SAMPLES_DIR / "bpu_exemple.csv")
    generate_bpu_xlsx(SAMPLES_DIR / "bpu_exemple.xlsx")
    generate_dqe_xlsx(SAMPLES_DIR / "detail_estimatif_exemple.xlsx")
    generate_bpu_pdf(SAMPLES_DIR / "bpu_exemple.pdf")
    print(f"Jeux de données générés dans : {SAMPLES_DIR}")


if __name__ == "__main__":
    main()
