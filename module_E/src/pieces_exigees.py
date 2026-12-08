"""E.1 — Liste des pièces exigées, construite à partir de la sortie du module B.

Règle d'acceptation : toute pièce exigée par le DCE apparaît dans la liste.
Une pièce non reconnue par le référentiel n'est jamais supprimée : id_referentiel = None.
"""
from __future__ import annotations

import json
from pathlib import Path

from referentiel import Referentiel
from schemas import DCEEntree, PieceExigee


def charger_sortie_b(chemin: str | Path) -> DCEEntree:
    return DCEEntree.model_validate(json.loads(Path(chemin).read_text(encoding="utf-8")))


def lister_pieces_exigees(dce: DCEEntree, ref: Referentiel) -> list[PieceExigee]:
    resultat: list[PieceExigee] = []

    for sp in dce.pieces:
        if sp.value is None:
            continue
        id_ref, score = ref.rapprocher(sp.value.intitule)
        resultat.append(PieceExigee(
            intitule_dce=sp.value.intitule,
            dossier=sp.value.dossier,
            obligatoire=sp.value.obligatoire,
            quand=sp.value.quand,
            id_referentiel=id_ref,
            score_rapprochement=score,
            source_fichier=sp.file,
            source_page=sp.page,
            source_extrait=sp.excerpt,
        ))

    # Les qualifications / agréments exigés deviennent des pièces du dossier technique.
    for sq in dce.qualifications_exigees:
        if not sq.value:
            continue
        resultat.append(PieceExigee(
            intitule_dce=sq.value, dossier="technique", obligatoire=True, quand="depot",
            id_referentiel="certificat_qualification", score_rapprochement=100.0,
            source_fichier=sq.file, source_page=sq.page, source_extrait=sq.excerpt,
        ))
    return resultat
