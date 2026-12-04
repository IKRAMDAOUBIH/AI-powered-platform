"""Conversion des appels d'offres du module A vers le schéma M7.

Deux formats sont reconnus (lecture seule des fichiers JSON du module A,
transmis par l'API) :

* échantillon : id, title, buyer, region, type, estimated_budget, deadline (AAAA-MM-JJ)…
* scraping live : reference, title, buyer, execution_location, deadline
  (ex. « Jeu 07 Jan 2027 11:00 »), url, dce_url, …, enrichi par `id`, `type`,
  `domain`, `region` (liste), `relevance_score`, `status`.
"""

import re
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError

from app.schemas import TenderCreate

_MONTHS = {
    "jan": 1, "janv": 1, "janvier": 1,
    "fev": 2, "fevr": 2, "fevrier": 2,
    "mar": 3, "mars": 3,
    "avr": 4, "avril": 4,
    "mai": 5,
    "jun": 6, "juin": 6,
    "jul": 7, "juil": 7, "juillet": 7,
    "aou": 8, "aout": 8,
    "sep": 9, "sept": 9, "septembre": 9,
    "oct": 10, "octobre": 10,
    "nov": 11, "novembre": 11,
    "dec": 12, "decembre": 12,
}

_VALID_TYPES = {"travaux", "fournitures", "services"}

# Champs du module A conservés tels quels dans `extra` (information, non modélisée).
_EXTRA_KEYS = (
    "full_title", "publication_date", "submission_deadline", "response_method",
    "provisional_deposit", "avis_url", "dce_size",
)


def _strip_accents(value: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", value) if unicodedata.category(c) != "Mn"
    )


def parse_deadline(raw: Any) -> datetime | None:
    """Accepte AAAA-MM-JJ, ISO 8601 ou « Jeu 07 Jan 2027 11:00 ». Retourne UTC ou None."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None

    # ISO 8601 (avec ou sans heure)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    # Format français du portail : « Jeu 07 Jan 2027 11:00 »
    cleaned = _strip_accents(text).lower().replace(".", " ")
    match = re.search(
        r"(\d{1,2})\s+([a-z]+)\s+(\d{4})(?:\s+(\d{1,2})[:h](\d{2}))?", cleaned
    )
    if not match:
        return None
    day, month_name, year, hour, minute = match.groups()
    month = _MONTHS.get(month_name)
    if month is None:
        return None
    try:
        return datetime(
            int(year), month, int(day), int(hour or 0), int(minute or 0), tzinfo=timezone.utc
        )
    except ValueError:
        return None


def _as_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        parts = [str(v).strip() for v in value if str(v).strip()]
        return ", ".join(parts) or None
    text = str(value).strip()
    return text or None


def _as_budget(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        amount = Decimal(str(value).replace(" ", "").replace(",", "."))
    except InvalidOperation:
        return None
    return amount if amount >= 0 else None


def map_module_a_item(
    item: dict[str, Any],
) -> tuple[TenderCreate, list[str], dict[str, Any]]:
    """Retourne le `TenderCreate`, les avertissements et les champs `extra`.

    Lève `ValueError` si l'élément est inexploitable (référence ou titre absent).
    """
    warnings: list[str] = []

    reference = _as_text(item.get("reference")) or _as_text(item.get("id"))
    if not reference:
        raise ValueError("Référence absente (champs « reference » ou « id »).")
    title = _as_text(item.get("title"))
    if not title:
        raise ValueError("Titre absent.")

    raw_type = _as_text(item.get("type"))
    tender_type = raw_type.lower() if raw_type and raw_type.lower() in _VALID_TYPES else None
    if raw_type and tender_type is None:
        warnings.append(f"Type « {raw_type} » non reconnu : ignoré.")

    raw_deadline = item.get("deadline") or item.get("submission_deadline")
    deadline = parse_deadline(raw_deadline)
    if raw_deadline and deadline is None:
        warnings.append(f"Date limite illisible (« {raw_deadline} ») : conservée en texte seulement.")

    budget = _as_budget(item.get("estimated_budget"))
    if item.get("estimated_budget") not in (None, "") and budget is None:
        warnings.append("Budget estimé illisible : ignoré.")

    score = item.get("relevance_score")
    try:
        score = None if score is None else float(score)
    except (TypeError, ValueError):
        score = None
        warnings.append("Score de pertinence illisible : ignoré.")
    if score is not None and not 0 <= score <= 100:
        warnings.append("Score de pertinence hors de [0, 100] : ignoré.")
        score = None

    extra = {k: item[k] for k in _EXTRA_KEYS if item.get(k) not in (None, "")}

    try:
        tender = TenderCreate(
            reference=reference,
            title=title,
            buyer=_as_text(item.get("buyer")),
            region=_as_text(item.get("region")),
            execution_location=_as_text(item.get("execution_location")),
            type=tender_type,
            domain=_as_text(item.get("domain")),
            estimated_budget=budget,
            deadline=deadline,
            deadline_text=_as_text(raw_deadline),
            source=_as_text(item.get("source")),
            url=_as_text(item.get("url")),
            dce_url=_as_text(item.get("dce_url")),
            relevance_score=score,
            relevance_label=_as_text(item.get("status")),
        )
    except ValidationError as exc:
        first = exc.errors()[0]
        loc = ".".join(str(p) for p in first["loc"])
        raise ValueError(f"{loc} : {first['msg']}") from exc

    return tender, warnings, extra
