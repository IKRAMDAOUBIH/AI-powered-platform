"""Intégration module A -> module B.

Module A (veille) produit des avis JSON (module_b_tenders.json) avec l'URL du DCE mais NE TÉLÉCHARGE PAS le DCE.
Ce fichier : lit ces avis, retrouve le DCE déjà téléchargé dans un dossier, lance l'analyse B avec le profil
entreprise du module A, recoupe les valeurs de l'avis avec celles du DCE, et écrit un résumé de lot.

  python integration_a.py --tenders ../module_A/data/processed/module_b_tenders.json \
      --company ../module_A/data/company_profile.json --dce-dir dce --out-dir sortie --no-llm
Le DCE de chaque avis doit être dans dce/ sous le nom <refConsultation>.zip|pdf (ou <référence>.zip, ou un dossier du même nom).
"""
from __future__ import annotations
import argparse
import json
import logging
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from util import norm, to_iso, to_number

log = logging.getLogger(__name__)
AVIS_FILE = "avis portail (module A)"
EXTS = (".zip", ".pdf", ".docx", ".doc", ".tif", ".tiff", ".png", ".jpg", ".jpeg")


def safe_id(s) -> str:
    """'91/2026/DR9/C' -> '91_2026_DR9_C' (sûr pour un nom de fichier, une URL d'API, un tender_id)."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(s or "")).strip("_")[:64] or "sans_id"


def ref_consultation(t: dict) -> str | None:
    for k in ("url", "dce_url", "avis_url"):
        v = parse_qs(urlparse(t.get(k) or "").query).get("refConsultation")
        if v:
            return v[0]
    return None


def tender_key(t: dict) -> str:
    """Identifiant stable : refConsultation du portail (unique), sinon id/référence assainis."""
    return ref_consultation(t) or safe_id(t.get("id") or t.get("reference"))


def load_tenders(path: Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("module_b_tenders.json doit contenir une liste d'avis")
    return data


def profile_from_a(p: dict) -> dict:
    """company_profile.json (module A) -> profil du Go/No-Go (module B). Références et capacité de caution : absentes chez A."""
    return {"raison_sociale": p.get("name"), "capital_mad": p.get("capital"), "ca_moyen_mad": p.get("annual_turnover"),
            "agrements": list(p.get("qualifications") or []),
            "secteurs": list(p.get("domains") or []) + list(p.get("qualifications") or []),
            "regions": list(p.get("regions") or []), "budget_min_mad": p.get("min_budget"), "budget_max_mad": p.get("max_budget")}


def avis_summary(t: dict) -> dict:
    keys = ("id", "reference", "domain", "type", "region", "execution_location", "publication_date", "submission_deadline",
            "response_method", "url", "dce_url", "avis_url", "dce_size", "relevance_score", "status")
    return {**{k: t.get(k) for k in keys}, "ref_consultation": ref_consultation(t)}


def _node(v, conf: float = 0.7) -> dict:
    return {"value": v, "file": AVIS_FILE, "page": None, "excerpt": None, "confidence": conf}


def _caution_amount(t: dict) -> float | None:
    return to_number(t.get("provisional_deposit"))


def cross_check(data: dict, t: dict) -> list[str]:
    """Écarts entre le DCE (extrait par B) et l'avis du portail (module A)."""
    out = []
    a_ref, d_ref = t.get("reference"), data.get("reference")
    if a_ref and d_ref and norm(a_ref).replace(" ", "") not in norm(d_ref).replace(" ", "") \
            and norm(d_ref).replace(" ", "") not in norm(a_ref).replace(" ", ""):
        out.append(f"Référence du DCE ({d_ref}) ≠ avis portail ({a_ref}) : vérifier que le DCE correspond à l'avis.")
    a_dl, d_dl = to_iso(t.get("submission_deadline")), (data.get("date_limite_remise") or {}).get("value")
    if a_dl and d_dl and a_dl[:10] != d_dl[:10]:
        out.append(f"Date limite du DCE ({d_dl}) ≠ avis portail ({a_dl}) : report ou erratum possible, vérifier.")
    a_c, d_c = _caution_amount(t), ((data.get("caution_provisoire") or {}).get("value") or {}).get("montant_mad")
    if a_c and d_c and abs(a_c - d_c) > 1:
        out.append(f"Caution du DCE ({d_c:,.2f}) ≠ avis portail ({a_c:,.2f}) MAD : risque de rejet, vérifier.")
    a_e, d_e = t.get("estimated_budget"), (data.get("estimation_mad") or {}).get("value")
    if a_e and d_e:
        r = d_e / a_e
        if abs(r - 1) > 0.01 and abs(r * 1.2 - 1) > 0.01 and abs(r / 1.2 - 1) > 0.01:   # tolérance HT/TTC à 20 %
            out.append(f"Estimation du DCE ({d_e:,.2f}) ≠ avis portail TTC ({a_e:,.2f}), et pas un simple écart HT/TTC.")
    return out


def fill_from_avis(data: dict, t: dict) -> list[str]:
    """Valeurs de secours issues de l'avis quand le DCE n'a rien donné (marquées avec la source « avis »)."""
    notes = []
    for k, v in (("reference", t.get("reference")), ("acheteur", t.get("buyer")), ("objet", t.get("title"))):
        if v and not data.get(k):
            data[k] = v
    if t.get("estimated_budget") and (data.get("estimation_mad") or {}).get("value") is None:
        data["estimation_mad"] = _node(float(t["estimated_budget"]))
        notes.append("Estimation reprise de l'avis du portail (montant TTC, non retrouvé dans le DCE).")
    c = _caution_amount(t)
    if c and ((data.get("caution_provisoire") or {}).get("value") or {}).get("montant_mad") is None:
        data["caution_provisoire"] = _node({"montant_mad": c, "validite_jours": None})
    dl = to_iso(t.get("submission_deadline"))
    if dl and not (data.get("date_limite_remise") or {}).get("value"):
        data["date_limite_remise"] = _node(dl)
    return notes


def find_dce(t: dict, dce_dir: Path) -> Path | None:
    names = [n for n in (ref_consultation(t), safe_id(t.get("reference")), safe_id(t.get("id"))) if n]
    for n in names:
        d = Path(dce_dir) / n
        if d.is_dir():
            return d
        for ext in EXTS:
            for cand in (Path(dce_dir) / f"{n}{ext}", Path(dce_dir) / f"{n}{ext.upper()}"):
                if cand.is_file():
                    return cand
    return None


def analyze_tender(t: dict, dce_path: Path, llm=None, company_a: dict | None = None, out_root: Path = Path("sortie"), **kw):
    from pipeline import analyze
    return analyze(dce_path, llm, profile_from_a(company_a) if company_a else None, Path(out_root) / tender_key(t), avis=t, **kw)


SUMMARY_COLS = ["cle", "reference", "acheteur", "statut", "decision", "score", "pertinence_module_a", "alertes", "lignes_bpu", "dce_url"]


def run_batch(tenders: list[dict], dce_dir: Path, company_a: dict | None, llm, out_dir: Path, min_relevance: float = 0,
              **kw) -> list[dict]:
    from export import write_csv
    rows = []
    for t in tenders:
        row = {"cle": tender_key(t), "reference": t.get("reference"), "acheteur": t.get("buyer"), "statut": "", "decision": None,
               "score": None, "pertinence_module_a": t.get("relevance_score"), "alertes": None, "lignes_bpu": None, "dce_url": t.get("dce_url")}
        if (t.get("relevance_score") or 0) < min_relevance:
            row["statut"] = "IGNORE_PERTINENCE"
        elif not (dce := find_dce(t, dce_dir)):
            row["statut"] = "DCE_MANQUANT"
        else:
            try:
                res = analyze_tender(t, dce, llm, company_a, out_dir, **kw)
                row.update(statut="ANALYSE", decision=res.gonogo.decision, score=res.gonogo.score,
                           alertes=len(res.alertes), lignes_bpu=len(res.bpu))
            except Exception as e:  # noqa: BLE001 - un DCE défaillant ne bloque pas le lot
                log.exception("Échec %s", row["cle"])
                row.update(statut=f"ERREUR: {str(e)[:80]}")
        rows.append(row)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    write_csv(rows, Path(out_dir) / "resume_lot.csv", SUMMARY_COLS)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tenders", required=True, help="module_b_tenders.json produit par le module A")
    ap.add_argument("--company", help="company_profile.json du module A")
    ap.add_argument("--dce-dir", default="dce")
    ap.add_argument("--out-dir", default="sortie")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--model", default="llama3.1:8b")
    ap.add_argument("--base-url", default="http://localhost:11434/v1")
    ap.add_argument("--api-key", default="ollama")
    ap.add_argument("--min-relevance", type=float, default=0, help="n'analyser que les avis dont la pertinence A est >= ce seuil")
    ap.add_argument("--only", help="clé d'un seul avis (refConsultation ou référence assainie)")
    ap.add_argument("--workers", type=int, default=1, help="appels LLM en parallèle (1 recommandé avec un modèle local)")
    ap.add_argument("--now", help="date de référence AAAA-MM-JJ (rejouer l'analyse comme avant la date limite)")
    ap.add_argument("--no-summary", action="store_true", help="pas de paragraphe de résumé rédigé par le LLM")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    tenders = load_tenders(Path(a.tenders))
    if a.only:
        tenders = [t for t in tenders if a.only in (tender_key(t), safe_id(t.get("reference")), safe_id(t.get("id")))]
    company = json.loads(Path(a.company).read_text(encoding="utf-8")) if a.company else None
    llm = None
    if not a.no_llm:
        from extract import LLM
        llm = LLM(a.model, a.base_url, a.api_key)
    from datetime import datetime
    rows = run_batch(tenders, Path(a.dce_dir), company, llm, Path(a.out_dir), a.min_relevance, workers=a.workers,
                     now=datetime.fromisoformat(a.now) if a.now else None, with_llm_summary=not a.no_summary)
    for r in rows:
        print(f"{r['cle']:>10}  {r['reference'] or '':<26} {r['statut']:<14} {r['decision'] or '':<16} {r['score'] if r['score'] is not None else ''}")
    missing = [r for r in rows if r["statut"] == "DCE_MANQUANT"]
    if missing:
        print(f"\n{len(missing)} DCE à télécharger depuis le portail (voir dce_url dans resume_lot.csv), à placer dans {a.dce_dir}/<cle>.zip")


if __name__ == "__main__":
    main()
