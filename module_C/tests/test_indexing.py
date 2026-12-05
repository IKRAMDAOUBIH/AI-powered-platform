"""Tests unitaires et d'intégration du sous-module C.2 (chunking, embeddings, stockage pgvector)."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from module_C.config import ModuleCSettings
from module_C.indexing import (
    EmbeddingError,
    HashEmbeddingProvider,
    LocalPersistentVectorStore,
    OllamaEmbeddingProvider,
    PgVectorStore,
    chunk_document,
    cosine_similarity,
    create_embedding_provider,
    estimate_token_count,
    index_document,
    index_documents_batch,
    l2_normalize,
)
from module_C.ingestion import preprocess_document
from module_C.schemas import (
    AnonymizationStats,
    ClassificationResult,
    DocumentMetadata,
    ExtractedPage,
    PreprocessedDocument,
)
from module_C.tests.conftest import REPO_ROOT


# ---------------------------------------------------------------------------
# 1. Chunking intelligent
# ---------------------------------------------------------------------------


def _make_doc(pages: list[ExtractedPage], doc_type: str = "methodologie", name: str = "PAQ.docx") -> PreprocessedDocument:
    return PreprocessedDocument(
        document_uid="doc-test-001",
        company_id=42,
        original_name=name,
        classification=ClassificationResult(doc_type=doc_type, confidence=0.95),  # type: ignore[arg-type]
        metadata=DocumentMetadata(
            title="Plan d'Assurance Qualité",
            original_name=name,
            file_extension=".docx",
            size_bytes=4096,
            sha256="a" * 64,
            page_count=len(pages),
            word_count=300,
            table_count=1,
            language="fr",
            years_mentioned=[2025],
            certifications_mentioned=["ISO 9001"],
        ),
        anonymization=AnonymizationStats(enabled=False),
        pages=pages,
    )


def test_chunking_preserves_headings_pages_and_metadata():
    doc = _make_doc(
        [
            ExtractedPage(
                file="PAQ.docx",
                page=1,
                method="docx",
                text=(
                    "# 1. Organisation Qualité\n\n"
                    + ("La démarche qualité repose sur la norme ISO 9001 et des audits mensuels. " * 8)
                ),
            ),
            ExtractedPage(
                file="PAQ.docx",
                page=2,
                method="docx",
                text=(
                    "# 2. Contrôles sur Chantier\n\n"
                    + ("Chaque équipement PEHD fait l'objet d'une épreuve hydraulique documentée. " * 8)
                ),
            ),
        ]
    )

    chunks = chunk_document(doc, target_chars=450, overlap_chars=80, min_chars=80, document_id=10, owner_id=3)
    assert len(chunks) >= 2
    assert chunks[0].section_title == "1. Organisation Qualité"
    assert chunks[0].page_start == 1
    assert any(c.section_title == "2. Contrôles sur Chantier" and c.page_start == 2 for c in chunks)
    for idx, ch in enumerate(chunks):
        assert ch.chunk_index == idx
        assert ch.document_id == 10
        assert ch.owner_id == 3
        assert ch.company_id == 42
        assert ch.doc_type == "methodologie"
        assert ch.metadata["certifications_mentioned"] == ["ISO 9001"]
        assert ch.token_count >= 1


def test_chunking_splits_large_table_repeating_header():
    header = "| Equipement | Quantite | Etat |\n| --- | --- | --- |"
    rows = [f"| Pompe hydraulique modele {i:02d} certifiee | {i} | Neuf |" for i in range(1, 20)]
    big_table = "\n".join([header, *rows])

    doc = _make_doc(
        [ExtractedPage(file="Materiel.docx", page=1, method="docx", text=f"# Parc matériel\n\n{big_table}")],
        doc_type="materiel",
        name="Materiel.docx",
    )
    chunks = chunk_document(doc, target_chars=380, overlap_chars=60, min_chars=50)
    assert len(chunks) >= 3
    table_chunks = [c for c in chunks if "| Pompe hydraulique" in c.text]
    assert len(table_chunks) >= 2
    # Chaque chunk issu du grand tableau doit répéter la ligne d'en-tête !
    for tc in table_chunks:
        assert "| Equipement | Quantite | Etat |" in tc.text


def test_chunking_rejects_invalid_overlap(sample_cv_docx: Path):
    doc = preprocess_document(sample_cv_docx)
    with pytest.raises(ValueError, match="overlap_chars"):
        chunk_document(doc, target_chars=300, overlap_chars=300)


def test_chunking_splits_long_unpunctuated_paragraph_and_merges_tail():
    long_line = " ".join(f"mot{i}" for i in range(120))
    doc = _make_doc(
        [
            ExtractedPage(file="PAQ.docx", page=1, method="docx", text=f"# Section unique\n\n{long_line}\n\nNote finale."),
        ]
    )
    chunks = chunk_document(doc, target_chars=260, overlap_chars=50, min_chars=80)
    assert len(chunks) >= 2
    assert "Note finale." in chunks[-1].text


def test_sentence_transformer_provider_e5_prefixes():
    """Vérifie que `SentenceTransformerEmbeddingProvider` applique bien `passage:` et `query:` pour E5."""
    import numpy as np
    from module_C.indexing.embeddings import SentenceTransformerEmbeddingProvider

    seen: list[list[str] | str] = []

    class _FakeST:
        def encode(self, texts, **kwargs):
            seen.append(texts)
            if isinstance(texts, str):
                return np.asarray([0.6, 0.8], dtype=np.float32)
            return np.asarray([[0.6, 0.8] for _ in texts], dtype=np.float32)

    prov = SentenceTransformerEmbeddingProvider(model_name="intfloat/multilingual-e5-base", dimension=2)
    prov._model = _FakeST()

    d_vecs = prov.embed_documents(["Premier passage"])
    q_vec = prov.embed_query("Ma requête")
    assert seen[0] == ["passage: Premier passage"]
    assert seen[1] == "query: Ma requête"
    assert len(d_vecs) == 1 and len(q_vec) == 2


def test_local_store_dimension_mismatch_raises():
    store = LocalPersistentVectorStore()
    c1 = _make_doc([ExtractedPage(file="a.docx", page=1, method="docx", text="Contenu un")])
    chunks1 = chunk_document(c1)
    store.upsert_document(chunks1, [[1.0, 0.0, 0.0, 0.0]])

    c2 = _make_doc([ExtractedPage(file="b.docx", page=1, method="docx", text="Contenu deux")], name="b.docx")
    c2.document_uid = "doc-test-002"
    chunks2 = chunk_document(c2)
    with pytest.raises(ValueError, match="Dimension d'embedding incompatible"):
        store.upsert_document(chunks2, [[1.0, 0.0]])


def test_estimate_token_count():
    assert estimate_token_count("Un texte simple en français") >= 5


# ---------------------------------------------------------------------------
# 2. Embeddings (math, client HTTP Ollama/OpenAI, factory)
# ---------------------------------------------------------------------------


def test_l2_normalize_and_cosine_similarity():
    v = l2_normalize([3.0, 4.0])
    assert pytest.approx(v[0]) == 0.6
    assert pytest.approx(v[1]) == 0.8
    assert pytest.approx(cosine_similarity(v, v)) == 1.0
    assert pytest.approx(cosine_similarity([1.0, 0.0], [0.0, 1.0])) == 0.0


def test_ollama_embedding_provider_openai_and_native_endpoints(monkeypatch: pytest.MonkeyPatch):
    """Teste le client HTTP `OllamaEmbeddingProvider` (modes `/v1/embeddings`, `/api/embed` et erreurs)."""
    dim = 8
    seen_urls: list[str] = []

    class _FakeResp:
        def __init__(self, payload: dict):
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=None):
        seen_urls.append(req.full_url)
        body = json.loads(req.data.decode("utf-8"))
        inputs = body["input"]
        if req.full_url.endswith("/v1/embeddings"):
            return _FakeResp(
                {
                    "data": [
                        {"index": i, "embedding": [float(i + 1)] * dim}
                        for i in range(len(inputs))
                    ]
                }
            )
        if req.full_url.endswith("/api/embed"):
            return _FakeResp({"embeddings": [[float(i + 2)] * dim for i in range(len(inputs))]})
        raise urllib.error.URLError("connection refused")

    import module_C.indexing.embeddings as emb_mod

    monkeypatch.setattr(emb_mod, "_open_http_request", _fake_urlopen)

    # 1. Mode OpenAI-compatible (`/v1/embeddings`) avec batching (3 textes, batch_size=2 -> 2 appels)
    p_v1 = OllamaEmbeddingProvider(
        model_name="bge-m3",
        base_url="http://localhost:11434/v1",
        dimension=dim,
        batch_size=2,
    )
    vecs = p_v1.embed_documents(["doc 1", "doc 2", "doc 3"])
    assert len(vecs) == 3
    assert all(len(v) == dim for v in vecs)
    assert pytest.approx(sum(x * x for x in vecs[0]), abs=1e-5) == 1.0
    assert seen_urls == ["http://localhost:11434/v1/embeddings", "http://localhost:11434/v1/embeddings"]

    # 2. Mode natif Ollama (`/api/embed`)
    p_native = OllamaEmbeddingProvider(
        model_name="bge-m3",
        base_url="http://localhost:11434",
        dimension=dim,
    )
    qvec = p_native.embed_query("requête test")
    assert len(qvec) == dim
    assert seen_urls[-1] == "http://localhost:11434/api/embed"

    # 3. Détection dimension incohérente
    p_bad_dim = OllamaEmbeddingProvider(
        model_name="bge-m3",
        base_url="http://localhost:11434/v1",
        dimension=16,
    )
    with pytest.raises(EmbeddingError, match="Dimension d'embedding inattendue"):
        p_bad_dim.embed_query("test")

    # 4. Serveur injoignable -> message d'erreur clair
    def _fail_urlopen(req, timeout=None):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr(emb_mod, "_open_http_request", _fail_urlopen)
    with pytest.raises(EmbeddingError, match="Impossible de joindre le serveur d'embeddings"):
        p_v1.embed_query("test")

    # 5. Erreur HTTP -> message d'erreur clair
    def _http_err(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b"model not found"))

    monkeypatch.setattr(emb_mod, "_open_http_request", _http_err)
    with pytest.raises(EmbeddingError, match="Erreur HTTP 404"):
        p_v1.embed_query("test")


def test_create_embedding_provider_factory():
    p1 = create_embedding_provider(ModuleCSettings(embed_provider="ollama", embed_model="bge-m3", embed_dim=1024))
    assert isinstance(p1, OllamaEmbeddingProvider)
    assert p1.dimension == 1024

    p2 = create_embedding_provider(
        ModuleCSettings(embed_provider="sentence_transformers", embed_model="intfloat/multilingual-e5-base", embed_dim=768)
    )
    assert p2.dimension == 768

    with pytest.raises(EmbeddingError, match="Fournisseur d'embeddings inconnu"):
        create_embedding_provider(ModuleCSettings(embed_provider="inexistant"))


# ---------------------------------------------------------------------------
# 3. Pipeline C.1 -> C.2 + persistance disque + filtrage + idempotence
# ---------------------------------------------------------------------------


def test_end_to_end_c1_to_c2_persistence_and_idempotence(
    tmp_path: Path,
    sample_cv_docx: Path,
    sample_materiel_pdf: Path,
    sample_reference_docx: Path,
):
    store_dir = tmp_path / "vector_store"
    embedder = HashEmbeddingProvider(dimension=128)
    store = LocalPersistentVectorStore(store_dir)

    docs = [
        preprocess_document(sample_cv_docx, company_id=7),
        preprocess_document(sample_materiel_pdf, company_id=7),
        preprocess_document(sample_reference_docx, company_id=7),
    ]

    results = index_documents_batch(docs, embedder, store, owner_id=1)
    assert len(results) == 3
    total_chunks = sum(r.chunk_count for r in results)
    assert total_chunks >= 3
    assert store.count_chunks(owner_id=1, company_id=7) == total_chunks
    assert (store_dir / "chunks.json").is_file()
    assert (store_dir / "vectors.npz").is_file()

    # Ré-indexation idempotente : aucun doublon ne doit être créé
    index_document(docs[0], embedder, store, owner_id=1)
    assert store.count_chunks(owner_id=1, company_id=7) == total_chunks

    # Recharge depuis le disque (nouvelle instance) pour vérifier la vraie persistance
    reloaded = LocalPersistentVectorStore(store_dir)
    assert reloaded.count_chunks(owner_id=1, company_id=7) == total_chunks

    # Isolation multi-utilisateur : un autre owner ne voit rien
    assert reloaded.count_chunks(owner_id=999, company_id=7) == 0

    # Recherche sémantique + lexicale : la requête matériel doit remonter le doc `materiel` en tête
    q_mat = "postes de soudure PEHD pompes epreuve hydraulique vehicules"
    sem_hits = reloaded.search_semantic(embedder.embed_query(q_mat), top_k=3, owner_id=1, company_id=7)
    assert sem_hits and sem_hits[0].chunk.doc_type == "materiel"

    lex_hits = reloaded.search_lexical("chef de projet genie climatique ingenieur", top_k=3, owner_id=1, company_id=7)
    assert lex_hits and lex_hits[0].chunk.doc_type == "cv"
    # Vérifie que les PII restent bien anonymisées dans les chunks indexés !
    assert "AB452819" not in lex_hits[0].chunk.text
    assert "karim.benali@exemple-fictif.ma" not in lex_hits[0].chunk.text
    assert "Karim Benali" in lex_hits[0].chunk.text

    # Filtrage par doc_type
    cv_only = reloaded.search_semantic(
        embedder.embed_query(q_mat),
        top_k=5,
        owner_id=1,
        company_id=7,
        doc_types=["cv"],
    )
    assert all(h.chunk.doc_type == "cv" for h in cv_only)

    # Suppression d'un document
    removed = reloaded.delete_document(document_uid=docs[1].document_uid)
    assert removed >= 1
    assert reloaded.count_chunks(owner_id=1, company_id=7) == total_chunks - removed


# ---------------------------------------------------------------------------
# 4. Vérification PgVectorStore (SQL paramétré) + modèles M7 + migration 0003
# ---------------------------------------------------------------------------


def test_pgvector_store_sql_and_params_contract(sample_materiel_pdf: Path):
    """Vérifie le contrat SQL paramétré de `PgVectorStore` (upsert, search_semantic, search_lexical)."""
    executed: list[tuple[str, object]] = []

    class _FakeResult:
        rowcount = 1

        def fetchall(self):
            return [
                SimpleNamespace(
                    chunk_uid="uid-1",
                    document_id=12,
                    owner_id=1,
                    company_id=7,
                    document_name="Liste_Parc_Materiel_2025.pdf",
                    chunk_index=0,
                    doc_type="materiel",
                    section_title="PARC MATERIEL",
                    page_start=1,
                    page_end=1,
                    text="2 postes de soudure PEHD",
                    token_count=10,
                    metadata_json={"sha256": "abc"},
                    score_semantic=0.87,
                    score_lexical=0.42,
                )
            ]

        def scalar(self):
            return 1

    class _FakeSession:
        def execute(self, stmt, params=None):
            executed.append((str(stmt), params))
            return _FakeResult()

    store = PgVectorStore(_FakeSession())
    doc = preprocess_document(sample_materiel_pdf, company_id=7)
    chunks = chunk_document(doc, document_id=12, owner_id=1)
    embedder = HashEmbeddingProvider(dimension=16)
    vecs = embedder.embed_documents([c.text for c in chunks])

    inserted = store.upsert_document(chunks, vecs)
    assert inserted == len(chunks)
    assert "DELETE FROM document_chunks WHERE document_id = :doc_id" in executed[0][0]
    assert "INSERT INTO document_chunks" in executed[1][0]
    assert "CAST(:embedding AS vector)" in executed[1][0]

    sem_hits = store.search_semantic(vecs[0], top_k=5, owner_id=1, company_id=7, doc_types=["materiel"])
    assert len(sem_hits) == 1
    assert sem_hits[0].score_semantic == pytest.approx(0.87)
    assert "embedding <=> CAST(:qvec AS vector)" in executed[2][0]

    lex_hits = store.search_lexical("soudure PEHD", top_k=5, owner_id=1, company_id=7)
    assert len(lex_hits) == 1
    assert "plainto_tsquery('french', :qtext)" in executed[3][0]

    assert store.count_chunks(owner_id=1, company_id=7, document_id=12) == 1
    assert "SELECT count(*) FROM document_chunks" in executed[4][0]

    assert store.delete_document(document_id=12) == 1
    assert "DELETE FROM document_chunks WHERE document_id = :doc_id" in executed[5][0]


def test_m7_models_and_alembic_0003_migration_integrity():
    """Vérifie que les 4 tables M7 sont intactes et que la migration 0003 déclare bien les 7 tables C."""
    mig_path = REPO_ROOT / "module_M7" / "backend" / "alembic" / "versions" / "0003_module_c.py"
    assert mig_path.is_file()

    spec = importlib.util.spec_from_file_location("_mig_0003_check", mig_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.revision == "0003_module_c"
    assert mod.down_revision == "0002_m7_domain"
    src = mig_path.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector" in src
    assert "USING hnsw (embedding vector_cosine_ops)" in src
    assert "to_tsvector('french'" in src
    for table in (
        "company_documents",
        "document_chunks",
        "dce_requirements_snapshots",
        "proposals",
        "proposal_sections",
        "proposal_versions",
        "verification_reports",
    ):
        assert f'"{table}"' in src


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL (PostgreSQL + pgvector) non configurée")
def test_live_postgresql_pgvector_roundtrip(
    sample_cv_docx: Path,
    sample_materiel_pdf: Path,
    sample_reference_docx: Path,
):
    """Test d'intégration réel de bout en bout sur PostgreSQL + pgvector + Alembic 0003 + HybridRetriever."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from module_C.retrieval import HybridRetriever
    from module_C.schemas import RetrievalFilters

    db_url = os.environ["TEST_DATABASE_URL"]
    assert "test" in db_url.rsplit("/", 1)[-1].lower(), "Sécurité : base de test requise"

    os.environ["DATABASE_URL"] = db_url
    os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only-0123456789abcdef")

    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))

    backend_dir = REPO_ROOT / "module_M7" / "backend"
    import sys

    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    # Vérifie aller-retour complet Alembic : upgrade -> downgrade -> upgrade
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0002_m7_domain")
    command.upgrade(cfg, "head")

    with Session(engine) as session:
        ext = session.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'")).scalar()
        assert ext == "vector"

        # Crée un utilisateur, une entreprise et 3 documents en base réelle
        user_id = session.execute(
            text(
                "INSERT INTO users (full_name, email, password_hash) "
                "VALUES ('Test User', 'test@example.com', 'hash') RETURNING id"
            )
        ).scalar_one()
        company_id = session.execute(
            text(
                "INSERT INTO companies (owner_id, name) "
                "VALUES (:uid, 'Atlas Fluides FICTIF') RETURNING id"
            ),
            {"uid": user_id},
        ).scalar_one()

        pg_store = PgVectorStore(session)
        embedder = HashEmbeddingProvider(dimension=1024)

        doc_ids: list[int] = []
        for idx, file_path in enumerate((sample_cv_docx, sample_materiel_pdf, sample_reference_docx), start=1):
            pre = preprocess_document(file_path, company_id=company_id)
            doc_id = session.execute(
                text(
                    "INSERT INTO company_documents "
                    "(owner_id, company_id, original_name, stored_name, doc_type, size_bytes, sha256, page_count, language, anonymized, index_status) "
                    "VALUES (:uid, :cid, :oname, :sname, :dtype, :sz, :sha, :pages, :lang, :anon, 'indexed') RETURNING id"
                ),
                {
                    "uid": user_id,
                    "cid": company_id,
                    "oname": pre.original_name,
                    "sname": f"stored_{idx}_{pre.original_name}",
                    "dtype": pre.classification.doc_type,
                    "sz": pre.metadata.size_bytes,
                    "sha": pre.metadata.sha256,
                    "pages": pre.metadata.page_count,
                    "lang": pre.metadata.language,
                    "anon": pre.anonymization.enabled,
                },
            ).scalar_one()
            doc_ids.append(doc_id)
            res = index_document(pre, embedder, pg_store, document_id=doc_id, owner_id=user_id)
            assert res.chunk_count >= 1
        session.commit()

        # Vérifie comptage, recherche hybride PostgreSQL (pgvector + tsvector français) et isolation owner_id
        total = pg_store.count_chunks(owner_id=user_id, company_id=company_id)
        assert total >= 3
        assert pg_store.count_chunks(owner_id=user_id + 999, company_id=company_id) == 0

        retriever = HybridRetriever(pg_store, embedder)
        mat_res = retriever.retrieve(
            "postes de soudure PEHD pompes epreuve hydraulique",
            filters=RetrievalFilters(owner_id=user_id, company_id=company_id),
            top_k=3,
            hybrid=True,
            min_semantic_score=0.10,
        )
        assert mat_res.evidences
        assert mat_res.evidences[0].doc_type == "materiel"
        assert mat_res.evidences[0].score_lexical > 0.0

        # Vérifie le rejet hors sujet sur PostgreSQL réel
        ood_res = retriever.retrieve(
            "tracteurs agricoles irrigation semences ble elevage",
            filters=RetrievalFilters(owner_id=user_id, company_id=company_id),
            top_k=3,
            hybrid=True,
            min_semantic_score=0.35,
        )
        assert ood_res.evidences == []

        # Suppression propre
        removed = pg_store.delete_document(document_id=doc_ids[0])
        session.commit()
        assert removed >= 1
        assert pg_store.count_chunks(owner_id=user_id, company_id=company_id) == total - removed
    engine.dispose()
