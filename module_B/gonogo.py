"""Recommandation Go/No-Go : score de compatibilité 0-100 %, explicable (chaque facteur est détaillé).

Fonctionne sur le dictionnaire extrait et sur un profil entreprise (dict). Sans profil, le score est
INDICATIF : il ne mesure que la fiabilité de l'analyse, le délai restant et le risque contractuel.
"""
from __future__ import annotations
import re
from datetime import datetime
from difflib import SequenceMatcher
from util import norm

# Poids de base (renormalisés sur les seuls facteurs calculables)
W = {"fiabilite": 10, "delai_remise": 10, "capacite_financiere": 25, "caution": 10,
     "qualifications": 30, "references": 10, "secteur": 10, "risque_contractuel": 15, "budget": 10, "region": 5}
SEUIL_GO, SEUIL_COND, PLAFOND_BLOQUANT = 70, 50, 39


def _v(data: dict, key: str):
    return (data.get(key) or {}).get("value")


def _match(required: str, held: list[str]) -> bool:
    r = norm(required)
    for h in held:
        hn = norm(h)
        if len(hn) >= 3 and (hn in r or r in hn):
            return True
        if SequenceMatcher(None, r, hn).ratio() >= 0.7:
            return True
    return False


def _money(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ") + " MAD"


def evaluate(data: dict, profile: dict | None = None, now: datetime | None = None) -> dict:
    now, profile = now or datetime.now(), profile or None
    F: list[tuple[str, float, str]] = []   # (clé, score, détail)
    blocks, notes = [], []

    # 1. Fiabilité de l'analyse
    keys = ("estimation_mad", "caution_provisoire", "delai_execution_jours", "date_limite_remise", "mode_jugement")
    nodes = [data.get(k) or {} for k in keys] + [{"value": data["pieces"][0]["value"], "verified": all(p.get("verified") for p in data["pieces"])}
                                                   if data.get("pieces") else {}]
    found = [n for n in nodes if n.get("value") is not None]
    ver = [n for n in found if n.get("verified")]
    s = 100 * (0.6 * len(found) / len(nodes) + 0.4 * (len(ver) / len(found) if found else 0))
    s = max(0.0, s - min(30, 10 * len(data.get("alertes") or [])))
    F.append(("fiabilite", s, f"{len(found)}/{len(nodes)} champs clés trouvés, {len(ver)} vérifiés dans leur page ; "
                              f"{len(data.get('alertes') or [])} alerte(s)"))
    incomplete = len(found) < 5
    if len(found) < len(nodes):
        notes.append("Des champs clés sont manquants : relire le DCE avant décision.")
    if any("visite des lieux" in norm(c.get("value") or "") and "obligatoire" in norm(c.get("value") or "")
           for c in data.get("clauses_eliminatoires") or []):
        notes.append("Visite des lieux obligatoire : l'attestation de visite est exigée dans le dossier.")

    # 2. Délai avant la remise des plis
    iso = _v(data, "date_limite_remise")
    if iso:
        try:
            left = (datetime.fromisoformat(iso) - now).total_seconds() / 86400
            if left < 0:
                F.append(("delai_remise", 0, f"date limite dépassée ({iso})"))
                blocks.append(f"Date limite de remise dépassée ({iso}).")
            else:
                s = 30 if left < 3 else 60 if left < 7 else 85 if left < 14 else 100
                F.append(("delai_remise", s, f"{left:.0f} jour(s) avant la remise ({iso})"))
                if left < 7:
                    notes.append(f"Seulement {left:.0f} jour(s) pour préparer l'offre.")
        except ValueError:
            pass

    # 3. Risque contractuel (ne dépend pas du profil)
    clauses = data.get("clauses_eliminatoires") or []
    pen = _v(data, "penalites_retard") or ""
    pcts = [float(x.replace(",", ".")) for x in re.findall(r"(\d+(?:[.,]\d+)?)\s*%", pen)]
    s = 100 - min(40, 8 * len(clauses)) - (15 if pcts and max(pcts) > 10 else 0)
    F.append(("risque_contractuel", max(0, s),
              f"{len(clauses)} clause(s) éliminatoire(s)" + (f", pénalités jusqu'à {max(pcts):g} %" if pcts else "")))
    if pcts and max(pcts) > 10:
        notes.append(f"Plafond de pénalités élevé ({max(pcts):g} %).")
    if (_v(data, "mode_jugement") or {}).get("type") == "mieux_disant":
        notes.append("Jugement au mieux-disant : le mémoire technique pèsera dans la note.")

    # 4. Critères dépendant du profil
    if profile:
        est = _v(data, "estimation_mad")
        ca_min = _v(data, "ca_minimum_mad") if (data.get("ca_minimum_mad") or {}).get("verified") else None
        if _v(data, "ca_minimum_mad") is not None and ca_min is None:
            notes.append("CA minimum annoncé par le modèle mais non retrouvé dans le DCE : ignoré, à vérifier.")
        ca = profile.get("ca_moyen_mad")
        if ca is not None and (est or ca_min):
            if ca_min:
                if ca >= ca_min:
                    F.append(("capacite_financiere", 100, f"CA moyen {_money(ca)} ≥ minimum exigé {_money(ca_min)}"))
                else:
                    F.append(("capacite_financiere", max(0, 100 * ca / ca_min), f"CA moyen {_money(ca)} < minimum exigé {_money(ca_min)}"))
                    blocks.append(f"CA moyen ({_money(ca)}) inférieur au minimum exigé ({_money(ca_min)}).")
            else:
                r = ca / est
                s = 100 if r >= 1 else 75 if r >= 0.5 else 50 if r >= 0.25 else 25
                F.append(("capacite_financiere", s, f"CA moyen = {r:.0%} de l'estimation ({_money(est)})"))
                if s <= 25:
                    notes.append("Marché très supérieur au chiffre d'affaires habituel de l'entreprise.")
        cap, caut = profile.get("capacite_caution_mad"), (_v(data, "caution_provisoire") or {}).get("montant_mad")
        if cap is not None and caut:
            F.append(("caution", 100 if cap >= caut else max(0, 100 * cap / caut),
                      f"caution {_money(caut)} pour une capacité de {_money(cap)}"))
            if cap < caut:
                notes.append("Caution provisoire supérieure à la capacité bancaire déclarée.")
        allq = data.get("qualifications_exigees") or []
        req = [q["value"] for q in allq if q.get("verified")]
        if len(req) < len(allq):
            notes.append(f"{len(allq) - len(req)} qualification(s) citée(s) par le modèle sans preuve dans le DCE : ignorée(s), à vérifier.")
        held = profile.get("agrements") or []
        if req:
            miss = [q for q in req if not _match(q, held)]
            F.append(("qualifications", 100 * (len(req) - len(miss)) / len(req),
                      f"{len(req) - len(miss)}/{len(req)} exigence(s) couverte(s)" + (f" ; manque : {'; '.join(miss)[:200]}" if miss else "")))
            blocks += [f"Qualification/agrément exigé absent du profil : {m[:120]}" for m in miss]
        else:
            F.append(("qualifications", 85, "aucune qualification exigée détectée (à confirmer)"))
        refs, have = _v(data, "references_exigees"), profile.get("references_similaires")
        if refs and have is not None:
            m = re.search(r"\d+", refs)
            need = int(m.group()) if m else 1
            F.append(("references", min(100, 100 * have / need), f"{have} référence(s) similaire(s) pour {need} exigée(s)"))
        sect, objet = profile.get("secteurs") or [], norm(data.get("objet") or "")
        if sect and objet:
            ok = any(t in objet for s_ in sect for t in norm(s_).split() if len(t) >= 4)
            F.append(("secteur", 100 if ok else 40, "objet cohérent avec les secteurs déclarés" if ok else "objet sans lien évident avec les secteurs déclarés"))
            if not ok:
                notes.append("L'objet du marché ne correspond pas clairement aux secteurs de l'entreprise.")
        bmin, bmax = profile.get("budget_min_mad"), profile.get("budget_max_mad")
        if est and (bmin is not None or bmax is not None):
            ok = (bmin is None or est >= bmin) and (bmax is None or est <= bmax)
            F.append(("budget", 100 if ok else 40, f"estimation {_money(est)} " + ("dans" if ok else "hors de") + " la fourchette visée"))
            if not ok:
                notes.append("Estimation hors de la fourchette de budget visée par l'entreprise.")
        regs, tregs = profile.get("regions") or [], (data.get("avis") or {}).get("region") or []
        if regs and tregs:
            ok = any(r in regs for r in tregs)
            F.append(("region", 100 if ok else 50, "région du marché " + ("couverte" if ok else "hors des régions habituelles")))
    else:
        notes.append("Score INDICATIF : aucun profil entreprise fourni (capacités, agréments, références non évalués).")

    blocks += list(data.get("bloquants_externes") or [])
    total_w = sum(W[k] for k, _, _ in F)
    score = round(sum(W[k] * s for k, s, _ in F) / total_w)
    if incomplete:
        score = min(score, SEUIL_GO - 1)
        notes.append("Analyse incomplète (moins de 5 champs clés sur 6, typique d'une analyse sans LLM) : le score est plafonné sous le seuil GO.")
    if blocks:
        score = min(score, PLAFOND_BLOQUANT)
    decision = "GO" if score >= SEUIL_GO else "GO_CONDITIONNEL" if score >= SEUIL_COND else "NO_GO"
    labels = {"fiabilite": "Fiabilité de l'analyse", "delai_remise": "Délai avant remise", "capacite_financiere": "Capacité financière",
              "caution": "Caution provisoire", "qualifications": "Qualifications et agréments", "references": "Références",
              "secteur": "Adéquation sectorielle", "budget": "Budget visé", "region": "Région", "risque_contractuel": "Risque contractuel"}
    return {"score": int(score), "decision": decision, "profil_utilise": bool(profile),
            "facteurs": [{"nom": labels[k], "score": round(s, 1), "poids_pct": round(100 * W[k] / total_w, 1), "detail": d} for k, s, d in F],
            "bloquants": blocks, "points_attention": notes}
