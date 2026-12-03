"""Contrôles sur l'ensemble du dossier : documents d'annulation/report, dates contradictoires, mots ≠ chiffres."""
from __future__ import annotations
import re
from ingest import Page
from util import norm, to_iso

EVENTS = [
    ("annulation", r"d[ée]cision d.annulation|avis d.annulation|annulation de l.appel d.offres"),
    ("report", r"avis de report|report de la (?:date|s[ée]ance)|ajournement"),
    ("rectificatif", r"avis rectificatif|erratum|additif|modificatif|rectificatif"),
]
_U = {"zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9,
      "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16}
_T = {"vingt": 20, "vingts": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60}


def fr_to_int(s: str) -> int | None:
    """'quatre-vingt-dix' -> 90 ; None si un mot n'est pas un nombre."""
    toks = [t for t in re.split(r"[\s\-]+", norm(s)) if t and t != "et"]
    if not toks:
        return None
    total = cur = 0
    for t in toks:
        if t in _U:
            cur += _U[t]
        elif t in _T:
            cur = cur - 4 + 80 if t.startswith("vingt") and cur % 10 == 4 and cur >= 4 else cur + _T[t]
        elif t in ("cent", "cents"):
            cur = (cur or 1) * 100
        elif t == "mille":
            total += (cur or 1) * 1000
            cur = 0
        else:
            return None
    return total + cur


def _best_words(words: list[str], from_end: bool) -> tuple[str, int] | None:
    """Plus longue suite de mots (en fin ou en début de liste) qui forme un nombre."""
    n = len(words)
    for k in range(min(n, 6), 0, -1):
        chunk = words[n - k:] if from_end else words[:k]
        v = fr_to_int(" ".join(chunk))
        if v is not None:
            return " ".join(chunk), v
    return None


def words_vs_digits(pages: list[Page]) -> list[str]:
    """« quatre-vingt (< 70) » ou « (16) SEIZE mois » : signale quand mot et chiffre divergent."""
    out, seen = [], set()
    w = r"[A-Za-zÀ-ÿ\-]+"
    for p in pages:
        t = re.sub(r"\s+", " ", p.text)
        cands = []
        for m in re.finditer(rf"((?:{w} ){{1,6}}){{1}}\(\s*(?:[<>≤≥]=?\s*)?(\d{{1,6}})\s*\)", t):
            r = _best_words(m.group(1).split(), True)
            cands.append((r, int(m.group(2))))
        for m in re.finditer(rf"\(\s*(?:[<>≤≥]=?\s*)?(\d{{1,6}})\s*\)\s*((?:{w} ?){{1,6}})", t):
            r = _best_words(m.group(2).split(), False)
            cands.append((r, int(m.group(1))))
        for r, digits in cands:
            if r and r[1] != digits and (r[0], digits) not in seen:
                seen.add((r[0], digits))
                out.append(f"Incohérence texte/chiffre ({p.file} p.{p.page}) : « {r[0]} » = {r[1]} mais le chiffre indiqué est {digits}.")
    return out


def _ref_regex(ref: str | None):
    nums = re.findall(r"\d+", ref or "")
    return re.compile(rf"(?<!\d)0*{int(nums[0])}\s*[/\\]\s*{nums[1]}(?!\d)") if len(nums) >= 2 and nums[0].isdigit() else None


def document_events(pages: list[Page], reference: str | None) -> tuple[list[str], list[str]]:
    """Pages dont le titre annonce une annulation, un report ou un rectificatif. -> (alertes, bloquants)."""
    alerts, blocks, seen = [], [], set()
    rx = _ref_regex(reference)
    for p in pages:
        from sections import _is_title
        head = norm(" ".join(l for l in [l.strip() for l in p.text.splitlines() if l.strip()][:6] if _is_title(l)))
        for kind, pat in EVENTS:
            if re.search(pat, head):
                if (p.file, kind) in seen:
                    continue
                seen.add((p.file, kind))
                same = bool(rx and rx.search(p.text))
                msg = f"Document « {kind} » dans le dossier ({p.file} p.{p.page})"
                if kind == "annulation" and same:
                    blocks.append(msg + " : il vise la référence de ce marché, le marché est annulé.")
                elif kind == "annulation":
                    alerts.append(msg + " : la référence de ce marché n'y figure pas, vérifier qu'il ne concerne pas un autre marché.")
                else:
                    alerts.append(msg + ": peut modifier le dossier ou la date de remise, à lire avant de répondre.")
    return alerts, blocks


def visit_date_conflicts(pages: list[Page]) -> list[str]:
    found: dict[str, list[str]] = {}
    for p in pages:
        for s in re.split(r"(?<=[.;])\s+", re.sub(r"\s*\n\s*", " ", p.text)):
            if "visite" in norm(s) and "lieux" in norm(s) or "visite du site" in norm(s):
                iso = to_iso(s)
                if iso:
                    found.setdefault(iso[:10], []).append(f"{p.file} p.{p.page}")
    if len(found) > 1:
        det = " ; ".join(f"{d} ({', '.join(sorted(set(v)))})" for d, v in sorted(found.items()))
        return [f"Dates de visite des lieux contradictoires : {det}. Vérifier auprès du maître d'ouvrage (visite souvent éliminatoire)."]
    return []


def document_checks(pages: list[Page], data: dict) -> tuple[list[str], list[str]]:
    a, b = document_events(pages, data.get("reference"))
    return a + visit_date_conflicts(pages) + words_vs_digits(pages), b
