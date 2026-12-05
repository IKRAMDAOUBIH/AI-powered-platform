"""Tests unitaires et d'intégration du sous-module C.7 (export DOCX et gestion des versions)."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from docx import Document

from module_C.config import ModuleCSettings
from module_C.evaluation.eval_generation import _offline_faithful_responder
from module_C.evaluation.eval_retrieval import build_fictional_eval_corpus
from module_C.export import LocalVersionManager, build_proposal_docx
from module_C.generation import FakeLLMClient, ProposalGenerator, apply_user_edit
from module_C.indexing import HashEmbeddingProvider, LocalPersistentVectorStore, index_documents_batch
from module_C.integration_b import load_dce_extraction_file, normalize_dce_extraction
from module_C.retrieval import HybridRetriever
from module_C.schemas import PROPOSAL_SECTIONS
from module_C.tests.conftest import AGORA_RESULT_JSON
from module_C.verification import verify_proposal


def _build_full_proposal_and_report():
    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)
    docs, _ = build_fictional_eval_corpus()
    embedder = HashEmbeddingProvider(dimension=256)
    store = LocalPersistentVectorStore()
    index_documents_batch(docs, embedder, store, owner_id=1)

    cfg = ModuleCSettings(retrieval_min_cosine=0.10)
    gen = ProposalGenerator(
        HybridRetriever(store, embedder, settings=cfg),
        FakeLLMClient(_offline_faithful_responder),
        settings=cfg,
    )
    sections = gen.generate_all_sections(
        analysis,
        owner_id=1,
        company_id=1,
        company_name="Atlas Fluides Ingénierie (FICTIF)",
    )
    # Ajoute un tableau Markdown, une liste et un bloc [INFORMATION MANQUANTE] dans moyens_materiels
    sections["moyens_materiels"] = apply_user_edit(
        sections["moyens_materiels"],
        (
            "### Parc matériel mobilisé\n"
            "Les équipements décrits ci-dessous sont disponibles en **propriété** [S1] :\n\n"
            "| Équipement | Quantité | Statut |\n"
            "| --- | --- | --- |\n"
            "| Pompes d'épreuve hydraulique 40 bars | 3 | Propriété |\n"
            "| Postes de soudure PEHD électrofusion | 2 | Propriété |\n\n"
            "- Étalonnage annuel vérifié\n"
            "- Disponibilité immédiate sur Rabat\n\n"
            "> Engagement qualité conforme ISO 9001 [S1].\n\n"
            "[INFORMATION MANQUANTE : Joindre les certificats d'étalonnage 2026]\n"
        ),
        analysis=analysis,
    )
    report = verify_proposal(analysis, sections, company_name="Atlas Fluides Ingénierie (FICTIF)")
    return analysis, sections, report


def test_build_proposal_docx_creates_valid_structured_word_file(tmp_path: Path):
    analysis, sections, report = _build_full_proposal_and_report()
    out_path = tmp_path / "Memoire_Technique_008_2026.docx"

    res = build_proposal_docx(
        analysis=analysis,
        sections=sections,
        output_path=out_path,
        company_name="Atlas Fluides Ingénierie (FICTIF)",
        version_number=1,
        version_label="Version initiale validée",
        verification_report=report,
    )

    assert out_path.is_file()
    assert res.size_bytes > 10_000
    assert len(res.sha256) == 64
    assert res.sections_included == 9
    assert res.missing_info_count >= 1

    # Relecture réelle via python-docx : vérifie structure, titres, tableaux, en-têtes/pieds
    doc = Document(str(out_path))
    all_para_texts = [p.text for p in doc.paragraphs]
    full_text = "\n".join(all_para_texts)

    # Page de garde + sommaire + synthèse + 9 sections + annexe
    assert "MÉMOIRE TECHNIQUE" in full_text
    assert "Sommaire" in full_text
    assert "Synthèse de conformité" in full_text
    assert "Annexe — Traçabilité des sources documentaires" in full_text

    h1_texts = [p.text for p in doc.paragraphs if p.style and p.style.name == "Heading 1"]
    for idx, (_, title) in enumerate(PROPOSAL_SECTIONS, start=1):
        assert any(f"{idx}. {title}" == h for h in h1_texts), f"Titre manquant : {idx}. {title}"

    # Vérifie que les tableaux (couverture, plan, synthèse C.6, matériel, annexe sources) sont de vrais tableaux Word
    assert len(doc.tables) >= 5
    mat_table_text = " ".join(
        cell.text for tbl in doc.tables for row in tbl.rows for cell in row.cells
    )
    assert "Atlas Fluides Ingénierie (FICTIF)" in mat_table_text
    assert "Pompes d'épreuve hydraulique 40 bars" in mat_table_text
    assert "008/2026" in mat_table_text

    # En-tête et pied de page
    assert "008/2026" in doc.sections[0].header.paragraphs[0].text
    footer_xml = doc.sections[0].footer._element.xml
    assert "PAGE" in footer_xml
    assert "NUMPAGES" in footer_xml

    # Vérifie la présence du champ TOC XML et de `w:updateFields` dans settings.xml
    with zipfile.ZipFile(out_path, "r") as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        settings_xml = zf.read("word/settings.xml").decode("utf-8")
    assert "TOC" in doc_xml
    assert "updateFields" in settings_xml


def test_build_proposal_docx_sanitizes_control_characters(tmp_path: Path):
    """Vérifie qu'un caractère de contrôle PDF (\x00, \x0b) ne casse jamais la génération Word."""
    analysis, sections, report = _build_full_proposal_and_report()
    sections["comprehension_besoin"] = sections["comprehension_besoin"].model_copy(
        update={"content_markdown": "### Analyse\nTexte avec \x00nul et \x0bvertical tab [S1]."}
    )
    out = tmp_path / "sanitized.docx"
    res = build_proposal_docx(
        analysis=analysis,
        sections=sections,
        output_path=out,
        company_name="Test\x0cSARL",
        verification_report=report,
    )
    assert res.size_bytes > 5000
    doc = Document(str(out))
    assert any("Texte avec nul et vertical tab" in p.text for p in doc.paragraphs)


def test_local_version_manager_create_list_download_and_restore(tmp_path: Path):
    analysis, sections, report = _build_full_proposal_and_report()
    mgr = LocalVersionManager(tmp_path / "versions")

    # Version 1
    v1 = mgr.create_version(
        analysis=analysis,
        sections=sections,
        company_name="Atlas Fluides Ingénierie (FICTIF)",
        label="Brouillon initial",
        verification_report=report,
        created_by="alice@example.com",
    )
    assert v1.version_number == 1
    assert v1.docx_export is not None
    assert Path(v1.docx_export.file_path).is_file()

    # Modification puis Version 2
    edited_sections = dict(sections)
    edited_sections["presentation_entreprise"] = apply_user_edit(
        edited_sections["presentation_entreprise"],
        "### Présentation V2\nTexte modifié pour la version 2 [S1].",
        analysis=analysis,
    )
    v2 = mgr.create_version(
        analysis=analysis,
        sections=edited_sections,
        company_name="Atlas Fluides Ingénierie (FICTIF)",
        label="Après relecture chef de projet",
        verification_report=report,
        created_by="bob@example.com",
    )
    assert v2.version_number == 2
    assert v2.docx_export is not None
    assert v2.docx_export.sha256 != v1.docx_export.sha256

    # Liste des versions
    versions = mgr.list_versions()
    assert [v.version_number for v in versions] == [1, 2]
    assert versions[1].label == "Après relecture chef de projet"

    # Restauration de v1 (doit retrouver le texte v1 sans détruire v2)
    restored = mgr.restore_sections(1)
    assert "Présentation V2" not in restored["presentation_entreprise"].content_markdown
    assert len(mgr.list_versions()) == 2

    with pytest.raises(FileNotFoundError, match="v99"):
        mgr.get_version(99)
