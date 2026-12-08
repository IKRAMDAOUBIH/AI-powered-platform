"""E.3 — Lecture des justificatifs : texte natif (PyMuPDF), sinon OCR Tesseract.

Prérequis système : Tesseract 5 avec les langues fra et ara.
"""
from __future__ import annotations

import io
import shutil
from pathlib import Path

import pymupdf  # PyMuPDF
import pytesseract
from PIL import Image

SEUIL_TEXTE_NATIF = 30   # moins de 30 caractères sur une page -> page scannée -> OCR
DPI_OCR = 300
EXT_IMAGES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


def tesseract_disponible() -> bool:
    return shutil.which("tesseract") is not None


def _langues() -> str:
    """fra+ara si les deux sont installées, sinon ce qui est disponible."""
    try:
        dispo = set(pytesseract.get_languages())
    except Exception:
        return "fra"
    choisies = [l for l in ("fra", "ara") if l in dispo]
    return "+".join(choisies) or "eng"


def _ocr_image(img: Image.Image) -> str:
    return pytesseract.image_to_string(img.convert("L"), lang=_langues())


def lire_pdf(contenu: bytes) -> tuple[str, str]:
    """Renvoie (texte, méthode) ; méthode = 'natif', 'ocr' ou 'mixte'."""
    morceaux, methodes = [], set()
    with pymupdf.open(stream=contenu, filetype="pdf") as doc:
        for page in doc:
            texte = page.get_text()
            if len(texte.strip()) >= SEUIL_TEXTE_NATIF:
                methodes.add("natif")
            elif not tesseract_disponible():
                if not texte.strip():
                    raise RuntimeError("Tesseract introuvable : installez-le pour lire les scans")
                methodes.add("natif")          # page presque vide : on garde le peu de texte natif
            else:
                pix = page.get_pixmap(dpi=DPI_OCR)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                texte = _ocr_image(img)
                methodes.add("ocr")
            morceaux.append(texte)
    methode = "mixte" if len(methodes) > 1 else (methodes.pop() if methodes else "natif")
    return "\n".join(morceaux), methode


def lire_document(contenu: bytes, nom_fichier: str) -> tuple[str, str]:
    """PDF ou image -> (texte, méthode)."""
    ext = Path(nom_fichier).suffix.lower()
    if ext == ".pdf":
        return lire_pdf(contenu)
    if ext in EXT_IMAGES:
        if not tesseract_disponible():
            raise RuntimeError("Tesseract introuvable : installez-le pour lire les images")
        return _ocr_image(Image.open(io.BytesIO(contenu))), "ocr"
    raise ValueError(f"Format non géré : {ext} (PDF, PNG, JPG, TIFF)")
