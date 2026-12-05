"""Tests unitaires et d'intégration du sous-module C.6 (contrôle qualité et anti-hallucination)."""

from __future__ import annotations

import pytest

from module_C.evaluation.eval_generation import evaluate_generation_pipeline
from module_C.generation import FakeLLMClient
from module_C.integration_b import load_dce_extraction_file, normalize_dce_extraction
from module_C.schemas import GeneratedSection, MissingInfoItem, SourceCitation
from module_C.tests.conftest import AGORA_RESULT_JSON
from module_C.verification import verify_proposal


def _src(cid: str, name: str, doc_type: str, text: str, page: int = 1) -> SourceCitation:
    return SourceCitation(
        citation_id=cid,
        chunk_uid=f"chk-{cid}",
        document_name=name,
        doc_type=doc_type,  # type: ignore[arg-type]
        page_start=page,
        page_end=page,
        excerpt=text[:120],
        text=text,
        score_final=0.85,
    )


def test_verifier_catches_real_hallucinations_including_table_quantities_and_certs():
    """Teste la détection des hallucinations concrètes (y compris celles vues sur qwen2.5:3b)."""
    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)

    s1 = _src(
        "S1",
        "Parc_Materiel_FICTIF.pdf",
        "materiel",
        "3 pompes d'épreuve hydraulique 40 bars. Cintreuses hydrauliques, sertisseuses multicouche. "
        "2 véhicules utilitaires.",
    )
    # Section piégée reproduisant exactement des dérives typiques d'un petit LLM :
    # - Quantité "1" inventée dans un tableau pour Cintreuses hydrauliques (absente de S1)
    # - Norme ISO 27001 inventée (absente de S1 et du DCE)
    # - Expérience "15 ans d'expérience" inventée
    # - Montant "99 000 000 MAD" inventé
    # - Citation [S88] inexistante
    sec = GeneratedSection(
        section_key="moyens_materiels",
        title="Moyens matériels et équipements",
        status="generated",
        available_sources=[s1],
        cited_source_ids=["S1"],
        invalid_citations=["S88"],
        content_markdown=(
            "### Moyens matériels\n"
            "| Désignation | Quantité | État |\n"
            "| --- | --- | --- |\n"
            "| Pompes d'épreuve hydraulique 40 bars | 3 | Propriété |\n"
            "| Cintreuses hydrauliques | 1 | Propriété |\n\n"
            "L'entreprise possède 15 ans d'expérience et est certifiée ISO 27001 pour un parc de 99 000 000 MAD [S1][S88].\n"
            "[INFORMATION MANQUANTE : Certificat d'étalonnage des manomètres — exigé par REQ-001]"
        ),
        missing_info=[
            MissingInfoItem(text="Certificat d'étalonnage des manomètres — exigé par REQ-001", requirement_ids=["REQ-001"])
        ],
    )

    report = verify_proposal(analysis, {"moyens_materiels": sec}, section_key="moyens_materiels")
    claim_types = {c.claim_type for c in report.unsupported_claims}

    assert "invalid_citation" in claim_types
    assert "ungrounded_table_quantity" in claim_types
    assert "ungrounded_certification" in claim_types
    assert "ungrounded_number" in claim_types

    # La ligne "Pompes d'épreuve hydraulique | 3" EST dans S1, elle ne doit PAS être signalée comme fausse !
    assert not any("Pompes" in c.claim_text for c in report.unsupported_claims)
    # La ligne "Cintreuses hydrauliques | 1" n'a pas de "1" dans S1 -> DOIT être signalée !
    assert any("Cintreuses hydrauliques" in c.claim_text for c in report.unsupported_claims)

    assert report.faithfulness_score < 60.0
    assert any(w.code == "UNSUPPORTED_CLAIMS_DETECTED" for w in report.warnings)
    assert any(w.code == "MISSING_INFORMATION_ITEMS" for w in report.warnings)
    assert any(w.code == "MODULE_B_ALERT" for w in report.warnings)


def test_verifier_detects_delay_conflict_with_module_b():
    dce = load_dce_extraction_file(AGORA_RESULT_JSON)  # délai réel = 480 jours (16 mois)
    analysis = normalize_dce_extraction(dce)

    s1 = _src("S1", "Methodo.docx", "methodologie", "Phasage standard des travaux et remise du dossier de récolement sous 15 jours.")
    sec = GeneratedSection(
        section_key="planning",
        title="Planning prévisionnel et délais d'exécution",
        status="generated",
        available_sources=[s1],
        cited_source_ids=["S1"],
        content_markdown=(
            "### Planning prévisionnel\n"
            "Le délai global d'exécution est prévu sur 240 jours selon notre planning type [S1].\n"
            "La remise des plans de récolement intervient sous 15 jours en fin de chantier [S1].\n"
        ),
    )

    report = verify_proposal(analysis, {"planning": sec}, section_key="planning")
    conflicts = [c for c in report.unsupported_claims if c.claim_type == "consistency_conflict"]
    assert len(conflicts) == 1
    assert "240 jours" in conflicts[0].claim_text
    # "15 jours" pour récolement ne doit pas déclencher de faux conflit
    assert not any("15 jours" in c.claim_text for c in conflicts)


def test_verifier_coverage_classification_covered_partial_uncovered():
    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)

    s_mat = _src(
        "S1",
        "Materiel.pdf",
        "materiel",
        "Moyens humains et technique du concurrent : équipe dédiée, outillage, pompes.",
    )
    sec_hum = GeneratedSection(
        section_key="moyens_humains",
        title="Moyens humains et équipe dédiée",
        status="generated",
        available_sources=[s_mat],
        cited_source_ids=["S1"],
        requirements_addressed=["REQ-009", "REQ-015", "REQ-017"],
        content_markdown=(
            "### Moyens humains\n"
            "Une note indiquant les moyens humains et technique du concurrent est fournie avec le lieu, la date, la nature et l'importance des prestations [S1].\n"
            "Un organigramme du personnel qui sera affecté aux travaux du projet est joint avec le planning et la méthodologie des travaux découlant de l'organisation et des moyens humains proposés [S1].\n"
        ),
    )
    sec_mat_skeleton = GeneratedSection(
        section_key="moyens_materiels",
        title="Moyens matériels et équipements",
        status="skeleton_no_evidence",
        content_markdown="> **Avertissement** : Aucun extrait pertinent.\n[INFORMATION MANQUANTE : Liste matériel — exigé par REQ-009]",
        missing_info=[MissingInfoItem(text="Liste matériel — exigé par REQ-009", requirement_ids=["REQ-009"])],
    )

    report = verify_proposal(
        analysis,
        {"moyens_humains": sec_hum, "moyens_materiels": sec_mat_skeleton},
    )
    # REQ-015 ("Un organigramme du personnel qui sera affecté aux travaux du projet") doit être couverte
    covered_ids = {r.requirement_id for r in report.covered_requirements}
    assert "REQ-015" in covered_ids
    # REQ-009 a un [INFORMATION MANQUANTE] dans sec_mat_skeleton -> partielle (jamais faussement "covered"!)
    partial_ids = {r.requirement_id for r in report.partial_requirements}
    assert "REQ-009" in partial_ids
    # Les exigences d'autres sections non générées (ex. clause éliminatoire p.11) doivent être uncovered
    assert len(report.uncovered_requirements) >= 1
    assert 0.0 < report.coverage_score < 100.0
    assert len(report.supporting_sources) == 1
    assert report.supporting_sources[0].document_name == "Materiel.pdf"


def test_verifier_optional_llm_entailment_check():
    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)
    s1 = _src("S1", "PAQ.docx", "methodologie", "Procédure de contrôle qualité interne.")
    sec = GeneratedSection(
        section_key="assurance_qualite",
        title="Démarche d'assurance qualité",
        status="generated",
        available_sources=[s1],
        cited_source_ids=["S1"],
        content_markdown="### Assurance qualité\nNotre laboratoire interne accrédité réalise tous les essais destructifs [S1].",
    )

    fake_auditor = FakeLLMClient(
        lambda s, u: '{"unsupported": [{"claim": "laboratoire interne accrédité", "reason": "Non mentionné dans S1."}]}'
    )
    report = verify_proposal(
        analysis,
        {"assurance_qualite": sec},
        section_key="assurance_qualite",
        llm=fake_auditor,
        use_llm=True,
    )
    assert report.llm_check_used is True
    assert any("[Audit LLM]" in c.reason for c in report.unsupported_claims)


def test_generation_evaluation_pipeline_offline():
    res = evaluate_generation_pipeline(mode="offline")
    assert res.sections_evaluated == 9
    assert res.coverage_score_pct >= 60.0
    assert res.faithfulness_score_pct >= 85.0
    assert res.valid_citation_rate == pytest.approx(1.0)
    assert res.hallucination_caught_on_trap is True
    assert res.refused_invention_without_evidence is True
