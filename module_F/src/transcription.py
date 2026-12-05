"""F.1 - Extrait le texte brut des PV : texte natif du PDF, sinon OCR français.

Usage : python src/transcription.py
Lit data/raw/pv/ et data/raw/resultats_definitifs/, écrit data/processed/texte_pv/ et
texte_resultats/ (un .txt par PDF) ainsi que suivi_transcription.csv.
Les PV reçus en ZIP, TIF, DOCX ou DOC sont d'abord convertis en PDF ou en texte à côté de l'original.
Un PV déjà transcrit est sauté ; supprimer son .txt pour le refaire.
Les fichiers d'origine ne sont jamais modifiés. Un texte issu d'OCR est marqué a_verifier=1.
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

import pymupdf

RACINE = Path(__file__).resolve().parent.parent
PV = RACINE / "data" / "raw" / "pv"
RESULTATS = RACINE / "data" / "raw" / "resultats_definitifs"
TRAITES = RACINE / "data" / "processed"
TESSDATA = RACINE / "tessdata"
MIN_CARACTERES = 50  # en dessous, la page est considérée comme un scan
DPI = 300
COTE_MAX = 4500  # pixels : évite de saturer la mémoire avec une page géante
MOTS_PV = ("appel", "offres", "concurrent", "montant", "engagement", "commission", "lot", "date")
SCORE_MIN = 3


def trouver_tesseract() -> str:
    chemin = shutil.which("tesseract") or r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if not os.path.exists(chemin):
        raise FileNotFoundError("Tesseract introuvable : voir README.md")
    return chemin


def ocr_page(page: pymupdf.Page, rotation: int = 0) -> str:
    with tempfile.TemporaryDirectory() as dossier:
        image = Path(dossier) / "page.png"
        zoom = min(DPI / 72, COTE_MAX / max(page.rect.width, page.rect.height))
        matrice = pymupdf.Matrix(zoom, zoom).prerotate(rotation)
        page.get_pixmap(matrix=matrice).save(image)
        resultat = subprocess.run(
            [trouver_tesseract(), str(image), "stdout", "--tessdata-dir", str(TESSDATA),
             "-l", "fra", "--psm", "4"],
            capture_output=True, encoding="utf-8", check=True, env=os.environ | {"OMP_THREAD_LIMIT": "1"},
        )
    return resultat.stdout


def score_lisibilite(texte: str) -> int:
    """Nombre de mots courants d'un PV reconnus : sert à détecter une page tournée."""
    bas = texte.lower()
    return sum(bas.count(mot) for mot in MOTS_PV)


def ocr_redresse(page: pymupdf.Page) -> tuple[str, int]:
    """OCR de la page ; si elle est illisible, essaie les trois autres orientations."""
    meilleur, rotation = ocr_page(page), 0
    if score_lisibilite(meilleur) < SCORE_MIN:
        for angle in (90, 180, 270):
            texte = ocr_page(page, angle)
            if score_lisibilite(texte) > score_lisibilite(meilleur):
                meilleur, rotation = texte, angle
    return meilleur, rotation

def transcrire(pdf: Path) -> tuple[str, str]:
    """Renvoie (texte, méthode) ; méthode = 'texte', 'ocr' ou 'mixte'."""
    pages, methodes = [], set()
    with pymupdf.open(pdf) as doc:
        for numero, page in enumerate(doc, 1):
            texte = page.get_text()
            methode = "texte"
            if len(texte.strip()) < MIN_CARACTERES:
                (texte, rotation), methode = ocr_redresse(page), "ocr"
                if rotation:
                    print(f"  {pdf.name} page {numero} : redressée de {rotation} degrés")
            methodes.add(methode)
            pages.append(f"=== PAGE {numero} ({methode}) ===\n{texte.strip()}\n")
    return "\n".join(pages), methodes.pop() if len(methodes) == 1 else "mixte"


def convertir(original: Path) -> None:
    """ZIP contenant un seul PDF, ou image TIF : crée le PDF de même nom."""
    pdf = original.with_suffix(".pdf")
    if pdf.exists():
        return
    if original.suffix.lower() == ".zip":
        with zipfile.ZipFile(original) as archive:
            contenu = [n for n in archive.namelist() if n.lower().endswith(".pdf")]
            if len(contenu) != 1:
                raise ValueError(f"{original.name} : {len(contenu)} PDF dans l'archive, un seul attendu")
            pdf.write_bytes(archive.read(contenu[0]))
    else:
        with pymupdf.open(original) as image:
            pdf.write_bytes(image.convert_to_pdf())


def texte_word(original: Path) -> str:
    """Texte d'un DOCX (une ligne par paragraphe, cellules séparées par « | ») ou, à défaut, d'un vieux DOC."""
    if original.suffix.lower() == ".docx":
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        corps = ElementTree.fromstring(zipfile.ZipFile(original).read("word/document.xml")).find(f"{w}body")

        def texte(element) -> str:
            return "".join(t.text or "" for t in element.iter(f"{w}t"))

        lignes = []
        for bloc in corps:
            if bloc.tag == f"{w}tbl":
                lignes += [" | ".join(texte(c) for c in rang.iter(f"{w}tc")) for rang in bloc.iter(f"{w}tr")]
            else:
                lignes.append(texte(bloc))
        return "\n".join(lignes)
    brut = original.read_bytes()
    candidats = [brut.decode("cp1252", "ignore"), brut.decode("utf-16-le", "ignore")]
    motif = re.compile(r"[\w\s.,;:'’()/°|%\-\x07]{25,}")
    return max(("\n".join(m.strip() for m in motif.findall(c)).replace("\x07", " | ") for c in candidats),
               key=score_lisibilite)


def traiter(tache: tuple[Path, Path]) -> list:
    fichier, sortie = tache
    try:
        if fichier.suffix.lower() == ".pdf":
            texte, methode = transcrire(fichier)
        else:
            texte, methode = texte_word(fichier), "word"
        (sortie / f"{fichier.stem}.txt").write_text(texte, encoding="utf-8")
        return [fichier.parent.name, fichier.name, methode, len(texte), int(methode not in ("texte", "word")), ""]
    except Exception as erreur:  # un fichier illisible ne doit pas arrêter le lot
        return [fichier.parent.name, fichier.name, "echec", 0, 1, str(erreur)]


def main(processus: int) -> None:
    suivi = TRAITES / "suivi_transcription.csv"
    lignes, taches = {}, []
    if suivi.exists():
        with open(suivi, encoding="utf-8-sig") as f:
            lignes = {(r[0], r[1]): r for r in list(csv.reader(f, delimiter=";"))[1:]}
    for source, nom_sortie in ((PV, "texte_pv"), (RESULTATS, "texte_resultats")):
        sortie = TRAITES / nom_sortie
        sortie.mkdir(parents=True, exist_ok=True)
        for original in sorted([*source.glob("*.zip"), *source.glob("*.tif")]):
            convertir(original)
        fichiers = sorted([*source.glob("*.pdf"), *source.glob("*.docx"), *source.glob("*.doc")])
        taches += [(f, sortie) for f in fichiers if not (sortie / f"{f.stem}.txt").exists()]
    with ProcessPoolExecutor(max_workers=processus) as executeur:
        for ligne in executeur.map(traiter, taches):
            lignes[(ligne[0], ligne[1])] = ligne
            print(*ligne, flush=True)
    with open(suivi, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["dossier", "fichier", "methode", "nb_caracteres", "a_verifier", "erreur"])
        w.writerows(lignes[cle] for cle in sorted(lignes))


if __name__ == "__main__":
    # Nombre de processus en argument : mettre 1 si la mémoire manque.
    main(int(sys.argv[1]) if len(sys.argv) > 1 else max(1, (os.cpu_count() or 2) - 1))
