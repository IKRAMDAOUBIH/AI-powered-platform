"""Étape 4 : découpage par pièces du DCE (RC, CPS, CCAP, CCTP, BPU), pas par taille fixe."""
from __future__ import annotations
import re
from collections import defaultdict
from ingest import Page

PATTERNS = {
    "RC": r"r[èe]glement\s+de\s+(la\s+)?consultation|\bRC\b|نظام\s+الاستشارة",
    "CPS": r"cahier\s+(?:des|de)\s+prescriptions\s+sp[ée]ciales|\bCPS\b|دفتر\s+الشروط\s+الخاصة",
    "CCAP": r"\bCCAP\b|clauses\s+administratives\s+particuli[èe]res",
    "CCTP": r"\bCCTP\b|clauses\s+techniques\s+particuli[èe]res",
    "BPU": r"bordereaux?\s+(?:des|de)\s+prix|d[ée]tails?\s+estimatifs?|\bBPU\b|\bDPGF\b|جدول\s+الأثمان|البيان\s+التقديري",
}
_ARABIC = re.compile(r"[\u0600-\u06FF]")


def _is_title(line: str) -> bool:
    """Ligne de titre : courte, presque tout en majuscules (ou courte en arabe), sans « ARTICLE », chiffre ou puce en tête."""
    letters = [c for c in line if c.isalpha()]
    if not letters or len(line) > 100 or re.match(r"^[\W\d]|^ARTICLE\b", line, flags=re.I):
        if not (letters and _ARABIC.search(line) and len(line) <= 80):
            return False
    if _ARABIC.search(line):
        return len(line) <= 80
    return sum(c.isupper() for c in letters) / len(letters) >= 0.7


def file_hint(name: str) -> str | None:
    """Pièce probable d'après le nom du fichier (« 1-RC-SEPT.pdf », « CPS-lot-fluides.pdf », « DPGF.xlsx »...)."""
    n = re.sub(r"[^a-z0-9]+", " ", name.lower())
    for sec, pat in (("CCAP", r"\bccap\b"), ("CCTP", r"\bcctp\b"), ("CPS", r"\bcps\b|cahier"),
                     ("BPU", r"\bbpu\b|\bdpgf\b|bordereau|detail estimatif"), ("RC", r"\brc\b|reglement")):
        if re.search(pat, n):
            return sec
    return None


def classify_page(text: str) -> str | None:
    lines = [l.strip() for l in text.splitlines() if l.strip()][:12]
    head = " ".join(l for l in lines if _is_title(l))  # on ne regarde que les titres, pas le corps du texte
    for name, pat in PATTERNS.items():
        if re.search(pat, head, flags=re.I):
            return name
    return None


def split_sections(pages: list[Page]) -> dict[str, list[Page]]:
    """Une page sans titre reconnu reste dans la section précédente (réinitialisée à chaque fichier)."""
    out: dict[str, list[Page]] = defaultdict(list)
    current, last_file = "AUTRE", None
    for p in pages:
        if p.file != last_file:
            current, last_file = file_hint(p.file.replace("\\", "/").split("/")[-1]) or "AUTRE", p.file
        found = classify_page(p.text)
        if found:
            current = found
        out[current].append(p)
    return dict(out)


def with_markers(pages: list[Page], max_chars_per_page: int = 12000) -> str:
    """Texte numéroté, pour que le LLM puisse citer fichier et page."""
    return "\n\n".join(f"[[{p.file} | page {p.page}]]\n{p.text[:max_chars_per_page]}" for p in pages)
