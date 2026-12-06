"""Tests unitaires de la vérification des seuils réglementaires."""

from module_D.thresholds import determine_procedure, verify_regulatory_thresholds


def test_determine_procedure() -> None:
    assert "Bon de commande" in determine_procedure(250_000.0)
    assert "simplifié" in determine_procedure(750_000.0)
    assert "normal" in determine_procedure(1_500_000.0)


def test_verify_thresholds_alerts() -> None:
    # Offre conforme sous plafond
    ok = verify_regulatory_thresholds(
        montant_ht_net=400_000.0,
        remise_globale_pct=5.0,
        ecart_reference_pct=-5.0,
    )
    assert ok.conforme is True
    assert ok.nb_errors == 0

    # Offre anormalement basse par rapport à l'estimation acheteur + remise élevée
    ko = verify_regulatory_thresholds(
        montant_ht_net=700_000.0,
        remise_globale_pct=35.0,
        estimation_acheteur_ht=1_000_000.0,  # -30% < -20%
    )
    assert ko.conforme is False
    assert ko.nb_errors >= 1
    assert ko.nb_warnings >= 1
    ids = {a.seuil_id for a in ko.alertes}
    assert "SEUIL-OFFRE-BASSE" in ids
    assert "SEUIL-REMISE-MAX" in ids
