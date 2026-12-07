"""E.2 — Référentiel des pièces attendues et rapprochement avec les intitulés du DCE."""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from rapidfuzz import fuzz

DOSSIER_REF = Path(__file__).resolve().parent.parent / "data" / "referentiels"


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, sans ponctuation, espaces simples."""
    texte = unicodedata.normalize("NFKD", texte or "")
    texte = "".join(c for c in texte if not unicodedata.combining(c)).lower()
    texte = re.sub(r"[^a-z0-9]+", " ", texte)
    return re.sub(r"\s+", " ", texte).strip()


@dataclass
class Referentiel:
    version: str
    pieces: list[dict]
    parametres: dict

    @classmethod
    def charger(cls, dossier: Path = DOSSIER_REF) -> "Referentiel":
        pieces = json.loads((dossier / "pieces.json").read_text(encoding="utf-8"))
        params = json.loads((dossier / "parametres.json").read_text(encoding="utf-8"))
        return cls(version=pieces["version"], pieces=pieces["pieces"], parametres=params)

    def piece(self, id_ref: str) -> dict:
        return next(p for p in self.pieces if p["id"] == id_ref)

    def duree_validite(self, id_ref: str) -> Optional[int]:
        regle = self.parametres["validites_jours"].get(id_ref)
        return None if regle is None else regle["jours"]

    def rapprocher(self, intitule: str) -> tuple[Optional[str], float]:
        """Renvoie (id de la pièce du référentiel, score 0-100) ou (None, meilleur score).

        partial_ratio : un synonyme court (« cnss ») est cherché à l'intérieur d'un intitulé long.
        """
        texte = normaliser(intitule)
        meilleur_id, meilleur_score = None, 0.0
        for p in self.pieces:
            for syn in p["synonymes"]:
                score = fuzz.partial_ratio(normaliser(syn), texte)
                if score > meilleur_score:
                    meilleur_id, meilleur_score = p["id"], score
        if meilleur_score >= self.parametres["seuil_rapprochement"]:
            return meilleur_id, meilleur_score
        return None, meilleur_score
