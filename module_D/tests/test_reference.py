"""Tests unitaires de la comparaison avec les prix de référence."""

from module_D.calculator import calculate_quote
from module_D.reference import ReferencePriceRepository, compare_with_references
from module_D.schemas import DocumentBPU, LigneBPU, PrixReference, StatutPrixReference


def test_compare_with_references_classifications() -> None:
    repo = ReferencePriceRepository(
        items=[
            PrixReference(
                code="R1",
                designation="Terrassement en déblais",
                unite="m3",
                prix_reference_ht=100.0,
                prix_min_ht=90.0,
                prix_max_ht=110.0,
            ),
            PrixReference(
                code="R2",
                designation="Béton armé B25",
                unite="m3",
                prix_reference_ht=1000.0,
                prix_min_ht=900.0,
                prix_max_ht=1100.0,
            ),
            PrixReference(
                code="R3",
                designation="Câblage réseau Catégorie 6A",
                unite="ml",
                prix_reference_ht=50.0,
                prix_min_ht=45.0,
                prix_max_ht=55.0,
            ),
        ]
    )

    doc = DocumentBPU(
        lignes=[
            LigneBPU(numero_prix="1", designation="Terrassement en déblais", unite="m3", quantite=10, prix_unitaire_ht=100.0),
            LigneBPU(numero_prix="2", designation="Béton armé B25", unite="m3", quantite=10, prix_unitaire_ht=700.0),  # -30% -> anormalement bas
            LigneBPU(numero_prix="3", designation="Câblage réseau Catégorie 6A", unite="ml", quantite=10, prix_unitaire_ht=65.0),  # +30% -> excessif
            LigneBPU(numero_prix="4", designation="Élément totalement inconnu XYZ", unite="U", quantite=1, prix_unitaire_ht=500.0),
        ]
    )

    calc = calculate_quote(doc)
    comp = compare_with_references(calc.lignes, repo=repo)

    assert comp.lignes[0].statut == StatutPrixReference.CONFORME
    assert comp.lignes[1].statut == StatutPrixReference.PRIX_ANORMALEMENT_BAS
    assert comp.lignes[2].statut == StatutPrixReference.PRIX_EXCESSIF
    assert comp.lignes[3].statut == StatutPrixReference.NON_REFERENCE
    assert comp.nb_conformes == 1
    assert comp.nb_anormalement_bas == 1
    assert comp.nb_excessifs == 1
    assert comp.nb_non_references == 1
