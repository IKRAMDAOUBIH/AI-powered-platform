"""Orchestration du module B : fichiers -> pages -> extraction -> BPU -> contrôles -> Go/No-Go -> synthèse -> exports."""
from __future__ import annotations
import logging
import time
from datetime import datetime
from pathlib import Path
from bpu import compute_totaux, extract_bpu
from extract import extract_all, extract_bpu_llm, normalize, validate_lenient, _ligne
from gonogo import evaluate
from ingest import Page, ingest
from rules import fill_missing, find_rules, prefer_verified_rules
from sections import split_sections
from synthese import build
from verify import coherence_alerts, verify_sources

log = logging.getLogger(__name__)


def analyze_pages(pages: list[Page], llm=None, profile: dict | None = None, workers: int = 4, tva: float = 0.20,
                  now: datetime | None = None, caution_pct_range=(0.1, 5.0), with_llm_summary: bool = True,
                  avis: dict | None = None, cache_dir=None):
    t0 = time.time()
    secs = split_sections(pages)
    t_llm = time.time()
    data = extract_all(pages, llm, secs, workers, cache_dir) if llm else {}
    t_llm = time.time() - t_llm
    rule_data = find_rules(pages)
    data = normalize(data)                    # d'abord nettoyer les valeurs du LLM (noms de fichier, exemples recopiés...)
    fill_missing(data, pages, rule_data)      # puis compléter avec les règles
    avis_alerts: list[str] = []
    if avis:                                  # module A : recoupement puis valeurs de secours
        from integration_a import avis_summary, cross_check, fill_from_avis
        avis_alerts = cross_check(data, avis) + fill_from_avis(data, avis)
        data["avis"] = avis_summary(avis)

    b = extract_bpu(pages, secs)              # tableaux > texte > LLM
    if b["methode"] == "aucune" and llm and secs.get("BPU"):
        lines = [_ligne(x) for x in extract_bpu_llm(pages, secs, llm, workers) if isinstance(x, dict)]
        if lines:
            from bpu import split_bpu_de
            b["bpu"], b["detail_estimatif"] = split_bpu_de(lines)
            b["methode"] = "llm"
    data["bpu"], data["detail_estimatif"] = b["bpu"], b["detail_estimatif"]
    totaux, bpu_alerts = compute_totaux(b["detail_estimatif"], tva, b["totaux_doc"])
    bpu_alerts = list(b.get("alertes", [])) + bpu_alerts
    data["totaux_detail_estimatif"] = totaux

    from checks import document_checks
    doc_alerts, data["bloquants_externes"] = document_checks(pages, data)
    data = verify_sources(data, {(p.file, p.page): p.text for p in pages})
    swapped = prefer_verified_rules(data, rule_data)
    alerts = coherence_alerts(data, caution_pct_range) + bpu_alerts + avis_alerts + doc_alerts
    if b["methode"] in ("texte", "llm"):
        alerts.append(f"BPU lu par {b['methode']} (pas de tableau exploitable) : vérifier les lignes et les totaux.")
    blank = [p for p in pages if p.method == "ocr" and not p.text.strip()]
    if blank:
        alerts.append(f"{len(blank)} page(s) scannée(s) sans texte ({blank[0].file} p.{blank[0].page}...) : OCR indisponible ou échoué, "
                      "installer les langues fra et ara de Tesseract. Les champs qui n'étaient que dans ces pages sont absents.")
    if not pages:
        alerts.append("Aucun texte lu : fichiers vides, non pris en charge ou OCR indisponible.")
    if data.pop("_rules_pieces", False):
        alerts.append("Pièces exigées lues dans la structure du RC (règles) : la liste du LLM a été écartée, jugée moins fiable.")
    if swapped:
        alerts.append("Valeur du LLM non vérifiée dans sa page, remplacée par celle des règles : " + ", ".join(swapped) + ".")
    if (data.get("estimation_mad") or {}).get("ttc"):
        alerts.append("Estimation exprimée TTC : la comparer à l'offre TTC (seuils d'offre excessive ou anormalement basse).")
    data["alertes"] = alerts

    data["gonogo"] = evaluate(data, profile, now)
    rel = (avis or {}).get("relevance_score")
    if rel is not None and rel < 70:
        data["gonogo"]["points_attention"].append(f"Module A : pertinence de l'avis {rel:g} % (< 70 %).")
    data["synthese"] = build(data, llm if with_llm_summary else None)
    data["stats"] = {"fichiers": sorted({p.file for p in pages}), "pages": len(pages),
                     "pages_ocr": sum(p.method == "ocr" for p in pages), "duree_s": round(time.time() - t0, 2), "duree_llm_s": round(t_llm, 1),
                     "bpu_methode": b["methode"]}
    return validate_lenient(data)


def analyze(path: Path, llm=None, profile: dict | None = None, out_dir: Path | None = Path("out"), ocr_lang: str = "fra+ara",
            sep: str = ";", decimal: str = ",", **kw):
    t0 = time.time()
    out = Path(out_dir) if out_dir else None
    pages = ingest(Path(path), (out or Path("work")) / "work", ocr_lang)
    t_read = time.time() - t0
    log.info("Lecture : %d pages en %.0f s", len(pages), t_read)
    kw.setdefault("cache_dir", (out / "llm_cache") if out else None)
    res = analyze_pages(pages, llm, profile, **kw)
    res.stats.duree_s = round(time.time() - t0, 2)   # inclut la lecture / OCR
    res.stats.duree_lecture_s = round(t_read, 1)
    if out:
        from export import write_all
        write_all(res, out, sep, decimal)
    return res
