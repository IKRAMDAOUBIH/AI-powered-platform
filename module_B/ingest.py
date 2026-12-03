"""Étapes 1 à 3 : décompression, détection du type, texte page par page (natif ou OCR), tableaux."""
from __future__ import annotations
import io
import logging
import os
import shutil
import subprocess
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from util import clean_text

log = logging.getLogger(__name__)

MIN_CHARS = 40            # sous ce seuil, une page est considérée sans texte natif
OCR_DPI = 250
OCR_BATCH = 16            # pages rendues en mémoire avant OCR (limite la RAM sur les gros scans)
DOCX_PAGE_CHARS = 3500    # un DOCX n'a pas de pagination fiable : pages « logiques » de ~3500 caractères
MAX_ZIP_FILES, MAX_ZIP_BYTES = 3000, 3 * 1024**3
IMG_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


@dataclass
class Page:
    file: str
    page: int
    text: str
    method: str  # "native" | "ocr" | "docx"
    tables: list = field(default_factory=list)  # list[list[list[str]]] : tableaux -> lignes -> cellules


# ------------------------------------------------------------------ ZIP
def unpack(path: Path, workdir: Path, depth: int = 0, max_depth: int = 3) -> list[Path]:
    """Décompresse un ZIP (récursif, protégé contre « ../ » et les bombes) ou renvoie le fichier seul."""
    path = Path(path)
    if path.is_dir():
        out = []
        for f in sorted(path.rglob("*")):
            if f.is_file() and not f.name.startswith(".") and "__MACOSX" not in f.parts:
                out += unpack(f, workdir / (f.stem + "_zip"), depth + 1, max_depth) if f.suffix.lower() == ".zip" else [f]
        return out
    if path.suffix.lower() != ".zip":
        return [path]
    workdir.mkdir(parents=True, exist_ok=True)
    root, out = workdir.resolve(), []
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        if len(infos) > MAX_ZIP_FILES or sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
            raise ValueError("Archive refusée : trop de fichiers ou taille décompressée excessive")
        for info in infos:
            name = Path(info.filename).name
            if info.is_dir() or "__MACOSX" in info.filename or name.startswith(".") or name.lower() == "thumbs.db":
                continue
            target = (root / info.filename).resolve()
            if not target.is_relative_to(root):
                log.warning("Chemin suspect ignoré dans le ZIP : %s", info.filename)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            if target.suffix.lower() == ".zip" and depth < max_depth:
                out += unpack(target, target.parent / (target.stem + "_zip"), depth + 1, max_depth)
            else:
                out.append(target)
    return sorted(out)


def file_kind(path: Path) -> str:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        return "pdf"
    if ext == ".docx":
        return "docx"
    if ext == ".doc":
        return "doc"
    if ext in IMG_EXT:
        return "image"
    return "other"


# ------------------------------------------------------------------ OCR
def _setup_tesseract():
    import pytesseract
    if not shutil.which("tesseract"):  # chemin par défaut de l'installateur Windows
        default = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        if os.path.exists(default):
            pytesseract.pytesseract.tesseract_cmd = default
    return pytesseract


_OCR_WARNED: set = set()


def _warn_once(key: str, msg: str):
    if key not in _OCR_WARNED:
        _OCR_WARNED.add(key)
        log.warning(msg)


def ocr_image_bytes(data: bytes, lang: str = "fra+ara") -> str:
    """OCR avec repli de langue (fra+ara -> fra -> eng). Lève RuntimeError si Tesseract est inutilisable."""
    from PIL import Image
    pt = _setup_tesseract()
    img = Image.open(io.BytesIO(data))
    last = None
    for l in dict.fromkeys([lang, "fra", "eng"]):
        try:
            txt = pt.image_to_string(img, lang=l)
            if l != lang:
                _warn_once("lang", f"OCR '{lang}' indisponible, repli sur '{l}' : installer fra.traineddata et ara.traineddata dans le dossier tessdata")
            return txt
        except (pt.TesseractError, pt.TesseractNotFoundError) as e:
            last = e
    raise RuntimeError(f"Tesseract inutilisable : {last}")


def _safe_ocr(data: bytes, lang: str) -> str:
    try:
        return ocr_image_bytes(data, lang)
    except Exception as e:  # noqa: BLE001 - une page illisible ne doit pas faire perdre tout le fichier
        _warn_once("fail", f"OCR impossible, pages scannées ignorées : {str(e)[:160]}")
        return ""


def _garbled(text: str) -> bool:
    """Texte natif inutilisable (polices sans Unicode : caractères de remplacement / zone privée)."""
    bad = sum(1 for c in text if c == "\ufffd" or "\ue000" <= c <= "\uf8ff")
    return len(text) > 0 and bad / len(text) > 0.2


def _ocr_batch(batch, pages, lang, workers):
    with ThreadPoolExecutor(workers) as ex:
        for (idx, _), txt in zip(batch, ex.map(lambda b: _safe_ocr(b[1], lang), batch)):
            pages[idx].text = clean_text(txt).strip()


# ------------------------------------------------------------------ PDF
def _pdf_tables(page) -> list:
    try:
        return [[[(c or "").replace("\n", " ").strip() for c in row] for row in t.extract()]
                for t in page.find_tables().tables]
    except Exception:  # find_tables absent (PyMuPDF ancien) ou page atypique
        return []


def _open_plumber(path):
    """pdfplumber lit correctement les cellules (espaces, virgules décimales) là où PyMuPDF find_tables() les déforme
    sur certains PDF (« 18,00 » lu « 1800,00 »). Absent : on se rabat sur PyMuPDF, avec une alerte si le résultat est dégradé."""
    try:
        import pdfplumber
        return pdfplumber.open(path)
    except Exception:  # noqa: BLE001
        log.warning("pdfplumber absent : tableaux lus par PyMuPDF, moins fiables. Installer : pip install pdfplumber")
        return None


def _plumber_tables(plumber, idx: int) -> list:
    try:
        return [[[(c or "").replace("\n", " ").strip() for c in row] for row in t] for t in plumber.pages[idx].extract_tables()]
    except Exception:  # noqa: BLE001
        return []


def read_pdf(path: Path, label: str | None = None, ocr_lang: str = "fra+ara", ocr_workers: int = 4) -> list[Page]:
    try:
        import pymupdf as fitz  # nom actuel du paquet
    except ImportError:
        import fitz  # anciennes versions
    label, pages, batch = label or Path(path).name, [], []
    plumber = _open_plumber(path)
    with fitz.open(path) as doc:
        for i, p in enumerate(doc, start=1):
            text = clean_text(p.get_text("text")).strip()
            if len(text) < MIN_CHARS or _garbled(text):  # repli automatique sur l'OCR
                batch.append((len(pages), p.get_pixmap(dpi=OCR_DPI).tobytes("png")))
                pages.append(Page(label, i, "", "ocr"))
                if len(batch) >= OCR_BATCH:
                    _ocr_batch(batch, pages, ocr_lang, ocr_workers)
                    batch = []
            else:
                tabs = _pdf_tables(p)                       # PyMuPDF détecte vite les pages à tableaux...
                if plumber is not None and (tabs or not hasattr(p, "find_tables")):
                    tabs = _plumber_tables(plumber, i - 1) or tabs     # ...pdfplumber en lit le contenu
                pages.append(Page(label, i, text, "native", tabs))
    if plumber is not None:
        plumber.close()
    if batch:
        _ocr_batch(batch, pages, ocr_lang, ocr_workers)
    return pages


# ------------------------------------------------------------------ DOCX / DOC
def read_docx(path: Path, label: str | None = None) -> list[Page]:
    """Texte et tableaux dans l'ordre du document. Pages logiques (sauts de page explicites ou ~3500 car.)."""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    label, d = label or Path(path).name, docx.Document(str(path))
    pages: list[Page] = []
    buf: list[str] = []
    tabs: list = []

    def flush():
        txt = "\n".join(buf).strip()
        if txt or tabs:
            pages.append(Page(label, len(pages) + 1, txt, "docx", list(tabs)))
        buf.clear()
        tabs.clear()

    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, d)
            if para.text.strip():
                buf.append(para.text.strip())
            if 'w:type="page"' in child.xml:
                flush()
        elif tag == "tbl":
            rows = [[c.text.strip().replace("\n", " ") for c in r.cells] for r in Table(child, d).rows]
            tabs.append(rows)
            buf.extend(" | ".join(r) for r in rows)
        if sum(len(x) for x in buf) >= DOCX_PAGE_CHARS:
            flush()
    flush()
    return pages


def doc_to_docx(path: Path, outdir: Path) -> Path | None:
    """Conversion .doc -> .docx via LibreOffice si disponible."""
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return None
    outdir.mkdir(parents=True, exist_ok=True)
    subprocess.run([exe, "--headless", "--convert-to", "docx", "--outdir", str(outdir), str(path)],
                   check=True, capture_output=True, timeout=180)
    res = outdir / (Path(path).stem + ".docx")
    return res if res.exists() else None


# ------------------------------------------------------------------ Images (scans)
def read_image(path: Path, label: str | None = None, ocr_lang: str = "fra+ara") -> list[Page]:
    from PIL import Image, ImageSequence
    label, pages = label or Path(path).name, []
    with Image.open(path) as im:
        for i, frame in enumerate(ImageSequence.Iterator(im), start=1):  # TIFF multi-pages
            buf = io.BytesIO()
            frame.convert("RGB").save(buf, format="PNG")
            pages.append(Page(label, i, _safe_ocr(buf.getvalue(), ocr_lang).strip(), "ocr"))
    return pages


# ------------------------------------------------------------------ Orchestration
def ingest(path: Path, workdir: Path = Path("work"), ocr_lang: str = "fra+ara") -> list[Page]:
    """ZIP / PDF / DOCX / DOC / images -> liste de pages. Un fichier illisible est journalisé, pas fatal."""
    workdir = Path(workdir)
    pages: list[Page] = []
    bases = [workdir.resolve()] + ([Path(path).resolve()] if Path(path).is_dir() else [])
    for f in unpack(Path(path), workdir):
        label = next((str(f.resolve().relative_to(b)) for b in bases if f.resolve().is_relative_to(b)), f.name)
        kind = file_kind(f)
        try:
            if kind == "pdf":
                pages += read_pdf(f, label, ocr_lang)
            elif kind == "docx":
                pages += read_docx(f, label)
            elif kind == "doc":
                conv = doc_to_docx(f, Path(tempfile.mkdtemp()))
                if conv:
                    pages += read_docx(conv, label)
                else:
                    log.warning("%s : .doc non lisible sans LibreOffice, convertir en .docx", f.name)
            elif kind == "image":
                pages += read_image(f, label, ocr_lang)
        except Exception as e:  # noqa: BLE001
            log.error("Lecture de %s impossible : %s", f.name, e)
    return pages
