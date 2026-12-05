"""Tests d'intégration Module B -> Module C sur le contrat réel et le vrai DCE Agora Rabat."""

from __future__ import annotations

import pytest

from module_C.integration_b import (
    extract_ref_consultation,
    load_dce_extraction_file,
    normalize_dce_extraction,
    route_requirement_sections,
    safe_tender_key,
)
from module_C.schemas import PROPOSAL_SECTIONS
from module_C.tests.conftest import AGORA_RESULT_JSON


def test_load_and_normalize_real_agora_rabat_dce():
    """Vérifie la normalisation complète sur le vrai `result.json` produit par Module B."""
    assert AGORA_RESULT_JSON.is_file(), f"Exemple Module B manquant : {AGORA_RESULT_JSON}"

    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)

    # Contexte marché
    ctx = analysis.context
    assert ctx.reference == "008/2026"
    assert ctx.buyer == "Académie du Royaume du Maroc"
    assert "AGORA DE RABAT" in (ctx.title or "")
    assert ctx.estimated_budget_mad == pytest.approx(15186656.4)
    assert ctx.provisional_deposit_mad == pytest.approx(227800.0)
    assert ctx.execution_delay_days == 480
    assert ctx.judgment_mode == "mieux_disant"
    assert ctx.gonogo_decision == "GO"
    assert ctx.bpu_item_count == 214
    # Lot unique "3.x.y" doit descendre au niveau 2 ("3.1", "3.2", ...) pour un résumé utile
    assert len(ctx.bpu_chapters) > 1
    assert any(ch.prefix.startswith("3.") for ch in ctx.bpu_chapters)
    # Alertes Module B propagées
    assert len(ctx.alerts) >= 5

    # Exigences techniques normalisées : traçabilité 100 % fichier + page
    assert len(analysis.requirements) == 22
    for req in analysis.requirements:
        assert req.id.startswith("REQ-")
        assert req.technical_scope is True
        assert req.target_sections, f"Exigence non routée : {req}"
        assert req.source.file is not None
        assert req.source.page is not None and req.source.page >= 1

    # Liste de contrôle administrative / financière séparée
    assert len(analysis.administrative_checklist) == 10
    assert all(r.technical_scope is False for r in analysis.administrative_checklist)

    # Toutes les 9 sections du mémoire technique reçoivent au moins une exigence pertinente
    for section_key, _ in PROPOSAL_SECTIONS:
        sec_reqs = analysis.requirements_for_section(section_key)
        assert len(sec_reqs) >= 1, f"Aucune exigence routée vers la section '{section_key}'"

    # Vérification précise : "moyens humains et technique" route vers humains ET matériels
    moyens_req = next(r for r in analysis.requirements if "moyens humains et technique" in r.text.lower())
    assert "moyens_humains" in moyens_req.target_sections
    assert "moyens_materiels" in moyens_req.target_sections


def test_normalize_merges_m7_tender_metadata_and_tracks_unverified():
    """Vérifie le repli vers les métadonnées M7/Module A et le suivi des champs non vérifiés."""
    raw = {
        "reference": None,
        "acheteur": None,
        "objet": None,
        "qualifications_exigees": [
            {
                "value": "Qualification A1 Classe 3",
                "file": "RC.pdf",
                "page": 4,
                "excerpt": "Qualification A1 Classe 3 exigée",
                "confidence": 0.6,
                "verified": False,
            }
        ],
        "ca_minimum_mad": {
            "value": 5000000.0,
            "file": "RC.pdf",
            "page": 5,
            "excerpt": "CA minimum 5 000 000 DH",
            "confidence": 0.9,
            "verified": True,
        },
        "references_exigees": {
            "value": None,
            "file": "RC.pdf",
            "page": 5,
            "excerpt": "aucune mention",
            "confidence": 0.2,
            "verified": False,
        },
    }
    tender_meta = {
        "reference": "01/2027",
        "buyer": "Collectivité de Kariat Ben Aouda",
        "title": "Titre court",
        "domain": "Électricité",
        "type": "travaux",
        "region": "Rabat-Salé-Kénitra",
        "estimated_budget": 1386563.64,
        "url": "https://www.marchespublics.gov.ma/?page=entreprise.EntrepriseDetailsConsultation&refConsultation=1053059&orgAcronyme=i1t",
        "extra": {"full_title": "Travaux d'extension des réseaux électriques HTA/BT"},
    }

    analysis = normalize_dce_extraction(raw, tender_meta=tender_meta)

    assert analysis.context.reference == "01/2027"
    assert analysis.context.ref_consultation == "1053059"
    assert analysis.context.title == "Travaux d'extension des réseaux électriques HTA/BT"
    assert analysis.context.domain == "Électricité"
    assert analysis.context.estimated_budget_mad == pytest.approx(1386563.64)

    # `references_exigees` avec value=None ne doit PAS créer d'exigence fantôme
    assert len(analysis.requirements) == 2
    assert len(analysis.unverified_requirement_ids) == 1
    assert analysis.unverified_requirement_ids[0] == analysis.requirements[0].id


def test_ref_consultation_and_safe_key():
    url = "https://www.marchespublics.gov.ma/index.php?page=entreprise.EntrepriseDemandeTelechargementDce&refConsultation=1051597&orgAcronyme=g8e"
    assert extract_ref_consultation(url) == "1051597"
    assert safe_tender_key("91/2026/DR9/C", url) == "1051597"
    assert safe_tender_key("91/2026/DR9/C") == "91_2026_DR9_C"


def test_route_requirement_sections_fallback():
    assert route_requirement_sections("Présentation générale libre", default_section="comprehension_besoin") == [
        "comprehension_besoin"
    ]
