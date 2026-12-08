"""E.3 — Présence et validité des pièces par rapport à la date limite de remise.

statut = manquant        si aucun justificatif
       = date_illisible  si la pièce exige une date et qu'elle n'a pas été lue
       = sans_regle      si la durée de validité n'est pas paramétrée
       = valide          si date_emission + durée >= date_limite
       = expire          sinon
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from referentiel import Referentiel
from schemas import ControleValidite, Justificatif


def verifier_validite(id_ref: str, justificatif: Optional[Justificatif],
                      date_limite: Optional[date], ref: Referentiel) -> ControleValidite:
    if justificatif is None:
        return ControleValidite(statut="manquant", motif="Aucun justificatif fourni")

    if not ref.piece(id_ref)["date_requise"]:
        return ControleValidite(statut="valide", date_emission=justificatif.date_emission,
                                motif="Présence vérifiée (pas de contrôle de date pour cette pièce)")

    if justificatif.date_emission is None:
        return ControleValidite(statut="date_illisible", motif="Date d'émission non lue : vérifier à la main")

    duree = ref.duree_validite(id_ref)
    if duree is None:
        return ControleValidite(statut="sans_regle", date_emission=justificatif.date_emission,
                                motif="Durée de validité non paramétrée (parametres.json)")

    if date_limite is None:
        return ControleValidite(statut="date_illisible", date_emission=justificatif.date_emission,
                                motif="Date limite de remise inconnue (sortie du module B)")

    expiration = justificatif.date_emission + timedelta(days=duree)
    if expiration >= date_limite:
        return ControleValidite(statut="valide", date_emission=justificatif.date_emission,
                                date_expiration=expiration,
                                motif=f"Valide jusqu'au {expiration.isoformat()}")
    return ControleValidite(statut="expire", date_emission=justificatif.date_emission,
                            date_expiration=expiration,
                            motif=f"Expirée le {expiration.isoformat()}, avant la date limite "
                                  f"{date_limite.isoformat()}")
