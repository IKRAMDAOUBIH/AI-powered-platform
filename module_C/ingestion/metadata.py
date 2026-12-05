"""Extraction de métadonnées métier et de traçabilité depuis les pages extraites (C.1)."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

from module_C.schemas import DocumentMetadata, ExtractedPage

_YEAR_RE = re.compile(r"\b(199\d|20[0-3]\d)\b")
_CERT_RE = re.compile(
    r"\b(?:ISO\s*\d{4,5}(?:[:\-]\d{4})?|OHSAS\s*18001|NM\s*\d{2}\.\d\.\d{3}|"
    r"ITIL(?:\s*v?\d)?|PMP|PRINCE2|CISSP|CEH|LEED|HQE|QUALIBAT|CEFRI)\b",
    re.IGNORECASE,
)
_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]{4,}")

_FR_MARKERS = frozenset(
    {"les", "des", "une", "pour", "dans", "avec", "projet", "marche", "travaux", "entreprise", "technique", "client"}
)
_EN_MARKERS = frozenset(
    {"the", "and", "with", "project", "management", "technical", "experience", "company", "engineering", "quality"}
)
_STOPWORDS = frozenset(
    {
        "avec", "dans", "pour", "plus", "sans", "sous", "tout", "tous", "toute", "toutes",
        "cette", "cet", "ces", "mais", "comme", "entre", "ainsi", "dont", "leur", "leurs",
        "etre", "avoir", "faire", "fait", "elle", "elles", "nous", "vous", "sont", "sera",
        "seront", "page", "pages", "document", "annexe", "article", "chapitre", "section",
        "that", "this", "from", "with", "have", "been", "will", "into", "about", "other",
    }
)


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def detect_language(text: str) -> str:
    """Détection légère et déterministe de la langue dominante (fr / ar / en / mixed / unknown)."""
    if not text or len(text.strip()) < 20:
        return "unknown"
    arabic_chars = len(_ARABIC_RE.findall(text))
    latin_words = [w.lower() for w in re.findall(r"\b[A-Za-z]{2,}\b", _strip_accents(text))]

    if arabic_chars >= 20 and len(latin_words) >= 15:
        return "mixed"
    if arabic_chars >= 20:
        return "ar"
    if not latin_words:
        return "unknown"

    fr_hits = sum(1 for w in latin_words if w in _FR_MARKERS)
    en_hits = sum(1 for w in latin_words if w in _EN_MARKERS)
    if fr_hits >= en_hits and fr_hits > 0:
        return "fr"
    if en_hits > fr_hits:
        return "en"
    return "fr"


def _infer_title(pages: list[ExtractedPage], title_hint: str | None, fallback_name: str) -> str:
    if title_hint and len(title_hint.strip()) >= 3:
        return title_hint.strip()[:200]
    for page in pages[:2]:
        for raw_line in page.text.splitlines():
            line = raw_line.lstrip("#").strip()
            if 5 <= len(line) <= 140 and not line.startswith("|") and not line.isdigit():
                return line
    return fallback_name


def extract_metadata(
    pages: list[ExtractedPage],
    *,
    original_name: str,
    file_extension: str,
    size_bytes: int,
    sha256: str,
    title_hint: str | None = None,
    max_keywords: int = 12,
) -> DocumentMetadata:
    """Construit les métadonnées structurées d'un document d'entreprise."""
    full_text = "\n".join(p.text for p in pages if p.text)
    words = _WORD_RE.findall(full_text)
    word_count = len(words)
    table_count = sum(len(p.tables) for p in pages)

    years = sorted({int(m.group(1)) for m in _YEAR_RE.finditer(full_text)})
    certs = sorted(
        {re.sub(r"\s+", " ", m.group(0)).upper() for m in _CERT_RE.finditer(full_text)}
    )

    # Mots-clés fréquents (hors mots vides et jetons d'anonymisation)
    counts: Counter[str] = Counter()
    for w in words:
        norm_w = _strip_accents(w).lower()
        if norm_w in _STOPWORDS or len(norm_w) < 4:
            continue
        counts[norm_w] += 1
    keywords = [w for w, _ in counts.most_common(max_keywords)]

    return DocumentMetadata(
        title=_infer_title(pages, title_hint, original_name),
        original_name=original_name,
        file_extension=file_extension,  # type: ignore[arg-type]
        size_bytes=size_bytes,
        sha256=sha256,
        page_count=len(pages),
        word_count=word_count,
        table_count=table_count,
        language=detect_language(full_text),  # type: ignore[arg-type]
        years_mentioned=years,
        certifications_mentioned=certs,
        keywords=keywords,
    )
