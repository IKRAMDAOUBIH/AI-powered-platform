"""Transforme un fichier déposé par l'entreprise en Justificatif (type, date, montant)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from rapidfuzz import fuzz

from caution import extraire_montant_caution
from dates import date_emission_contextuelle
from ocr import lire_document
from referentiel import Referentiel, normaliser
from schemas import Justificatif


def id_depuis_nom(nom_fichier: str, ref: Referentiel) -> Optional[str]:
    """Convention : « attestation_cnss.pdf » ou « attestation_cnss__2026.pdf »."""
    base = Path(nom_fichier).stem.split("__")[0].strip().lower()
    return base if any(p["id"] == base for p in ref.pieces) else None


def detecter_type(texte: str, ref: Referentiel) -> Optional[str]:
    """Devine le type à partir du début du texte (en-tête du document)."""
    debut = normaliser(texte[:1500])
    meilleur, score_max = None, 0.0
    for p in ref.pieces:
        for syn in p["synonymes"]:
            sc = fuzz.partial_ratio(normaliser(syn), debut)
            if sc > score_max:
                meilleur, score_max = p["id"], sc
    return meilleur if score_max >= ref.parametres["seuil_rapprochement"] else None


def analyser_fichier(contenu: bytes, nom: str, ref: Referentiel,
                     date_limite=None) -> tuple[Optional[Justificatif], str]:
    """Renvoie (Justificatif ou None si type inconnu, méthode de lecture)."""
    texte, methode = lire_document(contenu, nom)
    id_ref = id_depuis_nom(nom, ref) or detecter_type(texte, ref)
    if id_ref is None:
        return None, methode
    montant = None
    if id_ref == "caution_provisoire":
        montant = extraire_montant_caution(texte)
    return Justificatif(
        id_referentiel=id_ref, fichier=nom, texte=texte,
        date_emission=date_emission_contextuelle(texte, date_limite),
        montant_mad=montant,
    ), methode
