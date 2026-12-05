"""Extraction sécurisée de texte et de tableaux depuis les documents PDF et DOCX (C.1).

Vérifie l'extension, la taille et la signature binaire (mêmes garanties de sécurité que M7),
calcule l'empreinte SHA-256 et conserve la traçabilité exacte (fichier + numéro de page).
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from module_C.config import ModuleCSettings, load_settings
from module_C.schemas import ExtractedPage

log = logging.getLogger(__name__)

ALLOWED_EXTENSIONS: tuple[str, ...] = (".pdf", ".docx")

_MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    ".pdf": (b"%PDF-",),
    ".docx": (b"PK\x03\x04",),
}

_DOCX_LOGICAL_PAGE_CHARS = 3500
_MIN_NATIVE_PDF_CHARS = 40
_BAD_XML_RE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


class DocumentValidationError(ValueError):
    """Erreur levée lorsqu'un fichier téléversé est invalide ou non supporté."""


@dataclass
class ExtractionOutput:
    """Résultat brut de l'extraction avant classification et métadonnées."""

    pages: list[ExtractedPage]
    sha256: str
    size_bytes: int
    extension: str
    doc_title_hint: str | None = None
    warnings: list[str] | None = None


def clean_control_chars(text: str | None) -> str:
    """Supprime les caractères de contrôle incompatibles avec XML/JSON."""
    return _BAD_XML_RE.sub("", text or "")


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def validate_document_file(
    path: Path | str,
    *,
    original_name: str | None = None,
    max_file_bytes: int | None = None,
) -> tuple[Path, str, int, str]:
    """Vérifie existence, extension, taille et signature magique. Retourne (path, ext, size, sha256)."""
    p = Path(path)
    if not p.is_file():
        raise DocumentValidationError(f"Fichier introuvable : {p}")

    display_name = original_name or p.name
    ext = Path(display_name).suffix.lower() or p.suffix.lower()
    if ext not in _MAGIC_SIGNATURES:
        raise DocumentValidationError(
            f"Format non supporté ({ext or 'inconnu'}). Formats acceptés : {', '.join(ALLOWED_EXTENSIONS)}."
        )

    size_bytes = p.stat().st_size
    if size_bytes == 0:
        raise DocumentValidationError("Le fichier est vide (0 octet).")

    limit = max_file_bytes if max_file_bytes is not None else load_settings().max_file_bytes
    if size_bytes > limit:
        raise DocumentValidationError(
            f"Fichier trop volumineux ({size_bytes / (1024 * 1024):.1f} Mo ; maximum {limit / (1024 * 1024):.0f} Mo)."
        )

    with p.open("rb") as f:
        header = f.read(16)
    expected = _MAGIC_SIGNATURES[ext]
    if not any(header.startswith(sig) for sig in expected):
        raise DocumentValidationError(
            f"Le contenu du fichier ne correspond pas au format déclaré ({ext})."
        )

    return p, ext, size_bytes, compute_sha256(p)


def table_to_markdown(rows: list[list[str]]) -> str:
    """Convertit un tableau (liste de lignes de cellules) en Markdown lisible pour le RAG."""
    cleaned_rows: list[list[str]] = []
    for row in rows:
        cells = [re.sub(r"\s+", " ", clean_control_chars(c)).strip().replace("|", "/") for c in row]
        if any(cells):
            cleaned_rows.append(cells)
    if not cleaned_rows:
        return ""
    width = max(len(r) for r in cleaned_rows)
    padded = [r + [""] * (width - len(r)) for r in cleaned_rows]
    header = "| " + " | ".join(padded[0]) + " |"
    sep = "| " + " | ".join(["---"] * width) + " |"
    body = ["| " + " | ".join(r) + " |" for r in padded[1:]]
    return "\n".join([header, sep, *body])


def _extract_pdf_tables_by_page(path: Path) -> dict[int, list[list[list[str]]]]:
    """Extrait les tableaux PDF via pdfplumber (prioritaire), avec repli PyMuPDF `find_tables()`."""
    tables_by_page: dict[int, list[list[list[str]]]] = {}
    try:
        import pdfplumber

        with pdfplumber.open(str(path)) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                raw_tables = page.extract_tables() or []
                clean_tables: list[list[list[str]]] = []
                for tbl in raw_tables:
                    norm_tbl = [
                        [clean_control_chars(cell).strip() if cell else "" for cell in row]
                        for row in tbl
                        if row and any((c or "").strip() for c in row)
                    ]
                    if norm_tbl:
                        clean_tables.append(norm_tbl)
                if clean_tables:
                    tables_by_page[idx] = clean_tables
        return tables_by_page
    except ImportError:
        pass
    except Exception as exc:  # noqa: BLE001
        log.warning("Extraction des tableaux PDF (pdfplumber) ignorée pour %s : %s", path.name, exc)

    # Repli natif PyMuPDF si pdfplumber n'est pas installé
    try:
        import fitz

        with fitz.open(str(path)) as doc:
            for idx, page in enumerate(doc, start=1):
                finder = page.find_tables()
                clean_tables = []
                for tbl in finder.tables:
                    raw = tbl.extract() or []
                    norm_tbl = [
                        [clean_control_chars(cell).strip() if cell else "" for cell in row]
                        for row in raw
                        if row and any((c or "").strip() for c in row)
                    ]
                    if norm_tbl:
                        clean_tables.append(norm_tbl)
                if clean_tables:
                    tables_by_page[idx] = clean_tables
    except Exception as exc:  # noqa: BLE001
        log.warning("Extraction des tableaux PDF (PyMuPDF) ignorée pour %s : %s", path.name, exc)
    return tables_by_page


def _extract_pdf(
    path: Path,
    display_name: str,
    settings: ModuleCSettings,
) -> tuple[list[ExtractedPage], str | None, list[str]]:
    import fitz  # PyMuPDF

    warnings: list[str] = []
    tables_by_page = _extract_pdf_tables_by_page(path)
    pages: list[ExtractedPage] = []
    title_hint: str | None = None

    with fitz.open(str(path)) as doc:
        meta = doc.metadata or {}
        if meta.get("title") and str(meta["title"]).strip():
            title_hint = clean_control_chars(str(meta["title"])).strip()

        scanned_pages: list[int] = []
        for idx, page in enumerate(doc, start=1):
            text = clean_control_chars(page.get_text("text")).strip()
            method: str = "native"

            if len(text) < _MIN_NATIVE_PDF_CHARS:
                if settings.enable_ocr_fallback:
                    ocr_text, ocr_warn = _try_ocr_page(page, settings.ocr_lang)
                    if ocr_warn and ocr_warn not in warnings:
                        warnings.append(ocr_warn)
                    if ocr_text:
                        text = clean_control_chars(ocr_text).strip()
                        method = "ocr"
                    else:
                        scanned_pages.append(idx)
                else:
                    scanned_pages.append(idx)

            page_tables = tables_by_page.get(idx, [])
            pages.append(
                ExtractedPage(
                    file=display_name,
                    page=idx,
                    text=text,
                    method=method,  # type: ignore[arg-type]
                    tables=page_tables,
                )
            )

        if scanned_pages:
            warnings.append(
                f"{len(scanned_pages)} page(s) PDF avec peu ou pas de texte natif "
                f"(pages {', '.join(map(str, scanned_pages[:10]))}) : document possiblement scanné."
            )

    return pages, title_hint, warnings


def _find_tesseract_exe() -> str | None:
    """Localise l'exécutable Tesseract (PATH ou dossier standard Windows, comme Module B)."""
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def _try_ocr_page(fitz_page, ocr_lang: str) -> tuple[str, str | None]:
    """OCR optionnel d'une page PDF scannée (via pytesseract ou appel direct tesseract).

    Retourne `(texte_extrait, avertissement_eventuel)`.
    """
    tesseract_exe = _find_tesseract_exe()
    if not tesseract_exe:
        return "", "OCR activé mais Tesseract est introuvable sur la machine."

    png_bytes = fitz_page.get_pixmap(dpi=220).tobytes("png")
    langs = list(dict.fromkeys([ocr_lang, "fra", "eng"]))

    # 1. Voie pytesseract si le wrapper Python est installé
    try:
        import io
        import pytesseract
        from PIL import Image

        pytesseract.pytesseract.tesseract_cmd = tesseract_exe
        img = Image.open(io.BytesIO(png_bytes))
        for lang in langs:
            try:
                txt = pytesseract.image_to_string(img, lang=lang)
                warn = (
                    f"OCR : langue '{ocr_lang}' absente, repli sur '{lang}' "
                    "(installer fra.traineddata / ara.traineddata dans tessdata)."
                    if lang != ocr_lang
                    else None
                )
                return txt, warn
            except pytesseract.TesseractError:
                continue
        return "", f"OCR impossible avec les langues testées ({', '.join(langs)})."
    except ImportError:
        pass
    except Exception as exc:  # noqa: BLE001
        log.warning("Erreur pytesseract, tentative directe tesseract CLI : %s", exc)

    # 2. Repli direct via la CLI `tesseract stdin stdout` (aucune dépendance Python requise)
    for lang in langs:
        try:
            proc = subprocess.run(
                [tesseract_exe, "stdin", "stdout", "-l", lang],
                input=png_bytes,
                capture_output=True,
                timeout=60,
                check=False,
            )
            if proc.returncode == 0:
                txt = proc.stdout.decode("utf-8", errors="replace")
                warn = (
                    f"OCR : langue '{ocr_lang}' absente, repli sur '{lang}' "
                    "(installer fra.traineddata / ara.traineddata dans tessdata)."
                    if lang != ocr_lang
                    else None
                )
                return txt, warn
        except Exception as exc:  # noqa: BLE001
            log.warning("Erreur tesseract CLI (%s) : %s", lang, exc)
            continue

    return "", f"OCR impossible avec les langues testées ({', '.join(langs)})."


def _iter_docx_blocks(doc):
    """Parcourt paragraphes et tableaux DOCX dans leur ordre réel dans le document."""
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            yield ("paragraph", Paragraph(child, doc))
        elif isinstance(child, CT_Tbl):
            yield ("table", Table(child, doc))


def _extract_docx(path: Path, display_name: str) -> tuple[list[ExtractedPage], str | None, list[str]]:
    from docx import Document

    warnings: list[str] = []
    doc = Document(str(path))
    title_hint: str | None = None
    if doc.core_properties and doc.core_properties.title:
        title_hint = clean_control_chars(doc.core_properties.title).strip() or None

    pages: list[ExtractedPage] = []
    cur_blocks: list[str] = []
    cur_tables: list[list[list[str]]] = []
    cur_chars = 0
    page_num = 1

    def _flush() -> None:
        nonlocal cur_blocks, cur_tables, cur_chars, page_num
        if cur_blocks or cur_tables:
            pages.append(
                ExtractedPage(
                    file=display_name,
                    page=page_num,
                    text="\n\n".join(cur_blocks).strip(),
                    method="docx",
                    tables=cur_tables,
                )
            )
            page_num += 1
            cur_blocks = []
            cur_tables = []
            cur_chars = 0

    for kind, obj in _iter_docx_blocks(doc):
        if kind == "paragraph":
            text = clean_control_chars(obj.text).strip()
            if not text:
                continue
            style_name = (obj.style.name or "") if obj.style else ""
            if style_name.lower().startswith("heading"):
                level = re.search(r"(\d+)", style_name)
                hashes = "#" * (int(level.group(1)) if level else 1)
                if title_hint is None and hashes == "#":
                    title_hint = text
                block_text = f"{hashes} {text}"
            else:
                block_text = text

            if cur_blocks and cur_chars + len(block_text) > _DOCX_LOGICAL_PAGE_CHARS:
                _flush()
            cur_blocks.append(block_text)
            cur_chars += len(block_text)
        else:
            rows: list[list[str]] = []
            for row in obj.rows:
                cells = [clean_control_chars(cell.text).strip() for cell in row.cells]
                if any(cells):
                    rows.append(cells)
            if not rows:
                continue
            md_table = table_to_markdown(rows)
            if cur_blocks and cur_chars + len(md_table) > _DOCX_LOGICAL_PAGE_CHARS:
                _flush()
            cur_tables.append(rows)
            if md_table:
                cur_blocks.append(md_table)
                cur_chars += len(md_table)

    _flush()

    if not pages:
        warnings.append("Aucun texte exploitable trouvé dans ce fichier DOCX.")
        pages.append(ExtractedPage(file=display_name, page=1, text="", method="docx", tables=[]))

    return pages, title_hint, warnings


def extract_document(
    path: Path | str,
    *,
    original_name: str | None = None,
    settings: ModuleCSettings | None = None,
) -> ExtractionOutput:
    """Valide puis extrait les pages (texte + tableaux) d'un PDF ou DOCX."""
    cfg = settings or load_settings()
    resolved, ext, size_bytes, sha256 = validate_document_file(
        path,
        original_name=original_name,
        max_file_bytes=cfg.max_file_bytes,
    )
    display_name = original_name or resolved.name

    if ext == ".pdf":
        pages, title_hint, warnings = _extract_pdf(resolved, display_name, cfg)
    elif ext == ".docx":
        pages, title_hint, warnings = _extract_docx(resolved, display_name)
    else:  # pragma: no cover - déjà bloqué par validate_document_file
        raise DocumentValidationError(f"Format non supporté : {ext}")

    return ExtractionOutput(
        pages=pages,
        sha256=sha256,
        size_bytes=size_bytes,
        extension=ext,
        doc_title_hint=title_hint,
        warnings=warnings,
    )
