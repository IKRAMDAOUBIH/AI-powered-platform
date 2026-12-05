"""Anonymisation configurable des données personnelles (PII marocaines et génériques, C.1).

Stratégie par défaut (validée pour les mémoires techniques) :
- MASQUE les coordonnées et identifiants personnels : email, téléphone (+212 / 05-06-07),
  CIN marocaine, RIB (24 chiffres) / IBAN, numéro CNSS, date de naissance, adresse personnelle.
- CONSERVE par défaut les noms/prénoms, diplômes, postes et qualifications des intervenants,
  nécessaires à la rédaction d'un mémoire technique (sauf si `mask_names=True`).
"""

from __future__ import annotations

import re

from module_C.schemas import AnonymizationStats, ExtractedPage

# Ordre important : du plus spécifique (IBAN/RIB/email) au plus générique (téléphone)
_PII_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
        "[EMAIL]",
    ),
    (
        "iban",
        re.compile(r"\bMA\d{2}(?:[\s\-]?\d{4}){6}\b", re.IGNORECASE),
        "[RIB]",
    ),
    (
        "rib",
        re.compile(
            r"(?i)(\bRIB\b\s*[:\-]?\s*)(?:\d[\s\-]?){20,24}\b|"
            r"\b\d{3}[\s\-]\d{3}[\s\-]\d{16}[\s\-]\d{2}\b"
        ),
        r"\1[RIB]",
    ),
    (
        "cin",
        re.compile(
            r"(?i)(\bC\.?I\.?N\.?\s*(?:N[°o]?\s*)?[:\-]?\s*)([A-Z]{1,2}\s*\d{4,6})\b"
        ),
        r"\1[CIN]",
    ),
    (
        "cnss",
        re.compile(r"(?i)(\bCNSS\s*(?:N[°o]?\s*)?[:\-]?\s*)(\d{6,12})\b"),
        r"\1[CNSS]",
    ),
    (
        "telephone",
        re.compile(
            r"(?<!\d)(?:\+212|00212)[\s.\-]?(?:0?)[5-7](?:[\s.\-]?\d{2}){4}(?!\d)|"
            r"(?<!\d)0[5-7](?:[\s.\-]\d{2}){4}(?!\d)|"
            r"(?<!\d)0[5-7]\d{8}(?!\d)"
        ),
        "[TELEPHONE]",
    ),
    (
        "date_naissance",
        re.compile(
            r"(?i)((?:date\s+de\s+naissance|n[ée]e?\s+le)\s*[:\-]?\s*)"
            r"(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2}\s+[A-Za-zéûôàî]{3,12}\s+\d{4})"
        ),
        r"\1[DATE_NAISSANCE]",
    ),
    (
        "adresse",
        re.compile(
            r"(?i)((?:adresse\s*(?:personnelle|postale)?|domicili[ée]e?\s+[àa])\s*[:\-]\s*)([^\r\n|]{6,140})"
        ),
        r"\1[ADRESSE]",
    ),
)

_NAME_PATTERN = re.compile(
    r"(?i)((?:nom\s+et\s+pr[ée]nom|pr[ée]nom\s+et\s+nom|nom\s+complet)\s*[:\-]\s*)([A-Za-zÀ-ÖØ-öø-ÿ'\- ]{3,60})"
)


def anonymize_text(
    text: str,
    *,
    mask_names: bool = False,
) -> tuple[str, dict[str, int]]:
    """Masque les PII dans une chaîne et retourne (texte_anonymisé, compteurs_par_type)."""
    if not text:
        return text, {}

    counts: dict[str, int] = {}
    out = text

    for pii_type, pattern, replacement in _PII_PATTERNS:
        if r"\1" in replacement:
            def _sub(match, repl=replacement):
                prefix = match.group(1) or ""
                token = repl.replace(r"\1", "")
                return f"{prefix}{token}"

            out, n = pattern.subn(_sub, out)
        else:
            out, n = pattern.subn(replacement, out)
        if n > 0:
            counts[pii_type] = counts.get(pii_type, 0) + n

    if mask_names:
        out, n = _NAME_PATTERN.subn(r"\1[NOM_INTERVENANT]", out)
        if n > 0:
            counts["nom"] = counts.get("nom", 0) + n

    return out, counts


def anonymize_pages(
    pages: list[ExtractedPage],
    *,
    enabled: bool = True,
    mask_names: bool = False,
) -> tuple[list[ExtractedPage], AnonymizationStats]:
    """Anonymise texte et tableaux sur toutes les pages tout en conservant leur structure."""
    if not enabled:
        return pages, AnonymizationStats(enabled=False, mask_names=False, counts={})

    total_counts: dict[str, int] = {}
    result_pages: list[ExtractedPage] = []

    for page in pages:
        new_text, text_counts = anonymize_text(page.text, mask_names=mask_names)
        for k, v in text_counts.items():
            total_counts[k] = total_counts.get(k, 0) + v

        new_tables: list[list[list[str]]] = []
        for tbl in page.tables:
            new_tbl: list[list[str]] = []
            for row in tbl:
                new_row: list[str] = []
                for cell in row:
                    c_text, _ = anonymize_text(cell, mask_names=mask_names)
                    new_row.append(c_text)
                new_tbl.append(new_row)
            new_tables.append(new_tbl)

        result_pages.append(
            page.model_copy(update={"text": new_text, "tables": new_tables})
        )

    return result_pages, AnonymizationStats(
        enabled=True,
        mask_names=mask_names,
        counts=total_counts,
    )
