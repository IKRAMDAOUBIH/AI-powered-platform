"""Façade métier unifiée du Module D (Chiffrage et devis intelligent)."""

from __future__ import annotations

from typing import Optional

from module_D.calculator import calculate_quote
from module_D.config import ModuleDConfig, default_config
from module_D.parsers import parse_bpu_file
from module_D.reference import ReferencePriceRepository, compare_with_references
from module_D.schemas import (
    AnalyseCompleteResponse,
    DocumentBPU,
    ParametresScenario,
    PrixReference,
    ResultatChiffrage,
    ResultatComparaisonReference,
    ResultatSimulation,
    ResultatVerificationSeuils,
    SeuilReglementaire,
)
from module_D.simulator import simulate_scenarios
from module_D.thresholds import RegulatoryThresholdRepository, verify_regulatory_thresholds


class ChiffrageService:
    """Service principal du Module D réutilisable par les APIs et les autres modules."""

    def __init__(
        self,
        config: ModuleDConfig = default_config,
        reference_repo: Optional[ReferencePriceRepository] = None,
        threshold_repo: Optional[RegulatoryThresholdRepository] = None,
    ) -> None:
        self.config = config
        self.reference_repo = reference_repo or ReferencePriceRepository(
            json_path=config.fichier_prix_reference,
            min_score=config.seuil_correspondance_ref,
        )
        self.threshold_repo = threshold_repo or RegulatoryThresholdRepository(
            json_path=config.fichier_seuils_reglementaires
        )

    def importer_fichier(self, filename: str, content: bytes) -> DocumentBPU:
        """Lit et structure un fichier BPU/DQE (CSV, XLSX, PDF, JSON)."""
        return parse_bpu_file(filename=filename, content=content)

    def calculer(self, document: DocumentBPU) -> ResultatChiffrage:
        """Calcule les prix unitaires, montants totaux et contrôles de cohérence."""
        return calculate_quote(document=document, reference_repo=self.reference_repo)

    def comparer_references(self, document: DocumentBPU) -> ResultatComparaisonReference:
        """Calcule puis compare chaque ligne au référentiel de prix."""
        chiffrage = self.calculer(document)
        return compare_with_references(
            lignes=chiffrage.lignes,
            repo=self.reference_repo,
            config=self.config,
        )

    def verifier_seuils(
        self,
        document: DocumentBPU,
        estimation_acheteur_ht: Optional[float] = None,
    ) -> ResultatVerificationSeuils:
        """Vérifie le devis par rapport aux seuils réglementaires configurés."""
        chiffrage = self.calculer(document)
        comp = compare_with_references(
            lignes=chiffrage.lignes,
            repo=self.reference_repo,
            config=self.config,
        )
        return verify_regulatory_thresholds(
            montant_ht_net=chiffrage.total_ht_net,
            remise_globale_pct=chiffrage.remise_globale_pct,
            ecart_reference_pct=comp.ecart_global_pct,
            estimation_acheteur_ht=estimation_acheteur_ht,
            seuils=self.threshold_repo.list_active(),
        )

    def simuler(
        self,
        document: DocumentBPU,
        scenarios: Optional[list[ParametresScenario]] = None,
        estimation_acheteur_ht: Optional[float] = None,
    ) -> ResultatSimulation:
        """Simule différents scénarios de prix sur le document."""
        return simulate_scenarios(
            document=document,
            scenarios=scenarios,
            reference_repo=self.reference_repo,
            seuils=self.threshold_repo.list_active(),
            config=self.config,
            estimation_acheteur_ht=estimation_acheteur_ht,
        )

    def analyser_complet(
        self,
        document: DocumentBPU,
        estimation_acheteur_ht: Optional[float] = None,
        scenarios: Optional[list[ParametresScenario]] = None,
    ) -> AnalyseCompleteResponse:
        """Exécute le pipeline complet du Module D en un appel."""
        chiffrage = self.calculer(document)
        comparaison = compare_with_references(
            lignes=chiffrage.lignes,
            repo=self.reference_repo,
            config=self.config,
        )
        seuils = verify_regulatory_thresholds(
            montant_ht_net=chiffrage.total_ht_net,
            remise_globale_pct=chiffrage.remise_globale_pct,
            ecart_reference_pct=comparaison.ecart_global_pct,
            estimation_acheteur_ht=estimation_acheteur_ht,
            seuils=self.threshold_repo.list_active(),
        )
        simulation = simulate_scenarios(
            document=document,
            scenarios=scenarios,
            reference_repo=self.reference_repo,
            seuils=self.threshold_repo.list_active(),
            config=self.config,
            estimation_acheteur_ht=estimation_acheteur_ht,
        )
        return AnalyseCompleteResponse(
            chiffrage=chiffrage,
            comparaison_reference=comparaison,
            seuils_reglementaires=seuils,
            simulation_scenarios=simulation,
        )

    def lister_prix_reference(self) -> list[PrixReference]:
        """Retourne les prix de référence configurés."""
        return self.reference_repo.list_all()

    def ajouter_prix_reference(self, item: PrixReference) -> PrixReference:
        """Ajoute ou met à jour un prix de référence."""
        return self.reference_repo.add_or_update(item)

    def lister_seuils(self) -> list[SeuilReglementaire]:
        """Retourne les seuils réglementaires configurés."""
        return self.threshold_repo.list_all()
