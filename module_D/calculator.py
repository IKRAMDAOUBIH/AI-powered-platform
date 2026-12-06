"""Moteur de calcul des prix unitaires, montants totaux, lots, remises et contrôle BPU/DQE."""

from __future__ import annotations

from collections import OrderedDict
from typing import TYPE_CHECKING, Optional

from module_D.schemas import (
    DocumentBPU,
    LigneBPU,
    LigneCalculee,
    ResultatChiffrage,
    SousTotalLot,
    StatutCoherence,
)

if TYPE_CHECKING:
    from module_D.reference import ReferencePriceRepository


TOLERANCE_COHERENCE_HT = 0.05


def resolve_unit_price(
    ligne: LigneBPU,
    reference_repo: Optional[ReferencePriceRepository] = None,
) -> tuple[float, Optional[str]]:
    """Détermine le prix unitaire HT d'une ligne selon les données disponibles."""
    if ligne.prix_unitaire_ht is not None:
        return round(ligne.prix_unitaire_ht, 4), None

    if ligne.cout_revient_unitaire is not None:
        avec_fg = ligne.cout_revient_unitaire * (1.0 + ligne.frais_generaux_pct / 100.0)
        pu_calcule = avec_fg * (1.0 + ligne.marge_pct / 100.0)
        return round(pu_calcule, 4), None

    if reference_repo is not None:
        ref, score = reference_repo.find_best_match(ligne.designation, ligne.unite)
        if ref is not None:
            return (
                ref.prix_reference_ht,
                f"Ligne '{ligne.numero_prix}': PU absent complété via prix de référence '{ref.code}' (score={score:.2f}).",
            )

    return 0.0, f"Ligne '{ligne.numero_prix}': aucun prix unitaire ni coût de revient fourni (fixé à 0.0)."


def calculate_quote(
    document: DocumentBPU,
    reference_repo: Optional[ReferencePriceRepository] = None,
) -> ResultatChiffrage:
    """Calcule les montants HT/TVA/TTC, les sous-totaux par lot et vérifie la cohérence BPU/DQE."""
    lignes_calculees: list[LigneCalculee] = []
    anomalies: list[str] = list(document.avertissements_lecture)
    lots_acc: OrderedDict[str, dict[str, float]] = OrderedDict()

    facteur_remise = 1.0 - (document.remise_globale_pct / 100.0)
    total_ht_brut = 0.0
    total_tva_net = 0.0

    for ligne in document.lignes:
        pu, note = resolve_unit_price(ligne, reference_repo=reference_repo)
        if note:
            anomalies.append(note)

        montant_ht_brut = round(ligne.quantite * pu, 2)
        tva_taux = ligne.tva_taux if ligne.tva_taux is not None else document.tva_taux_defaut

        # La TVA est calculée sur le montant net après remise globale
        montant_ht_net_ligne = montant_ht_brut * facteur_remise
        montant_tva_ligne = round(montant_ht_net_ligne * (tva_taux / 100.0), 2)
        montant_tva_brut_ligne = round(montant_ht_brut * (tva_taux / 100.0), 2)
        montant_ttc_brut_ligne = round(montant_ht_brut + montant_tva_brut_ligne, 2)

        statut_coherence = StatutCoherence.NON_VERIFIE
        ecart_declare: Optional[float] = None
        if ligne.montant_ht_declare is not None:
            ecart_declare = round(montant_ht_brut - ligne.montant_ht_declare, 2)
            if abs(ecart_declare) <= TOLERANCE_COHERENCE_HT:
                statut_coherence = StatutCoherence.COHERENT
            else:
                statut_coherence = StatutCoherence.ECART_DETECTE
                anomalies.append(
                    f"Écart BPU/DQE sur '{ligne.numero_prix}' ({ligne.designation[:35]}): "
                    f"calculé={montant_ht_brut:.2f} vs déclaré={ligne.montant_ht_declare:.2f} (écart={ecart_declare:+.2f})."
                )

        lignes_calculees.append(
            LigneCalculee(
                numero_prix=ligne.numero_prix,
                designation=ligne.designation,
                unite=ligne.unite,
                quantite=ligne.quantite,
                lot=ligne.lot,
                categorie=ligne.categorie,
                prix_unitaire_ht=pu,
                montant_ht=montant_ht_brut,
                tva_taux=tva_taux,
                montant_tva=montant_tva_brut_ligne,
                montant_ttc=montant_ttc_brut_ligne,
                montant_ht_declare=ligne.montant_ht_declare,
                ecart_declare_ht=ecart_declare,
                statut_coherence=statut_coherence,
            )
        )

        total_ht_brut += montant_ht_brut
        total_tva_net += montant_tva_ligne

        if ligne.lot not in lots_acc:
            lots_acc[ligne.lot] = {"count": 0, "ht": 0.0, "tva": 0.0, "ttc": 0.0}
        lots_acc[ligne.lot]["count"] += 1
        lots_acc[ligne.lot]["ht"] += montant_ht_brut
        lots_acc[ligne.lot]["tva"] += montant_tva_brut_ligne
        lots_acc[ligne.lot]["ttc"] += montant_ttc_brut_ligne

    total_ht_brut = round(total_ht_brut, 2)
    montant_remise_ht = round(total_ht_brut * (document.remise_globale_pct / 100.0), 2)
    total_ht_net = round(total_ht_brut - montant_remise_ht, 2)
    total_tva = round(total_tva_net, 2)
    total_ttc = round(total_ht_net + total_tva, 2)

    sous_totaux_lots = [
        SousTotalLot(
            lot=lot_name,
            nombre_lignes=int(acc["count"]),
            total_ht=round(acc["ht"], 2),
            total_tva=round(acc["tva"], 2),
            total_ttc=round(acc["ttc"], 2),
        )
        for lot_name, acc in lots_acc.items()
    ]

    return ResultatChiffrage(
        titre=document.titre,
        devise=document.devise,
        lignes=lignes_calculees,
        sous_totaux_lots=sous_totaux_lots,
        total_ht_brut=total_ht_brut,
        remise_globale_pct=document.remise_globale_pct,
        montant_remise_ht=montant_remise_ht,
        total_ht_net=total_ht_net,
        total_tva=total_tva,
        total_ttc=total_ttc,
        anomalies_calcul=anomalies,
    )
