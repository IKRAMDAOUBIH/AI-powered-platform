"""Tests unitaires et d'intégration du sous-module C.3 (recherche hybride, filtres, anti-bruit, évaluation)."""

from __future__ import annotations

from module_C.evaluation.eval_retrieval import build_fictional_eval_corpus, evaluate_retriever
from module_C.indexing import (
    HashEmbeddingProvider,
    LocalPersistentVectorStore,
    index_documents_batch,
)
from module_C.integration_b import load_dce_extraction_file, normalize_dce_extraction
from module_C.retrieval import (
    HybridRetriever,
    build_query_from_analysis,
    default_doc_types_for_section,
    fuse_rrf,
)
from module_C.schemas import (
    PROPOSAL_SECTIONS,
    DocumentChunk,
    RetrievalFilters,
    SearchHit,
)
from module_C.tests.conftest import AGORA_RESULT_JSON


def _chunk(uid: str, doc_uid: str, doc_type: str, text: str) -> DocumentChunk:
    return DocumentChunk(
        chunk_uid=uid,
        document_uid=doc_uid,
        company_id=1,
        owner_id=1,
        document_name=f"{doc_uid}.pdf",
        doc_type=doc_type,  # type: ignore[arg-type]
        chunk_index=0,
        section_title="Section",
        page_start=1,
        page_end=1,
        text=text,
        token_count=20,
        metadata={"language": "fr", "years_mentioned": [2024], "certifications_mentioned": ["ISO 9001"]},
    )


def test_rrf_fusion_promotes_consensus_document():
    """Un document bien classé à la fois en sémantique et en lexical passe devant les autres."""
    c_only_sem = _chunk("u1", "d1", "methodologie", "Contenu sémantique uniquement")
    c_both = _chunk("u2", "d2", "methodologie", "Contenu pertinent en sémantique et lexical")
    c_only_lex = _chunk("u3", "d3", "methodologie", "Contenu lexical uniquement")

    sem = [
        SearchHit(chunk=c_only_sem, score_semantic=0.82),
        SearchHit(chunk=c_both, score_semantic=0.78),
    ]
    lex = [
        SearchHit(chunk=c_both, score_lexical=1.9),
        SearchHit(chunk=c_only_lex, score_lexical=1.5),
    ]

    fused = fuse_rrf(sem, lex, rrf_k=60, semantic_weight=0.65, lexical_weight=0.35)
    assert fused[0].chunk.chunk_uid == "u2"
    assert fused[0].score_semantic == 0.78
    assert fused[0].score_lexical == 1.9


def test_section_mapping_covers_all_9_sections_with_real_agora_dce():
    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)

    for section_key, _ in PROPOSAL_SECTIONS:
        doc_types = default_doc_types_for_section(section_key)
        assert len(doc_types) >= 2
        query, reqs, types = build_query_from_analysis(section_key, analysis)
        assert len(query) > 30
        assert len(reqs) >= 1
        assert types == doc_types

    # Vérifie que les sections techniques intègrent bien des termes du BPU réel
    q_mat, _, _ = build_query_from_analysis("moyens_materiels", analysis)
    assert "PEHD" in q_mat or "Tuyauterie" in q_mat or "compteur" in q_mat


def test_hybrid_retriever_filters_noise_and_respects_metadata():
    docs, _ = build_fictional_eval_corpus()
    embedder = HashEmbeddingProvider(dimension=256)
    store = LocalPersistentVectorStore()
    index_documents_batch(docs, embedder, store, owner_id=1)
    retriever = HybridRetriever(store, embedder)

    # 1. Requête vide
    empty = retriever.retrieve("   ")
    assert empty.evidences == []
    assert empty.warnings

    # 2. Requête hors sujet : doit être rejetée (0 extrait)
    ood = retriever.retrieve(
        "Tracteurs agricoles semences blé irrigation élevage bovin",
        filters=RetrievalFilters(owner_id=1, company_id=1),
        min_semantic_score=0.25,
    )
    assert ood.evidences == []
    assert ood.filtered_out_low_score > 0
    assert ood.warnings

    # 3. Filtre par certification (ISO 45001)
    iso45 = retriever.retrieve(
        "sécurité chantier prévention risques certification ISO 45001",
        filters=RetrievalFilters(owner_id=1, company_id=1, required_certifications=["ISO 45001"]),
        min_semantic_score=0.15,
    )
    assert iso45.evidences
    assert all("ISO 45001" in ev.text.upper() or "ISO 45001" in (ev.metadata.get("certifications_mentioned") or []) for ev in iso45.evidences)
    assert iso45.evidences[0].citation_id == "S1"

    # 4. Filtre `min_year` strict (2026 n'existe dans aucun document -> 0 résultat)
    future = retriever.retrieve(
        "pompes épreuve hydraulique PEHD",
        filters=RetrievalFilters(owner_id=1, company_id=1, min_year=2026),
        min_semantic_score=0.10,
    )
    assert future.evidences == []

    # 5. Isolation `owner_id`
    other_owner = retriever.retrieve(
        "pompes épreuve hydraulique PEHD",
        filters=RetrievalFilters(owner_id=999, company_id=1),
        min_semantic_score=0.10,
    )
    assert other_owner.evidences == []


def test_retriever_broad_fallback_and_diversity_cap():
    docs, _ = build_fictional_eval_corpus()
    embedder = HashEmbeddingProvider(dimension=256)
    store = LocalPersistentVectorStore()
    index_documents_batch(docs, embedder, store, owner_id=1)
    retriever = HybridRetriever(store, embedder)

    # Demande `doc_types=["memoire_technique"]` (absent du corpus) :
    # - sans fallback -> 0 résultat
    no_fb = retriever.retrieve(
        "pompes épreuve hydraulique soudure PEHD",
        filters=RetrievalFilters(owner_id=1, company_id=1, doc_types=["memoire_technique"]),
        min_semantic_score=0.15,
        allow_broad_fallback=False,
    )
    assert no_fb.evidences == []
    assert no_fb.fallback_used is False

    # - avec fallback -> retrouve le parc matériel et signale clairement `fallback_used=True`
    with_fb = retriever.retrieve(
        "pompes épreuve hydraulique soudure PEHD",
        filters=RetrievalFilters(owner_id=1, company_id=1, doc_types=["memoire_technique"]),
        min_semantic_score=0.15,
        allow_broad_fallback=True,
    )
    assert with_fb.fallback_used is True
    assert with_fb.evidences
    assert with_fb.evidences[0].doc_type == "materiel"
    assert any("élargie" in w for w in with_fb.warnings)


def test_retrieve_for_section_driven_by_real_agora_rabat_dce():
    """Chaîne réelle Module B (agora_rabat) -> C.3 Retriever sur le corpus entreprise."""
    dce = load_dce_extraction_file(AGORA_RESULT_JSON)
    analysis = normalize_dce_extraction(dce)

    docs, _ = build_fictional_eval_corpus()
    embedder = HashEmbeddingProvider(dimension=256)
    store = LocalPersistentVectorStore()
    index_documents_batch(docs, embedder, store, owner_id=1)
    retriever = HybridRetriever(store, embedder)

    r_hum = retriever.retrieve_for_section(
        "moyens_humains", analysis, owner_id=1, company_id=1, top_k=3, min_semantic_score=0.10
    )
    assert r_hum.section_key == "moyens_humains"
    assert r_hum.evidences
    assert any(ev.doc_type in ("cv", "rh") for ev in r_hum.evidences)

    r_mat = retriever.retrieve_for_section(
        "moyens_materiels", analysis, owner_id=1, company_id=1, top_k=3, min_semantic_score=0.10
    )
    assert r_mat.evidences
    assert r_mat.evidences[0].doc_type == "materiel"

    r_qual = retriever.retrieve_for_section(
        "assurance_qualite", analysis, owner_id=1, company_id=1, top_k=3, min_semantic_score=0.10
    )
    assert r_qual.evidences
    assert any(ev.doc_type in ("methodologie", "certification") for ev in r_qual.evidences)


def test_retrieval_evaluation_benchmark():
    """Vérifie le benchmark C.3 : Recall@3 élevé, MRR élevé et 100 % de rejet des requêtes hors sujet."""
    embedder = HashEmbeddingProvider(dimension=256)
    sem = evaluate_retriever(embedder, hybrid=False, top_k=3, min_semantic_score=0.20)
    hyb = evaluate_retriever(embedder, hybrid=True, top_k=3, min_semantic_score=0.20)

    assert hyb.recall_at_k >= 0.85
    assert hyb.mrr >= 0.85
    assert hyb.noise_rejection_rate == 1.0
    assert hyb.recall_at_k >= sem.recall_at_k


def test_retriever_deduplication_diversity_cap_and_language_filter():
    """Vérifie le plafond `max_per_doc`, la déduplication exacte et le filtre `language`."""
    embedder = HashEmbeddingProvider(dimension=128)
    store = LocalPersistentVectorStore()

    c1 = _chunk("u1", "doc-A", "cv", "Ingénieur fluides climatisation CVC plomberie bâtiment public")
    c2 = _chunk("u2", "doc-A", "cv", "Ingénieur fluides climatisation CVC plomberie bâtiment public")  # doublon exact
    c3 = _chunk("u3", "doc-A", "cv", "Chef de projet fluides climatisation CVC chantier hôpital")
    c4 = _chunk("u4", "doc-B", "cv", "Ingénieur fluides CVC désenfumage expérience Maroc")
    c4.metadata["language"] = "en"

    store.upsert_document([c1, c2, c3], embedder.embed_documents([c1.text, c2.text, c3.text]))
    store.upsert_document([c4], embedder.embed_documents([c4.text]))
    retriever = HybridRetriever(store, embedder)

    # Plafond max_per_doc=1 : ne garde au plus qu'un chunk de doc-A + un chunk de doc-B
    res = retriever.retrieve(
        "Ingénieur fluides climatisation CVC",
        filters=RetrievalFilters(owner_id=1, company_id=1),
        top_k=5,
        max_per_doc=1,
        min_semantic_score=0.10,
    )
    doc_uids = [ev.document_uid for ev in res.evidences]
    assert doc_uids.count("doc-A") == 1
    assert "doc-B" in doc_uids

    # Filtre language="fr" exclut doc-B ("en") et déduplique c1/c2
    res_fr = retriever.retrieve(
        "Ingénieur fluides climatisation CVC",
        filters=RetrievalFilters(owner_id=1, company_id=1, language="fr"),
        top_k=5,
        max_per_doc=5,
        min_semantic_score=0.10,
    )
    assert all(ev.document_uid == "doc-A" for ev in res_fr.evidences)
    assert len(res_fr.evidences) == 2  # c1 + c3 (c2 dédupliqué !)
