"""Extraction et normalisation des dates (texte OCR ou saisi)."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Optional

MOIS = {
    "janvier": 1, "fevrier": 2, "février": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "août": 8, "septembre": 9, "octobre": 10, "novembre": 11,
    "decembre": 12, "décembre": 12,
}

_NUM = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b")          # 12/03/2026
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")                           # 2026-03-12
_LETTRES = re.compile(r"\b(\d{1,2})(?:er)?\s+(" + "|".join(MOIS) + r")\s+(\d{4})\b", re.IGNORECASE)


def _construire(a: int, m: int, j: int) -> Optional[date]:
    try:
        return date(a, m, j)
    except ValueError:
        return None


def extraire_dates(texte: str) -> list[date]:
    """Toutes les dates valides trouvées dans le texte, dans l'ordre d'apparition, sans doublon."""
    trouvees: list[tuple[int, date]] = []
    for m in _NUM.finditer(texte):
        d = _construire(int(m[3]), int(m[2]), int(m[1]))
        if d:
            trouvees.append((m.start(), d))
    for m in _ISO.finditer(texte):
        d = _construire(int(m[1]), int(m[2]), int(m[3]))
        if d:
            trouvees.append((m.start(), d))
    for m in _LETTRES.finditer(texte):
        d = _construire(int(m[3]), MOIS[m[2].lower()], int(m[1]))
        if d:
            trouvees.append((m.start(), d))
    vues, resultat = set(), []
    for _, d in sorted(trouvees):
        if d not in vues:
            vues.add(d)
            resultat.append(d)
    return resultat


def date_emission_probable(texte: str, date_limite: date) -> Optional[date]:
    """Heuristique de départ : la date la plus récente qui ne dépasse pas la date limite.
    À affiner avec l'OCR (repérer « délivrée le », « fait à ... le »)."""
    candidates = [d for d in extraire_dates(texte) if d <= date_limite]
    return max(candidates) if candidates else None


def parser_date_limite(valeur: Optional[str]) -> Optional[date]:
    """Date limite du module B : ISO 8601 « AAAA-MM-JJ[THH:MM] »."""
    if not valeur:
        return None
    try:
        return datetime.fromisoformat(valeur).date()
    except ValueError:
        return None


_CONTEXTE = re.compile(
    r"(d[ée]livr[ée]e?\s+le|d[ée]livr[ée]e?\s+en\s+date\s+du|en\s+date\s+du|"
    r"date\s+d['’]?[ée]mission|[ée]tablie?\s+le|fait\s+[àa]\s+[\w\- ]{2,30}?\s+le)",
    re.IGNORECASE)


def date_emission_contextuelle(texte: str, date_limite: Optional[date] = None) -> Optional[date]:
    """Cherche une date juste après « délivrée le », « fait à X le », « date d'émission »...
    Sinon retombe sur l'heuristique : la date la plus récente <= date limite."""
    for m in _CONTEXTE.finditer(texte):
        extrait = texte[m.end(): m.end() + 40]
        ds = extraire_dates(extrait)
        if ds:
            return ds[0]
    if date_limite is not None:
        return date_emission_probable(texte, date_limite)
    ds = extraire_dates(texte)
    return max(ds) if ds else None
