"""Utilitaires : normalisation de texte, nombres et dates à la française."""
from __future__ import annotations
import re
import unicodedata
from datetime import datetime

MONTHS = {"janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
          "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12}


ABBR = {"jan": 1, "janv": 1, "fev": 2, "fevr": 2, "mar": 3, "avr": 4, "mai": 5, "juil": 7, "jul": 7,
        "aou": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12}


def month_number(name: str) -> int | None:
    return MONTHS.get(name) or ABBR.get(name)


def norm(s: str | None) -> str:
    """Minuscules, sans accents, espaces compactés (sert aux comparaisons)."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", s).strip()


def to_number(x) -> float | None:
    """'1 250 000,00 DH' -> 1250000.0 ; renvoie None si illisible."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = re.sub(r"[^\d,.\-]", "", str(x).replace("\u00a0", " ").replace(" ", "")).strip(".,")
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif s.count(",") > 1:
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def to_int(x) -> int | None:
    n = to_number(x)
    return int(round(n)) if n is not None else None


def to_iso(s) -> str | None:
    """Date française ou ISO -> 'AAAA-MM-JJ' ou 'AAAA-MM-JJTHH:MM' ; None si illisible."""
    if not s:
        return None
    t = norm(str(s))
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        y, mo, d = m.groups()
    else:
        m = re.search(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", t)
        if m:
            d, mo, y = m.groups()
        else:
            m = re.search(r"(\d{1,2})(?:er)?\s+([a-z]+)\s+(\d{4})", t)
            if not m or not month_number(m.group(2)):
                return None
            d, mo, y = m.group(1), month_number(m.group(2)), m.group(3)
    tm = re.search(r"(?<!\d)(\d{1,2})\s*(?:h|:)\s*(\d{2})?", t[m.end():])
    try:
        if tm:
            dt = datetime(int(y), int(mo), int(d), int(tm.group(1)), int(tm.group(2) or 0))
            return dt.strftime("%Y-%m-%dT%H:%M")
        return datetime(int(y), int(mo), int(d)).strftime("%Y-%m-%d")
    except ValueError:
        return None


def to_days(value, excerpt: str | None = None) -> int | None:
    """'16 mois' -> 480 ; 16 avec l'extrait « SEIZE MOIS » -> 480 ; 90 -> 90. Évite de lire des mois comme des jours."""
    if value is None:
        return None
    mult = {"jour": 1, "mois": 30, "semaine": 7, "an": 365, "annee": 365}
    if isinstance(value, str):
        m = re.search(r"\(?(\d+(?:[.,]\d+)?)\)?\s*(?:\([^)]*\)\s*)?(?:[a-z\- ]{0,25}?)\b(jours?|mois|semaines?|ans?|annees?)\b", norm(value))
        if m:
            return int(round(float(m.group(1).replace(",", ".")) * mult[m.group(2).rstrip("s") if m.group(2) != "mois" else "mois"]))
    n = to_number(value)
    if n is None:
        return None
    ex = norm(excerpt or "")
    if re.search(r"\bmois\b", ex) and not re.search(r"\bjours?\b", ex) and n <= 60:
        return int(round(n * 30))
    if re.search(r"\bsemaines?\b", ex) and not re.search(r"\bjours?\b", ex) and n <= 104:
        return int(round(n * 7))
    return int(round(n))


_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def clean_text(s: str | None) -> str:
    """Retire les caractères de contrôle (NULL, \\x0b...) que les PDF laissent parfois et que XML/Word refusent."""
    return _BAD_XML.sub("", s or "")
