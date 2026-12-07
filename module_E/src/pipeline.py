"""Enchaîne E.1 -> E.4 et construit la checklist."""
from __future__ import annotations

from collections import Counter

from caution import controler_caution
from dates import parser_date_limite
from pieces_exigees import lister_pieces_exigees
from referentiel import Referentiel
from schemas import DCEEntree, Justificatif, LigneChecklist, RapportConformite
from validite import verifier_validite

STATUT_CHECKLIST = {
    "valide": "conforme",
    "expire": "a_corriger",
    "date_illisible": "a_corriger",
    "sans_regle": "a_verifier",
    "manquant": "manquante",
}


def construire_checklist(dce: DCEEntree, justificatifs: list[Justificatif],
                         ref: Referentiel | None = None) -> RapportConformite:
    ref = ref or Referentiel.charger()
    date_limite = parser_date_limite(dce.date_limite_remise.value)
    par_id = {j.id_referentiel: j for j in justificatifs}
    montant_dce = dce.caution_provisoire.value.montant_mad if dce.caution_provisoire.value else None

    depot, attributaire = [], []
    for piece in lister_pieces_exigees(dce, ref):
        if piece.id_referentiel is None:
            ligne = LigneChecklist(piece=piece, statut="a_verifier",
                                   motif="Pièce non reconnue par le référentiel : contrôle manuel")
        else:
            just = par_id.get(piece.id_referentiel)
            ctrl = verifier_validite(piece.id_referentiel, just, date_limite, ref)
            statut, motif, caution = STATUT_CHECKLIST[ctrl.statut], ctrl.motif, None
            # E.4 : contrôle croisé de la caution, seulement si le document est présent
            if piece.id_referentiel == "caution_provisoire" and just is not None:
                caution = controler_caution(just, montant_dce, dce.reference)
                statut = caution.statut
                motif = " ; ".join(caution.motifs)
            ligne = LigneChecklist(piece=piece, statut=statut, validite=ctrl, caution=caution, motif=motif)
        (attributaire if piece.quand == "attributaire" else depot).append(ligne)

    return RapportConformite(
        reference=dce.reference,
        date_limite_remise=date_limite,
        version_referentiel=ref.version,
        lignes_depot=depot,
        lignes_attributaire=attributaire,
        resume=dict(Counter(l.statut for l in depot)),
    )
