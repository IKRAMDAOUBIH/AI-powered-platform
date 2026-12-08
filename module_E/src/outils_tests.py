"""Fabrique de faux justificatifs (PDF texte et PDF scanné) pour tester l'OCR sans données réelles.

Usage :  python src/outils_tests.py data/exemples/justificatifs_demo
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def pdf_texte(lignes: list[str]) -> bytes:
    """PDF avec couche texte (lecture native)."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica", 14)
    y = 800
    for ligne in lignes:
        c.drawString(50, y, ligne)
        y -= 26
    c.save()
    return buf.getvalue()


def pdf_scan(lignes: list[str], dpi: int = 200) -> bytes:
    """PDF image sans couche texte : simule un document scanné (force l'OCR)."""
    src = pymupdf.open(stream=pdf_texte(lignes), filetype="pdf")
    pix = src[0].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    png = pix.tobytes("jpg", jpg_quality=60)
    out = pymupdf.open()
    page = out.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=png)
    return out.tobytes(deflate=True, garbage=3)


def generer_demo(dossier: Path) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "attestation_fiscale.pdf").write_bytes(pdf_texte([
        "ROYAUME DU MAROC - DIRECTION GENERALE DES IMPOTS",
        "ATTESTATION DE REGULARITE FISCALE",
        "Delivree le 15/10/2025 par le percepteur de Rabat",
        "La societe ATLAS BTP est en situation fiscale reguliere."]))                 # périmée au 22/10/2026
    (dossier / "attestation_cnss.pdf").write_bytes(pdf_scan([
        "CAISSE NATIONALE DE SECURITE SOCIALE",
        "ATTESTATION DE SITUATION REGULIERE",
        "Delivree le 02/09/2026",
        "La societe ATLAS BTP est a jour de ses cotisations."]))                      # scan, valide
    (dossier / "caution_provisoire.pdf").write_bytes(pdf_scan([
        "ATTIJARIWAFA BANK - ATTESTATION DE CAUTION PERSONNELLE ET SOLIDAIRE",
        "Appel d'offres N 008/2026",
        "Cautionnement provisoire : la somme de 217.800,00 DH",                        # 10 000 de moins que le DCE
        "Fait a Rabat le 05/10/2026"]))


if __name__ == "__main__":
    generer_demo(Path(sys.argv[1] if len(sys.argv) > 1 else "data/exemples/justificatifs_demo"))
    print("Justificatifs de démonstration générés.")
