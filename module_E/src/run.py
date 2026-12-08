"""Exécution en ligne de commande, sans API.

python src/run.py --dce data/exemples/agora_rabat/result_module_b.json \
                  --dossier data/exemples/justificatifs_demo --sortie reports/generes [--aujourdhui 2026-10-10]
"""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from dates import parser_date_limite
from feuille_route import generer_feuille_route
from justificatifs import analyser_fichier
from pieces_exigees import charger_sortie_b
from pipeline import construire_checklist
from rapport import generer_docx, generer_pdf
from referentiel import Referentiel

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dce", required=True)
    ap.add_argument("--dossier", required=True)
    ap.add_argument("--sortie", default="reports/generes")
    ap.add_argument("--aujourdhui", default=None)
    ap.add_argument("--tout-au-depot", action="store_true", help="exiger toutes les pièces au dépôt (test)")
    a = ap.parse_args()

    ref = Referentiel.charger()
    dce = charger_sortie_b(a.dce)
    if a.tout_au_depot:
        from evaluation import dce_tout_au_depot
        dce = dce_tout_au_depot(dce)
    limite = parser_date_limite(dce.date_limite_remise.value)
    justifs = []
    for f in sorted(Path(a.dossier).iterdir()):
        if f.is_file():
            j, methode = analyser_fichier(f.read_bytes(), f.name, ref, limite)
            print(f"{f.name:32} lecture={methode:6} type={j.id_referentiel if j else 'INCONNU'}"
                  f" date={j.date_emission if j else '-'} montant={j.montant_mad if j else '-'}")
            if j:
                justifs.append(j)
    rapport = construire_checklist(dce, justifs, ref)
    etapes = generer_feuille_route(rapport, ref, date.fromisoformat(a.aujourdhui) if a.aujourdhui else None)
    out = Path(a.sortie)
    out.mkdir(parents=True, exist_ok=True)
    (out / "rapport.docx").write_bytes(generer_docx(rapport, etapes))
    (out / "rapport.pdf").write_bytes(generer_pdf(rapport, etapes))
    print("Résumé :", rapport.resume)
    for e in etapes[:8]:
        print(f"  {e.ordre}. [{e.urgence}] {e.titre[:70]}  -> {e.echeance}")
    print(f"Rapports écrits dans {out}/")
