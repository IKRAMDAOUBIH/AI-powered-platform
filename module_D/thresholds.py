"""Vérification des seuils réglementaires configurés pour les marchés publics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from module_D.config import default_config
from module_D.schemas import (
    AlerteSeuil,
    NiveauAlerte,
    ResultatVerificationSeuils,
    SeuilReglementaire,
    TypeSeuil,
)


class RegulatoryThresholdRepository:
    """Chargement et gestion des seuils réglementaires configurés."""

    def __init__(
        self,
        seuils: Optional[list[SeuilReglementaire]] = None,
        json_path: Optional[Path] = None,
    ) -> None:
        if seuils is not None:
            self._seuils = list(seuils)
        else:
            path = json_path or default_config.fichier_seuils_reglementaires
            self._seuils = self._load_from_json(path)

    @staticmethod
    def _load_from_json(path: Path) -> list[SeuilReglementaire]:
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return [SeuilReglementaire(**item) for item in data]

    def list_active(self) -> list[SeuilReglementaire]:
        """Retourne les seuils réglementaires actifs."""
        return [s for s in self._seuils if s.actif]

    def list_all(self) -> list[SeuilReglementaire]:
        """Retourne tous les seuils configurés (actifs et inactifs)."""
        return list(self._seuils)


def determine_procedure(montant_ht: float) -> str:
    """Détermine la procédure de marché public recommandée selon le montant HT."""
    if montant_ht <= 0:
        return "Non applicable (montant nul ou invalide)"
    if montant_ht <= 500_000:
        return "Bon de commande / Marché négocié sous plafond"
    if montant_ht <= 1_000_000:
        return "Appel d'offres ouvert simplifié"
    return "Appel d'offres ouvert normal"


def verify_regulatory_thresholds(
    montant_ht_net: float,
    remise_globale_pct: float = 0.0,
    ecart_reference_pct: Optional[float] = None,
    estimation_acheteur_ht: Optional[float] = None,
    seuils: Optional[list[SeuilReglementaire]] = None,
) -> ResultatVerificationSeuils:
    """Évalue la conformité d'un devis par rapport aux seuils réglementaires configurés."""
    regles = seuils if seuils is not None else RegulatoryThresholdRepository().list_active()
    alertes: list[AlerteSeuil] = []

    # Si l'estimation de l'acheteur est fournie, elle prime pour le calcul d'écart réglementaire
    ecart_evalue_pct = ecart_reference_pct
    if estimation_acheteur_ht is not None and estimation_acheteur_ht > 0:
        ecart_evalue_pct = round(((montant_ht_net - estimation_acheteur_ht) / estimation_acheteur_ht) * 100.0, 2)

    for regle in regles:
        if not regle.actif:
            continue

        if regle.type_seuil == TypeSeuil.PLAFOND_MONTANT_HT and regle.montant_max_ht is not None:
            if montant_ht_net > regle.montant_max_ht:
                alertes.append(
                    AlerteSeuil(
                        seuil_id=regle.id,
                        nom=regle.nom,
                        niveau=regle.niveau,
                        message=f"{regle.description} (observé : {montant_ht_net:,.2f} HT > {regle.montant_max_ht:,.2f} HT).",
                        valeur_observee=montant_ht_net,
                        limite=f"<= {regle.montant_max_ht:,.2f} HT",
                    )
                )

        elif regle.type_seuil == TypeSeuil.PLANCHER_MONTANT_HT and regle.montant_min_ht is not None:
            if montant_ht_net < regle.montant_min_ht:
                alertes.append(
                    AlerteSeuil(
                        seuil_id=regle.id,
                        nom=regle.nom,
                        niveau=regle.niveau,
                        message=f"{regle.description} (observé : {montant_ht_net:,.2f} HT < {regle.montant_min_ht:,.2f} HT).",
                        valeur_observee=montant_ht_net,
                        limite=f">= {regle.montant_min_ht:,.2f} HT",
                    )
                )

        elif regle.type_seuil == TypeSeuil.ECART_REFERENCE_PCT and ecart_evalue_pct is not None:
            if regle.ecart_min_pct is not None and ecart_evalue_pct < regle.ecart_min_pct:
                alertes.append(
                    AlerteSeuil(
                        seuil_id=regle.id,
                        nom=regle.nom,
                        niveau=regle.niveau,
                        message=f"{regle.description} (écart observé : {ecart_evalue_pct:+.2f}% < {regle.ecart_min_pct:+.2f}%).",
                        valeur_observee=ecart_evalue_pct,
                        limite=f">= {regle.ecart_min_pct:+.2f}%",
                    )
                )
            if regle.ecart_max_pct is not None and ecart_evalue_pct > regle.ecart_max_pct:
                alertes.append(
                    AlerteSeuil(
                        seuil_id=regle.id,
                        nom=regle.nom,
                        niveau=regle.niveau,
                        message=f"{regle.description} (écart observé : {ecart_evalue_pct:+.2f}% > {regle.ecart_max_pct:+.2f}%).",
                        valeur_observee=ecart_evalue_pct,
                        limite=f"<= {regle.ecart_max_pct:+.2f}%",
                    )
                )

        elif regle.type_seuil == TypeSeuil.PLAFOND_REMISE_PCT and regle.remise_max_pct is not None:
            if remise_globale_pct > regle.remise_max_pct:
                alertes.append(
                    AlerteSeuil(
                        seuil_id=regle.id,
                        nom=regle.nom,
                        niveau=regle.niveau,
                        message=f"{regle.description} (remise observée : {remise_globale_pct:.2f}% > {regle.remise_max_pct:.2f}%).",
                        valeur_observee=remise_globale_pct,
                        limite=f"<= {regle.remise_max_pct:.2f}%",
                    )
                )

    nb_info = sum(1 for a in alertes if a.niveau == NiveauAlerte.INFO)
    nb_warnings = sum(1 for a in alertes if a.niveau == NiveauAlerte.WARNING)
    nb_errors = sum(1 for a in alertes if a.niveau == NiveauAlerte.ERROR)

    return ResultatVerificationSeuils(
        conforme=(nb_errors == 0),
        procedure_recommandee=determine_procedure(montant_ht_net),
        montant_evalue_ht=round(montant_ht_net, 2),
        alertes=alertes,
        nb_info=nb_info,
        nb_warnings=nb_warnings,
        nb_errors=nb_errors,
    )
