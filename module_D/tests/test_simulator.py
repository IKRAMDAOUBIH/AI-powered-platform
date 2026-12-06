"""Tests unitaires du simulateur de scénarios de prix."""

from module_D.reference import ReferencePriceRepository
from module_D.schemas import DocumentBPU, LigneBPU, ParametresScenario, PrixReference
from module_D.simulator import simulate_scenarios


def test_simulate_default_and_custom_scenarios() -> None:
    repo = ReferencePriceRepository(
        items=[
            PrixReference(
                code="R1",
                designation="Poste de travail complet",
                unite="U",
                prix_reference_ht=10000.0,
                prix_min_ht=9000.0,
                prix_max_ht=11000.0,
            )
        ]
    )
    doc = DocumentBPU(
        titre="Simulation Test",
        devise="MAD",
        lignes=[
            LigneBPU(
                numero_prix="1",
                designation="Poste de travail complet",
                unite="U",
                quantite=10.0,
                prix_unitaire_ht=10000.0,
                categorie="Informatique",
            )
        ],
    )

    sim_default = simulate_scenarios(doc, reference_repo=repo)
    assert sim_default.total_base_ht_net == 100000.0
    assert len(sim_default.scenarios) == 4
    assert sim_default.scenario_recommande == "Offre Agressive"

    custom = [
        ParametresScenario(
            nom="Très Basse (-30%)",
            variation_prix_pct=-30.0,  # Déclenche seuil offre anormalement basse (-20%)
        ),
        ParametresScenario(
            nom="Ciblée IT (+5%)",
            ajustements_par_categorie={"Informatique": 5.0},
        ),
    ]
    sim_custom = simulate_scenarios(doc, scenarios=custom, reference_repo=repo)
    assert sim_custom.scenarios[0].est_conforme_seuils is False
    assert sim_custom.scenarios[1].est_conforme_seuils is True
    assert sim_custom.scenarios[1].total_ht_net == 105000.0
    assert sim_custom.scenario_recommande == "Ciblée IT (+5%)"
