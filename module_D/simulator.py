"""Simulateur de scénarios de prix et recommandation de stratégie d'offre."""

from __future__ import annotations

from typing import Optional

from module_D.calculator import calculate_quote, resolve_unit_price
from module_D.config import ModuleDConfig, default_config
from module_D.reference import ReferencePriceRepository, compare_with_references
from module_D.schemas import (
    DocumentBPU,
    LigneBPU,
    ParametresScenario,
    ResultatScenario,
    ResultatSimulation,
    SeuilReglementaire,
)
from module_D.thresholds import verify_regulatory_thresholds


DEFAULT_SCENARIOS: list[ParametresScenario] = [
    ParametresScenario(
        nom="Offre Agressive",
        description="Baisse de 10% sur les prix unitaires pour maximiser la compétitivité prix.",
        variation_prix_pct=-10.0,
    ),
    ParametresScenario(
        nom="Offre Équilibrée (Base)",
        description="Prix de base sans variation supplémentaire.",
        variation_prix_pct=0.0,
    ),
    ParametresScenario(
        nom="Offre Remise Globale 5%",
        description="Maintien des prix unitaires avec remise commerciale globale de 5%.",
        remise_globale_pct=5.0,
    ),
    ParametresScenario(
        nom="Offre Confortable",
        description="Majoration de +10% pour sécuriser les marges et imprévus.",
        variation_prix_pct=10.0,
    ),
]


def _apply_scenario_to_document(
    document: DocumentBPU,
    scenario: ParametresScenario,
    reference_repo: Optional[ReferencePriceRepository] = None,
) -> DocumentBPU:
    """Construit une copie du document avec les paramètres du scénario appliqués."""
    lignes_modifiees: list[LigneBPU] = []

    for ligne in document.lignes:
        pu_base, _ = resolve_unit_price(ligne, reference_repo=reference_repo)
        variation_pct = scenario.ajustements_par_categorie.get(
            ligne.categorie,
            scenario.variation_prix_pct,
        )
        pu_varie = pu_base * (1.0 + variation_pct / 100.0)
        pu_final = round(pu_varie * (1.0 + scenario.marge_additionnelle_pct / 100.0), 4)

        lignes_modifiees.append(
            LigneBPU(
                numero_prix=ligne.numero_prix,
                designation=ligne.designation,
                unite=ligne.unite,
                quantite=ligne.quantite,
                prix_unitaire_ht=max(0.0, pu_final),
                montant_ht_declare=None,  # Non pertinent après transformation de scénario
                lot=ligne.lot,
                categorie=ligne.categorie,
                tva_taux=ligne.tva_taux,
            )
        )

    return DocumentBPU(
        titre=f"{document.titre} - {scenario.nom}",
        devise=document.devise,
        tva_taux_defaut=document.tva_taux_defaut,
        remise_globale_pct=scenario.remise_globale_pct,
        lignes=lignes_modifiees,
        source_format=document.source_format,
    )


def simulate_scenarios(
    document: DocumentBPU,
    scenarios: Optional[list[ParametresScenario]] = None,
    reference_repo: Optional[ReferencePriceRepository] = None,
    seuils: Optional[list[SeuilReglementaire]] = None,
    config: ModuleDConfig = default_config,
    estimation_acheteur_ht: Optional[float] = None,
) -> ResultatSimulation:
    """Simule plusieurs scénarios de prix et sélectionne le scénario optimal conforme."""
    repo = reference_repo or ReferencePriceRepository()
    base_chiffrage = calculate_quote(document, reference_repo=repo)
    base_net = base_chiffrage.total_ht_net

    scenario_list = scenarios if scenarios else DEFAULT_SCENARIOS
    resultats: list[ResultatScenario] = []

    for sc in scenario_list:
        doc_sc = _apply_scenario_to_document(document, sc, reference_repo=repo)
        calc_sc = calculate_quote(doc_sc, reference_repo=repo)
        comp_sc = compare_with_references(calc_sc.lignes, repo=repo, config=config)
        verif_sc = verify_regulatory_thresholds(
            montant_ht_net=calc_sc.total_ht_net,
            remise_globale_pct=calc_sc.remise_globale_pct,
            ecart_reference_pct=comp_sc.ecart_global_pct,
            estimation_acheteur_ht=estimation_acheteur_ht,
            seuils=seuils,
        )

        ecart_base_ht = round(calc_sc.total_ht_net - base_net, 2)
        ecart_base_pct = round((ecart_base_ht / base_net) * 100.0, 2) if base_net > 0 else 0.0

        resultats.append(
            ResultatScenario(
                nom=sc.nom,
                description=sc.description,
                total_ht_brut=calc_sc.total_ht_brut,
                remise_globale_pct=calc_sc.remise_globale_pct,
                total_ht_net=calc_sc.total_ht_net,
                total_tva=calc_sc.total_tva,
                total_ttc=calc_sc.total_ttc,
                ecart_vs_base_ht=ecart_base_ht,
                ecart_vs_base_pct=ecart_base_pct,
                ecart_vs_reference_pct=comp_sc.ecart_global_pct,
                est_conforme_seuils=verif_sc.conforme,
                nb_alertes_critiques=verif_sc.nb_errors,
                alertes_seuils=[f"[{a.niveau.value}] {a.nom}: {a.message}" for a in verif_sc.alertes],
                lignes=calc_sc.lignes,
            )
        )

    # Recommander le scénario conforme le plus compétitif (total_ht_net le plus bas sans alerte critique)
    conformes = [r for r in resultats if r.est_conforme_seuils]
    if conformes:
        meilleur = min(conformes, key=lambda r: r.total_ht_net)
        recommande = meilleur.nom
        raison = (
            f"Scénario conforme aux seuils réglementaires offrant le montant HT net le plus compétitif "
            f"({meilleur.total_ht_net:,.2f} {document.devise})."
        )
    elif resultats:
        meilleur = min(resultats, key=lambda r: (r.nb_alertes_critiques, r.total_ht_net))
        recommande = meilleur.nom
        raison = "Aucun scénario totalement conforme ; sélection de celui présentant le moins d'alertes critiques."
    else:
        recommande = None
        raison = "Aucun scénario fourni."

    return ResultatSimulation(
        total_base_ht_net=base_net,
        scenarios=resultats,
        scenario_recommande=recommande,
        raison_recommandation=raison,
    )
