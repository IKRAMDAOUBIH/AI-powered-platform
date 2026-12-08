"""E.7 — Évaluation sur des dossiers volontairement incomplets / périmés.

On génère N dossiers avec des défauts connus (vérité terrain), on exécute le module,
puis on mesure rappel et précision sur les pièces défectueuses.

Usage :  python src/evaluation.py [N] [graine]
"""
from __future__ import annotations

import json
import random
import sys
from datetime import timedelta
from pathlib import Path

from dates import parser_date_limite
from pieces_exigees import charger_sortie_b, lister_pieces_exigees
from pipeline import construire_checklist
from referentiel import Referentiel
from schemas import DCEEntree, Justificatif

RACINE = Path(__file__).resolve().parent.parent
EXEMPLE_B = RACINE / "data" / "exemples" / "agora_rabat" / "result_module_b.json"
PIECES_AVEC_DATE_CONTROLEE = {"attestation_fiscale", "attestation_cnss"}  # durée paramétrée


def dce_tout_au_depot(dce: DCEEntree) -> DCEEntree:
    """Variante du DCE où toutes les pièces sont exigées au dépôt (cas fréquent hors art. 43)."""
    copie = dce.model_copy(deep=True)
    for sp in copie.pieces:
        if sp.value:
            sp.value.quand = "depot"
    return copie


def generer_cas(dce: DCEEntree, ref: Referentiel, rng: random.Random,
                p_manquante=0.2, p_expiree=0.3, p_caution_basse=0.3):
    """Renvoie (justificatifs, defauts_reels : set[id])."""
    limite = parser_date_limite(dce.date_limite_remise.value)
    montant = dce.caution_provisoire.value.montant_mad
    ids = sorted({p.id_referentiel for p in lister_pieces_exigees(dce, ref) if p.id_referentiel})
    justifs, defauts = [], set()
    for id_ref in ids:
        if rng.random() < p_manquante:
            defauts.add(id_ref)
            continue
        j = Justificatif(id_referentiel=id_ref)
        if id_ref in PIECES_AVEC_DATE_CONTROLEE:
            if rng.random() < p_expiree:
                j.date_emission = limite - timedelta(days=365 + rng.randint(1, 200))
                defauts.add(id_ref)
            else:
                j.date_emission = limite - timedelta(days=rng.randint(1, 360))
        elif ref.piece(id_ref)["date_requise"]:
            j.date_emission = limite - timedelta(days=rng.randint(1, 60))
        if id_ref == "caution_provisoire":
            if rng.random() < p_caution_basse:
                j.montant_mad = montant - rng.choice([1000, 10000, 50000])
                defauts.add(id_ref)
            else:
                j.montant_mad = montant
        justifs.append(j)
    return justifs, defauts


def evaluer(n: int = 30, graine: int = 42, sauvegarder: Path | None = None) -> dict:
    ref = Referentiel.charger()
    dce = dce_tout_au_depot(charger_sortie_b(EXEMPLE_B))
    rng = random.Random(graine)
    vp = fp = fn = 0
    cas_sauves = []
    for i in range(n):
        justifs, reels = generer_cas(dce, ref, rng)
        rapport = construire_checklist(dce, justifs, ref)
        predits = {l.piece.id_referentiel for l in rapport.lignes_depot
                   if l.statut in ("manquante", "a_corriger") and l.piece.id_referentiel}
        vp += len(reels & predits)
        fp += len(predits - reels)
        fn += len(reels - predits)
        cas_sauves.append({"cas": i, "defauts_reels": sorted(reels), "defauts_detectes": sorted(predits),
                           "justificatifs": [j.model_dump(mode="json") for j in justifs]})
    rappel = vp / (vp + fn) if vp + fn else 1.0
    precision = vp / (vp + fp) if vp + fp else 1.0
    res = {"dossiers": n, "graine": graine, "defauts_injectes": vp + fn, "detectes": vp,
           "faux_positifs": fp, "manques": fn, "rappel": round(rappel, 4), "precision": round(precision, 4)}
    if sauvegarder:
        sauvegarder.mkdir(parents=True, exist_ok=True)
        (sauvegarder / "cas_generes.json").write_text(
            json.dumps({"resultat": res, "cas": cas_sauves}, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    graine = int(sys.argv[2]) if len(sys.argv) > 2 else 42
    print(json.dumps(evaluer(n, graine, RACINE / "data" / "tests_incomplets"), ensure_ascii=False, indent=2))
