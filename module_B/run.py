"""Usage :
  python run.py DCE.zip --pages-only                         # sans LLM : pages, natif/OCR, sections
  python run.py DCE.zip --no-llm --profile profil.json       # règles + tableaux, sans LLM
  python run.py DCE.zip --model llama3.1:8b --profile profil.json --out-dir sortie
Produit : result.json, synthese.md/.docx, bpu.csv/.json, detail_estimatif.csv/.json
"""
import argparse
import json
from datetime import datetime
import logging
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dce", help="ZIP, PDF, DOCX, DOC ou image scannée")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--pages-only", action="store_true")
    ap.add_argument("--no-llm", action="store_true", help="extraction par règles et tableaux uniquement")
    ap.add_argument("--model", default="llama3.1:8b")
    ap.add_argument("--base-url", default="http://localhost:11434/v1")
    ap.add_argument("--api-key", default="ollama")
    ap.add_argument("--profile", help="profil entreprise JSON (voir profil_exemple.json)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tva", type=float, default=0.20)
    ap.add_argument("--csv-sep", default=";")
    ap.add_argument("--csv-decimal", default=",")
    ap.add_argument("--ocr-lang", default="fra+ara")
    ap.add_argument("--now", help="date de référence AAAA-MM-JJ (rejouer l'analyse comme avant la date limite)")
    ap.add_argument("--no-summary", action="store_true", help="pas de paragraphe de résumé rédigé par le LLM")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if a.pages_only:
        from ingest import ingest
        from sections import split_sections
        pages = ingest(Path(a.dce), Path(a.out_dir) / "work", a.ocr_lang)
        print(f"{len(pages)} pages, dont {sum(p.method == 'ocr' for p in pages)} lues par OCR")
        for name, ps in split_sections(pages).items():
            print(f"  {name:6} {len(ps):4} pages")
            files: dict = {}
            for p in ps:
                files.setdefault(p.file, []).append(p.page)
            for f, nums in files.items():
                print(f"           {f} : p.{min(nums)} à p.{max(nums)}")
        return
    from pipeline import analyze
    llm = None
    if not a.no_llm:
        from extract import LLM
        llm = LLM(a.model, a.base_url, a.api_key)
    profile = json.loads(Path(a.profile).read_text(encoding="utf-8")) if a.profile else None
    res = analyze(Path(a.dce), llm, profile, Path(a.out_dir), a.ocr_lang, a.csv_sep, a.csv_decimal, workers=a.workers, tva=a.tva,
                  now=datetime.fromisoformat(a.now) if a.now else None, with_llm_summary=not a.no_summary)
    g = res.gonogo
    s = res.stats
    print(f"{s.pages} pages ({s.pages_ocr} OCR) en {s.duree_s:.0f} s au total (lecture {s.duree_lecture_s:.0f} s, extraction LLM {s.duree_llm_s:.0f} s) ; "
          f"BPU : {len(res.bpu)} lignes ({s.bpu_methode})")
    print(f"Décision : {g.decision} — score {g.score}/100" + ("" if g.profil_utilise else " (indicatif, sans profil)"))
    for al in res.alertes:
        print("  !", al)
    print(f"Sorties dans {a.out_dir}/")


if __name__ == "__main__":
    main()
