"""Tests unitaires du moteur de calcul des prix unitaires et montants totaux."""

from module_D.calculator import calculate_quote
from module_D.reference import ReferencePriceRepository
from module_D.schemas import DocumentBPU, LigneBPU, PrixReference, StatutCoherence


def test_calculate_quote_with_lots_discount_and_cost_breakdown() -> None:
    doc = DocumentBPU(
        titre="Devis Test",
        devise="MAD",
        tva_taux_defaut=20.0,
        remise_globale_pct=10.0,
        lignes=[
            LigneBPU(
                numero_prix="1.1",
                designation="Terrassement",
                unite="m3",
                quantite=10.0,
                prix_unitaire_ht=100.0,
                montant_ht_declare=1000.0,
                lot="Lot 1",
            ),
            LigneBPU(
                numero_prix="2.1",
                designation="Prestation calculée depuis coût",
                unite="U",
                quantite=2.0,
                cout_revient_unitaire=100.0,
                frais_generaux_pct=10.0,  # 110
                marge_pct=20.0,           # 132
                lot="Lot 2",
            ),
        ],
    )

    res = calculate_quote(doc)
    assert res.lignes[0].statut_coherence == StatutCoherence.COHERENT
    assert res.lignes[1].prix_unitaire_ht == 132.0
    assert res.total_ht_brut == 1264.0
    assert res.montant_remise_ht == 126.4
    assert res.total_ht_net == 1137.6
    assert res.total_tva == 227.52
    assert res.total_ttc == 1365.12
    assert len(res.sous_totaux_lots) == 2


def test_calculate_quote_detects_dqe_mismatch_and_uses_reference_fallback() -> None:
    repo = ReferencePriceRepository(
        items=[
            PrixReference(
                code="REF-1",
                designation="Fourniture serveur rack",
                unite="U",
                prix_reference_ht=10000.0,
            )
        ]
    )
    doc = DocumentBPU(
        lignes=[
            LigneBPU(
                numero_prix="1",
                designation="Article avec erreur DQE",
                unite="U",
                quantite=5.0,
                prix_unitaire_ht=100.0,
                montant_ht_declare=600.0,  # Écart de -100 HT
            ),
            LigneBPU(
                numero_prix="2",
                designation="Fourniture serveur rack",
                unite="U",
                quantite=2.0,
                prix_unitaire_ht=None,
            ),
        ]
    )

    res = calculate_quote(doc, reference_repo=repo)
    assert res.lignes[0].statut_coherence == StatutCoherence.ECART_DETECTE
    assert res.lignes[0].ecart_declare_ht == -100.0
    assert res.lignes[1].prix_unitaire_ht == 10000.0
    assert len(res.anomalies_calcul) == 2
