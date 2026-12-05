"""Tests unitaires et d'intégration des sous-modules C.4 (prompts) et C.5 (RAG + LLM)."""

from __future__ import annotations

import io
import json
import os
import urllib.error

import pytest

from module_C.config import ModuleCSettings
from module_C.evaluation.eval_retrieval import build_fictional_eval_corpus
from module_C.generation import (
    SECTION_SPECS,
    FakeLLMClient,
    LLMError,
    OpenAICompatibleLLMClient,
    ProposalGenerator,
    apply_user_edit,
    build_section_prompt,
    create_llm_client,
    extract_citations,
    extract_missing_info,
)
from module_C.indexing import (
    HashEmbeddingProvider,
    LocalPersistentVectorStore,
    index_documents_batch,
)
from module_C.integration_b import load_dce_extraction_file, normalize_dce_extraction
from module_C.retrieval import HybridRetriever
from module_C.schemas import PROPOSAL_SECTIONS, RetrievedEvidence
from module_C.tests.conftest import AGORA_RESULT_JSON


def _setup_corpus_and_dce(dim: int = 256):
    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)
    docs, _ = build_fictional_eval_corpus()
    embedder = HashEmbeddingProvider(dimension=dim)
    store = LocalPersistentVectorStore()
    index_documents_batch(docs, embedder, store, owner_id=1)
    retriever = HybridRetriever(store, embedder)
    return analysis, retriever


# ---------------------------------------------------------------------------
# C.4 : Prompts structurés pour les 9 sections
# ---------------------------------------------------------------------------


def test_all_9_sections_have_prompts_with_anti_hallucination_rules():
    analysis, _ = _setup_corpus_and_dce()

    ev = RetrievedEvidence(
        citation_id="S1",
        chunk_uid="chk-1",
        document_uid="doc-1",
        document_name="Parc_Materiel_FICTIF.pdf",
        doc_type="materiel",
        section_title="Équipements",
        page_start=1,
        page_end=1,
        text="3 pompes d'épreuve hydraulique 40 bars et 2 postes de soudure PEHD.",
        excerpt="3 pompes d'épreuve hydraulique 40 bars…",
        score_final=0.91,
    )

    assert set(SECTION_SPECS.keys()) == {k for k, _ in PROPOSAL_SECTIONS}
    for key, title in PROPOSAL_SECTIONS:
        bundle = build_section_prompt(
            key,
            analysis,
            [ev],
            company_name="Atlas Fluides (FICTIF)",
            company_description="Entreprise spécialisée en génie climatique.",
            user_instructions="Mettre l'accent sur la sécurité chantier.",
        )
        assert bundle.section_key == key
        assert title in bundle.user
        assert "N'INVENTE JAMAIS" in bundle.system
        assert "[INFORMATION MANQUANTE" in bundle.system
        assert "[S1]" in bundle.user
        assert "Parc_Materiel_FICTIF.pdf" in bundle.user
        assert "Atlas Fluides (FICTIF)" in bundle.user
        assert "008/2026" in bundle.user
        assert bundle.citation_ids == ["S1"]
        assert len(bundle.requirement_ids) >= 1


def test_prompt_builder_respects_budget_and_reports_truncation():
    analysis, _ = _setup_corpus_and_dce()
    huge_evidences = [
        RetrievedEvidence(
            citation_id=f"S{i}",
            chunk_uid=f"chk-{i}",
            document_uid="doc-1",
            document_name=f"Doc_{i}.pdf",
            doc_type="methodologie",
            page_start=i,
            page_end=i,
            text=("Procédure détaillée de contrôle qualité et sécurité chantier. " * 40),
            excerpt="Procédure détaillée…",
        )
        for i in range(1, 6)
    ]
    tight_settings = ModuleCSettings(prompt_max_chars=5200)
    bundle = build_section_prompt(
        "methodologie",
        analysis,
        huge_evidences,
        settings=tight_settings,
    )
    assert len(bundle.truncated_evidence_ids) >= 1
    assert len(bundle.citation_ids) >= 1


# ---------------------------------------------------------------------------
# C.5 : Client LLM compatible Ollama / OpenAI
# ---------------------------------------------------------------------------


def test_openai_compatible_llm_client_native_and_v1_endpoints(monkeypatch: pytest.MonkeyPatch):
    import module_C.generation.llm as llm_mod

    seen_requests: list[tuple[str, dict]] = []

    class _FakeResp:
        def __init__(self, payload: dict):
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_open(req, timeout=None):
        payload = json.loads(req.data.decode("utf-8"))
        seen_requests.append((req.full_url, payload))
        if req.full_url.endswith("/api/chat"):
            return _FakeResp(
                {
                    "model": "qwen2.5:3b",
                    "message": {"role": "assistant", "content": "### Réponse Ollama [S1]"},
                    "prompt_eval_count": 120,
                    "eval_count": 45,
                }
            )
        if req.full_url.endswith("/v1/chat/completions"):
            return _FakeResp(
                {
                    "model": "gpt-compatible",
                    "choices": [{"message": {"content": '{"ok": true}'}}],
                    "usage": {"prompt_tokens": 90, "completion_tokens": 12},
                }
            )
        raise AssertionError(f"URL inattendue : {req.full_url}")

    monkeypatch.setattr(llm_mod, "open_http_request", _fake_open)

    # 1. Mode natif Ollama (`/api/chat` avec num_ctx=8192)
    c_ollama = OpenAICompatibleLLMClient(
        model_name="qwen2.5:3b",
        base_url="http://localhost:11434",
        num_ctx=8192,
    )
    r1 = c_ollama.generate("sys", "usr")
    assert r1.content == "### Réponse Ollama [S1]"
    assert r1.usage.prompt_tokens == 120
    assert r1.usage.completion_tokens == 45
    assert seen_requests[0][0] == "http://localhost:11434/api/chat"
    assert seen_requests[0][1]["options"]["num_ctx"] == 8192

    # 2. Mode OpenAI `/v1/chat/completions` + json_mode
    c_v1 = create_llm_client(
        ModuleCSettings(llm_model="gpt-compatible", llm_base_url="https://api.exemple/v1", llm_api_key="k")
    )
    r2 = c_v1.generate("sys", "usr", json_mode=True)
    assert r2.content == '{"ok": true}'
    assert seen_requests[1][0] == "https://api.exemple/v1/chat/completions"
    assert seen_requests[1][1]["response_format"] == {"type": "json_object"}

    # 3. Erreurs réseau / HTTP / réponse vide
    monkeypatch.setattr(
        llm_mod,
        "open_http_request",
        lambda req, timeout=None: (_ for _ in ()).throw(urllib.error.URLError("down")),
    )
    with pytest.raises(LLMError, match="Impossible de joindre le serveur LLM"):
        c_ollama.generate("sys", "usr")

    monkeypatch.setattr(
        llm_mod,
        "open_http_request",
        lambda req, timeout=None: (_ for _ in ()).throw(
            urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b"model not found"))
        ),
    )
    with pytest.raises(LLMError, match="Erreur HTTP 404"):
        c_ollama.generate("sys", "usr")


# ---------------------------------------------------------------------------
# C.5 : Pipeline RAG complet, citations, détection des manques, édition
# ---------------------------------------------------------------------------


def test_rag_generate_section_with_sources_citations_and_missing_info():
    analysis, retriever = _setup_corpus_and_dce()

    def _responder(system: str, user: str) -> str:
        second = "[S2]" if "[S2]" in user else "[S1]"
        return (
            "### Équipe mobilisée et organisation des moyens humains\n"
            "Les moyens humains et le personnel affecté aux travaux sont pilotés par Karim Benali, "
            "ingénieur d'État en Génie Énergétique [S1].\n"
            f"L'organigramme du personnel, la méthodologie et l'organisation de chantier découlent "
            f"directement de cette équipe dédiée et prévoient un suivi structuré {second}.\n"
            "[INFORMATION MANQUANTE : Fournir l'attestation de visite des lieux signée — exigé par REQ-005]"
        )

    llm = FakeLLMClient(_responder)
    gen = ProposalGenerator(
        retriever,
        llm,
        settings=ModuleCSettings(retrieval_min_cosine=0.10),
    )
    sec = gen.generate_section(
        "moyens_humains",
        analysis,
        owner_id=1,
        company_id=1,
        company_name="Atlas Fluides (FICTIF)",
    )

    assert sec.status == "generated"
    assert sec.is_edited is False
    assert sec.available_sources
    assert "S1" in sec.cited_source_ids
    assert sec.invalid_citations == []
    assert sec.generation_meta["llm_called"] is True
    assert len(sec.missing_info) == 1
    assert sec.missing_info[0].requirement_ids == ["REQ-005"]
    assert len(sec.requirements_addressed) >= 1
    assert any(s.document_name.endswith(".docx") for s in sec.cited_sources)


def test_rag_detects_hallucinated_citation_and_missing_citations():
    analysis, retriever = _setup_corpus_and_dce()

    # Cas 1 : le LLM invente [S99] qui n'existe pas dans les sources fournies
    bad_cit_llm = FakeLLMClient(lambda s, u: "### Moyens\nNous avons 50 camions [S1] et 10 grues [S99].")
    gen = ProposalGenerator(
        retriever,
        bad_cit_llm,
        settings=ModuleCSettings(retrieval_min_cosine=0.10),
    )
    sec = gen.generate_section("moyens_materiels", analysis, owner_id=1, company_id=1)
    assert sec.cited_source_ids == ["S1"]
    assert sec.invalid_citations == ["S99"]
    assert any("Citation(s) invalide(s)" in w for w in sec.warnings)

    # Cas 2 : des sources existent mais le LLM oublie de citer [Sx]
    no_cit_llm = FakeLLMClient(lambda s, u: "### Moyens\nTexte sans aucune citation entre crochets.")
    gen2 = ProposalGenerator(
        retriever,
        no_cit_llm,
        settings=ModuleCSettings(retrieval_min_cosine=0.10),
    )
    sec2 = gen2.generate_section("moyens_materiels", analysis, owner_id=1, company_id=1)
    assert sec2.cited_source_ids == []
    assert any("ne cite aucune source" in w for w in sec2.warnings)


def test_rag_refuses_to_invent_when_no_company_evidence_exists():
    """Si l'entreprise n'a aucun document indexé, le LLM n'est même pas appelé : trame honnête."""
    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)
    embedder = HashEmbeddingProvider(dimension=128)
    empty_store = LocalPersistentVectorStore()
    retriever = HybridRetriever(empty_store, embedder)
    llm = FakeLLMClient()

    gen = ProposalGenerator(retriever, llm)
    sec = gen.generate_section("moyens_materiels", analysis, owner_id=1, company_id=1)

    assert llm.calls == []  # Aucun appel LLM inutile / risqué !
    assert sec.status == "skeleton_no_evidence"
    assert sec.generation_meta["llm_called"] is False
    assert sec.available_sources == []
    assert len(sec.missing_info) >= 1
    assert "[INFORMATION MANQUANTE" in sec.content_markdown


def test_generate_all_9_sections_and_apply_user_edit():
    analysis, retriever = _setup_corpus_and_dce()
    llm = FakeLLMClient(
        lambda s, u: "### Synthèse\nContenu fondé sur les pièces de l'entreprise [S1].\n"
    )
    gen = ProposalGenerator(
        retriever,
        llm,
        settings=ModuleCSettings(retrieval_min_cosine=0.10),
    )

    all_secs = gen.generate_all_sections(analysis, owner_id=1, company_id=1)
    assert list(all_secs.keys()) == [k for k, _ in PROPOSAL_SECTIONS]
    assert all(sec.status == "generated" for sec in all_secs.values())

    # Édition utilisateur sur `moyens_materiels`
    edited = apply_user_edit(
        all_secs["moyens_materiels"],
        "### Matériel validé par l'ingénieur\n"
        "Mise à disposition de 3 pompes d'épreuve hydraulique 40 bars [S1].\n"
        "[INFORMATION MANQUANTE : Ajouter le certificat d'étalonnage 2026]",
        analysis=analysis,
    )
    assert edited.status == "edited"
    assert edited.is_edited is True
    assert edited.cited_source_ids == ["S1"]
    assert edited.invalid_citations == []
    assert len(edited.missing_info) == 1


def test_extract_citations_and_missing_helpers():
    valid, invalid = extract_citations("Fait A [S2], Fait B [S1], Faux [S5], Doublon [S2].", {"S1", "S2"})
    assert valid == ["S2", "S1"]
    assert invalid == ["S5"]

    missing = extract_missing_info(
        "[INFORMATION MANQUANTE : Certificat ISO — exigé par REQ-010]\n"
        "Autre texte\n"
        "[INFORMATION MANQUANTE : Certificat ISO — exigé par REQ-010]\n"
        "[INFORMATION MANQUANTE : CV soudeur PEHD]"
    )
    assert len(missing) == 2
    assert missing[0].requirement_ids == ["REQ-010"]


@pytest.mark.skipif(
    os.getenv("MODULE_C_LIVE_LLM_TEST") != "1",
    reason="Définir MODULE_C_LIVE_LLM_TEST=1 pour lancer la génération live sur Ollama.",
)
def test_live_ollama_rag_generation_end_to_end():
    """Test bout-en-bout réel avec Ollama (`bge-m3` + `MODULE_C_LLM_MODEL`)."""
    from module_C.indexing import OllamaEmbeddingProvider

    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)
    docs, _ = build_fictional_eval_corpus()

    embedder = OllamaEmbeddingProvider(model_name="bge-m3", base_url="http://localhost:11434/v1", dimension=1024)
    store = LocalPersistentVectorStore()
    index_documents_batch(docs, embedder, store, owner_id=1)
    retriever = HybridRetriever(store, embedder)

    cfg = ModuleCSettings(
        llm_model=os.getenv("MODULE_C_LLM_MODEL", "qwen2.5:3b"),
        llm_base_url=os.getenv("MODULE_C_LLM_BASE_URL", "http://localhost:11434"),
        retrieval_min_cosine=0.40,
    )
    llm = create_llm_client(cfg)
    gen = ProposalGenerator(retriever, llm, settings=cfg)

    sec = gen.generate_section(
        "moyens_materiels",
        analysis,
        owner_id=1,
        company_id=1,
        company_name="Atlas Fluides (FICTIF)",
    )
    assert sec.status == "generated"
    assert sec.invalid_citations == []
    assert sec.cited_source_ids
    assert "PEHD" in sec.content_markdown or "hydraulique" in sec.content_markdown.lower()
