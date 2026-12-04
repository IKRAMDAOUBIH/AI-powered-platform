"""Traçabilité et contrôles de cohérence (étapes 6 et 7). Bibliothèque standard uniquement."""
from __future__ import annotations
from difflib import SequenceMatcher
from util import norm, to_iso


def excerpt_in_page(excerpt: str | None, page_text: str, threshold: float = 0.85) -> bool:
    """Vrai si l'extrait cité apparaît (à de petites différences OCR près) dans la page."""
    e, t = norm(excerpt or ""), norm(page_text)
    if len(e) < 8:
        return False
    if e in t:
        return True
    w = len(e)
    step = max(1, w // 4)
    best = max((SequenceMatcher(None, e, t[i:i + w]).ratio() for i in range(0, max(1, len(t) - w + 1), step)), default=0)
    return best >= threshold


def verify_sources(data: dict, pages_by_key: dict[tuple[str, int], str]) -> dict:
    """Marque chaque champ 'verified' si son extrait est retrouvé dans (fichier, page) ; baisse la confiance sinon."""
    normed: dict = {}

    def relocate(excerpt, file):
        """Extrait cité à la mauvaise page : on le cherche (texte exact) dans les autres pages, même fichier d'abord."""
        e = norm(excerpt or "")
        if len(e) < 12:
            return None
        if not normed:
            normed.update({k: norm(v) for k, v in pages_by_key.items()})
        hits = [k for k, t in normed.items() if e in t]
        return ([k for k in hits if k[0] == file] or hits or [None])[0]

    def check(node):
        if isinstance(node, dict) and "excerpt" in node and "page" in node:
            if str(node.get("file") or "").startswith("avis"):   # donnée structurée du portail (module A)
                node["verified"] = node.get("value") is not None
                return
            if node.get("value") is None and not node.get("excerpt"):
                node["verified"] = False
                return
            txt = pages_by_key.get((node.get("file"), node.get("page")))
            if txt is None:  # fichier non précisé : on cherche la page dans tous les fichiers
                cands = [v for (f, p), v in pages_by_key.items() if p == node.get("page")]
                ok = any(excerpt_in_page(node.get("excerpt"), c) for c in cands)
            else:
                ok = excerpt_in_page(node.get("excerpt"), txt)
            node["verified"] = ok
            if not ok:
                k = relocate(node.get("excerpt"), node.get("file"))
                if k:
                    node["file"], node["page"], node["verified"] = k[0], k[1], True
                else:
                    node["confidence"] = min(float(node.get("confidence") or 0), 0.3)
        elif isinstance(node, dict):
            for v in node.values():
                check(v)
        elif isinstance(node, list):
            for v in node:
                check(v)
    check(data)
    return data


def _unverified(node, path="") -> list[str]:
    found = []
    if isinstance(node, dict):
        if "verified" in node and node.get("value") is not None and not node["verified"]:
            found.append(path)
        else:
            for k, v in node.items():
                if k != "autres_champs":     # champs hors schéma : conservés mais non contrôlés
                    found += _unverified(v, k if not path else path)
    elif isinstance(node, list):
        for v in node:
            found += _unverified(v, path)
    return found


def coherence_alerts(data: dict, caution_pct_range: tuple[float, float] = (0.1, 5.0)) -> list[str]:
    """Contrôles simples. La plage de caution est un PARAMÈTRE à valider contre le texte réglementaire en vigueur."""
    alerts = []
    est = (data.get("estimation_mad") or {}).get("value")
    caut = ((data.get("caution_provisoire") or {}).get("value") or {}).get("montant_mad")
    if est and caut:
        pct = 100 * caut / est
        lo, hi = caution_pct_range
        if not lo <= pct <= hi:
            alerts.append(f"Caution de {pct:.2f} % de l'estimation : hors de la plage plausible [{lo}; {hi}] %, à vérifier.")
    delai = (data.get("delai_execution_jours") or {}).get("value")
    if delai is not None and delai <= 0:
        alerts.append("Délai d'exécution nul ou négatif.")
    date = (data.get("date_limite_remise") or {}).get("value")
    if not date:
        alerts.append("Date limite de remise des plis non trouvée.")
    elif not to_iso(date):
        alerts.append(f"Date limite de remise illisible : {date!r}.")
    for l in data.get("detail_estimatif") or []:
        q, pu, m = l.get("quantite"), l.get("prix_unitaire"), l.get("montant_ht")
        if q is not None and pu is not None and m is not None and abs(q * pu - m) > max(1.0, 0.005 * abs(m)):
            alerts.append(f"Détail estimatif ligne {l.get('numero')} : quantité × prix ({q * pu:,.2f}) ≠ montant ({m:,.2f}).")
    bad = sorted(set(_unverified(data)))
    if bad:
        alerts.append("Extraits non retrouvés dans la page citée (à relire) : " + ", ".join(bad) + ".")
    return alerts
