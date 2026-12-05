"""Découpage intelligent (chunking) de documents d'entreprise avec préservation de structure (C.2).

Principes :
- Détecte les titres de sections (Markdown `#`, numérotation `1.1`, `ARTICLE`, `CHAPITRE`, majuscules).
- Préserve les tableaux Markdown intacts ; si un tableau dépasse la taille cible, il est découpé
  par lignes en répétant automatiquement la ligne d'en-tête sur chaque chunk.
- Applique un recouvrement (overlap) sur les frontières de phrases/paragraphes pour ne pas couper
  le sens entre deux chunks consécutifs d'une même section.
- Conserve intégralement la traçabilité : `document_uid`, `document_name`, `doc_type`,
  `page_start`, `page_end`, `section_title`, `chunk_index`, métadonnées métier.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from module_C.config import ModuleCSettings, load_settings
from module_C.schemas import DocumentChunk, PreprocessedDocument

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_NUMBERED_HEADING_RE = re.compile(
    r"^(?:(?:CHAPITRE|ARTICLE|SECTION|PARTIE|LOT)\s+[A-Z0-9IVX]+[\s.:\-]*|"
    r"\d+(?:\.\d+){0,3}[.)]?\s+)[A-Za-zÀ-ÖØ-öø-ÿ].{2,110}$",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-ÖØ-Þ0-9\[])")


@dataclass
class _Block:
    kind: str  # "heading" | "table" | "paragraph"
    text: str
    page: int
    section_title: str | None


def estimate_token_count(text: str) -> int:
    """Estimation rapide et stable du nombre de tokens en français (~1,3 token par mot)."""
    words = re.findall(r"\S+", text or "")
    return max(1, int(round(len(words) * 1.3)))


def _is_heading_line(line: str) -> str | None:
    """Retourne le titre nettoyé si `line` est un titre de section, sinon None."""
    s = line.strip()
    if not s or s.startswith("|") or len(s) > 130:
        return None
    m = _MD_HEADING_RE.match(s)
    if m:
        return m.group(2).strip()
    if _NUMBERED_HEADING_RE.match(s) and not s.endswith("."):
        return s
    # Titre court en majuscules (ex. "PARC MATERIEL ET EQUIPEMENTS TECHNIQUES")
    letters = [c for c in s if c.isalpha()]
    if 6 <= len(letters) <= 80 and sum(c.isupper() for c in letters) / len(letters) >= 0.85 and not s.endswith("."):
        return s
    return None


def _parse_page_blocks(text: str, page_num: int, current_section: str | None) -> tuple[list[_Block], str | None]:
    """Découpe le texte d'une page en blocs typés (heading / table / paragraph)."""
    blocks: list[_Block] = []
    lines = text.splitlines()
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        # 1. Tableau Markdown contigu
        if line.startswith("|") and "|" in line[1:]:
            table_lines: list[str] = []
            while i < n and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            blocks.append(_Block("table", "\n".join(table_lines), page_num, current_section))
            continue

        # 2. Titre de section
        heading = _is_heading_line(line)
        if heading is not None:
            current_section = heading
            blocks.append(_Block("heading", line, page_num, current_section))
            i += 1
            continue

        # 3. Paragraphe (regroupe les lignes contiguës jusqu'à ligne vide / titre / tableau)
        para_lines: list[str] = [line]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if not nxt or nxt.startswith("|") or _is_heading_line(nxt) is not None:
                break
            para_lines.append(nxt)
            i += 1
        blocks.append(_Block("paragraph", "\n".join(para_lines), page_num, current_section))

    return blocks, current_section


def _split_long_table(table_text: str, max_chars: int) -> list[str]:
    """Découpe un grand tableau Markdown par lignes en répétant l'en-tête sur chaque morceau."""
    if len(table_text) <= max_chars:
        return [table_text]
    lines = table_text.splitlines()
    if len(lines) <= 2:
        return [table_text]

    has_sep = len(lines) >= 2 and set(lines[1].replace("|", "").replace("-", "").replace(":", "").strip()) == set()
    header = lines[:2] if has_sep else lines[:1]
    body = lines[2:] if has_sep else lines[1:]
    header_str = "\n".join(header)

    pieces: list[str] = []
    cur_rows: list[str] = []
    cur_len = len(header_str)

    for row in body:
        if cur_rows and cur_len + 1 + len(row) > max_chars:
            pieces.append("\n".join([header_str, *cur_rows]))
            cur_rows = [row]
            cur_len = len(header_str) + 1 + len(row)
        else:
            cur_rows.append(row)
            cur_len += 1 + len(row)
    if cur_rows:
        pieces.append("\n".join([header_str, *cur_rows]))
    return pieces


def _split_long_paragraph(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Découpe un paragraphe très long sur les frontières de phrases (repli sur les mots)."""
    if len(text) <= max_chars:
        return [text]

    sentences = _SENTENCE_SPLIT_RE.split(text)
    if len(sentences) == 1:
        # Aucun séparateur de phrase : découpe propre par mots
        words = text.split()
        out: list[str] = []
        cur: list[str] = []
        cur_len = 0
        for w in words:
            if cur and cur_len + 1 + len(w) > max_chars:
                out.append(" ".join(cur))
                # Recouvrement par mots en fin de chunk
                tail: list[str] = []
                tail_len = 0
                for prev_w in reversed(cur):
                    if tail_len + len(prev_w) + 1 > overlap_chars:
                        break
                    tail.insert(0, prev_w)
                    tail_len += len(prev_w) + 1
                cur = [*tail, w]
                cur_len = sum(len(x) for x in cur) + max(0, len(cur) - 1)
            else:
                cur.append(w)
                cur_len += (1 if cur_len else 0) + len(w)
        if cur:
            out.append(" ".join(cur))
        return out

    out = []
    cur_s: list[str] = []
    cur_len = 0
    for s in sentences:
        if cur_s and cur_len + 1 + len(s) > max_chars:
            out.append(" ".join(cur_s))
            tail_s: list[str] = []
            tail_len = 0
            for prev_s in reversed(cur_s):
                if tail_len + len(prev_s) + 1 > overlap_chars:
                    break
                tail_s.insert(0, prev_s)
                tail_len += len(prev_s) + 1
            cur_s = [*tail_s, s]
            cur_len = sum(len(x) for x in cur_s) + max(0, len(cur_s) - 1)
        else:
            cur_s.append(s)
            cur_len += (1 if cur_len else 0) + len(s)
    if cur_s:
        out.append(" ".join(cur_s))
    return out


def _tail_overlap_text(text: str, overlap_chars: int) -> str:
    """Extrait la fin d'un chunk (sur frontière de phrase/ligne) pour le recouvrement."""
    if overlap_chars <= 0 or not text:
        return ""
    if len(text) <= overlap_chars:
        return text
    snippet = text[-overlap_chars:]
    # Avance jusqu'au début de ligne ou de mot propre pour ne pas couper un mot en deux
    nl = snippet.find("\n")
    if 0 <= nl < len(snippet) // 2:
        return snippet[nl + 1 :].strip()
    sp = snippet.find(" ")
    if sp > 0:
        return snippet[sp + 1 :].strip()
    return snippet.strip()


def _make_chunk_uid(document_uid: str, chunk_index: int, text: str) -> str:
    digest = hashlib.sha1(f"{document_uid}:{chunk_index}:{text[:120]}".encode("utf-8")).hexdigest()[:12]
    return f"{document_uid[:16]}-c{chunk_index:04d}-{digest}"


def chunk_document(
    doc: PreprocessedDocument,
    *,
    target_chars: int | None = None,
    overlap_chars: int | None = None,
    min_chars: int | None = None,
    document_id: int | None = None,
    owner_id: int | None = None,
    settings: ModuleCSettings | None = None,
) -> list[DocumentChunk]:
    """Découpe un `PreprocessedDocument` (sortie C.1) en `DocumentChunk[]` prêts pour C.2."""
    cfg = settings or load_settings()
    max_c = target_chars if target_chars is not None else cfg.chunk_target_chars
    ov_c = overlap_chars if overlap_chars is not None else cfg.chunk_overlap_chars
    min_c = min_chars if min_chars is not None else cfg.chunk_min_chars

    if ov_c >= max_c:
        raise ValueError(f"overlap_chars ({ov_c}) doit être inférieur à target_chars ({max_c}).")

    # 1. Parse toutes les pages en blocs typés en maintenant le titre de section courant
    all_blocks: list[_Block] = []
    current_section: str | None = doc.metadata.title
    for page in doc.pages:
        if not page.text.strip():
            continue
        page_blocks, current_section = _parse_page_blocks(page.text, page.page, current_section)
        all_blocks.extend(page_blocks)

    if not all_blocks:
        return []

    # 2. Agrège les blocs en chunks respectant titres, tableaux, taille cible et recouvrement
    raw_chunks: list[tuple[str, int, int, str | None]] = []  # (text, page_start, page_end, section_title)
    buf_parts: list[str] = []
    buf_pages: list[int] = []
    buf_section: str | None = all_blocks[0].section_title
    buf_len = 0

    def _flush(carry_overlap: bool = False) -> None:
        nonlocal buf_parts, buf_pages, buf_len
        if not buf_parts:
            return
        joined = "\n\n".join(buf_parts).strip()
        if joined:
            raw_chunks.append((joined, min(buf_pages), max(buf_pages), buf_section))
        if carry_overlap and ov_c > 0 and joined:
            ov = _tail_overlap_text(joined, ov_c)
            if ov:
                buf_parts = [ov]
                buf_pages = [max(buf_pages)]
                buf_len = len(ov)
                return
        buf_parts = []
        buf_pages = []
        buf_len = 0

    for block in all_blocks:
        # Un nouveau titre ferme le chunk précédent s'il a déjà un contenu substantiel
        if block.kind == "heading":
            if buf_parts and buf_len >= min_c:
                _flush(carry_overlap=False)
            buf_section = block.section_title
            buf_parts.append(block.text)
            buf_pages.append(block.page)
            buf_len += len(block.text) + 2
            continue

        # Tableaux : on les garde intacts, ou on les coupe par lignes avec répétition d'en-tête
        if block.kind == "table":
            table_pieces = _split_long_table(block.text, max_c)
            for piece in table_pieces:
                if buf_parts and buf_len + len(piece) + 2 > max_c:
                    _flush(carry_overlap=False)
                    buf_section = block.section_title
                buf_parts.append(piece)
                buf_pages.append(block.page)
                buf_len += len(piece) + 2
            continue

        # Paragraphes : découpe fine si le paragraphe seul dépasse max_c
        para_pieces = _split_long_paragraph(block.text, max_c, ov_c)
        for piece in para_pieces:
            if buf_parts and buf_len + len(piece) + 2 > max_c:
                _flush(carry_overlap=True)
                buf_section = block.section_title
            buf_parts.append(piece)
            buf_pages.append(block.page)
            buf_len += len(piece) + 2

    _flush(carry_overlap=False)

    # 3. Fusionne un éventuel dernier micro-chunk orphelin avec le précédent s'il reste sous max_c * 1.25
    if len(raw_chunks) >= 2 and len(raw_chunks[-1][0]) < min_c:
        prev_text, prev_ps, prev_pe, prev_sec = raw_chunks[-2]
        last_text, last_ps, last_pe, _ = raw_chunks[-1]
        if len(prev_text) + len(last_text) + 2 <= int(max_c * 1.25):
            raw_chunks[-2] = (
                f"{prev_text}\n\n{last_text}",
                min(prev_ps, last_ps),
                max(prev_pe, last_pe),
                prev_sec,
            )
            raw_chunks.pop()

    # 4. Construit les objets Pydantic `DocumentChunk` enrichis de métadonnées
    shared_meta = {
        "sha256": doc.metadata.sha256,
        "language": doc.metadata.language,
        "years_mentioned": doc.metadata.years_mentioned,
        "certifications_mentioned": doc.metadata.certifications_mentioned,
        "anonymized": doc.anonymization.enabled,
        "doc_title": doc.metadata.title,
    }

    chunks: list[DocumentChunk] = []
    for idx, (text, page_start, page_end, sec_title) in enumerate(raw_chunks):
        chunks.append(
            DocumentChunk(
                chunk_uid=_make_chunk_uid(doc.document_uid, idx, text),
                document_uid=doc.document_uid,
                document_id=document_id,
                company_id=doc.company_id,
                owner_id=owner_id,
                document_name=doc.original_name,
                doc_type=doc.classification.doc_type,
                chunk_index=idx,
                section_title=sec_title,
                page_start=page_start,
                page_end=page_end,
                text=text,
                token_count=estimate_token_count(text),
                metadata=dict(shared_meta),
            )
        )
    return chunks
