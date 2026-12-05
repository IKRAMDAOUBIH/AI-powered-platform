"""Orchestrateur C.2 : chunking → calcul des embeddings → indexation persistante."""

from __future__ import annotations

import time
from typing import Sequence

from module_C.config import ModuleCSettings, load_settings
from module_C.indexing.chunking import chunk_document
from module_C.indexing.embeddings import EmbeddingProvider
from module_C.indexing.store import VectorStore
from module_C.schemas import IndexedDocumentResult, PreprocessedDocument


def _embedding_input_text(section_title: str | None, doc_type: str, text: str) -> str:
    """Enrichit légèrement le texte envoyé au modèle d'embeddings avec son contexte de section."""
    prefix_parts = [f"Type: {doc_type}"]
    if section_title and section_title.lower() not in text[:160].lower():
        prefix_parts.append(f"Section: {section_title}")
    return f"[{' | '.join(prefix_parts)}]\n{text}"


def index_document(
    doc: PreprocessedDocument,
    embedder: EmbeddingProvider,
    store: VectorStore,
    *,
    document_id: int | None = None,
    owner_id: int | None = None,
    settings: ModuleCSettings | None = None,
) -> IndexedDocumentResult:
    """Découpe, vectorise et persiste un document prétraité (idempotent)."""
    t0 = time.perf_counter()
    cfg = settings or load_settings()

    chunks = chunk_document(
        doc,
        document_id=document_id,
        owner_id=owner_id,
        settings=cfg,
    )

    if chunks:
        texts = [_embedding_input_text(ch.section_title, ch.doc_type, ch.text) for ch in chunks]
        vectors = embedder.embed_documents(texts)
        store.upsert_document(chunks, vectors)
    else:
        store.delete_document(document_uid=doc.document_uid, document_id=document_id)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return IndexedDocumentResult(
        document_uid=doc.document_uid,
        document_id=document_id,
        document_name=doc.original_name,
        doc_type=doc.classification.doc_type,
        chunk_count=len(chunks),
        embedding_model=embedder.model_name,
        embedding_dim=embedder.dimension,
        duration_ms=elapsed_ms,
    )


def index_documents_batch(
    docs: Sequence[PreprocessedDocument],
    embedder: EmbeddingProvider,
    store: VectorStore,
    *,
    owner_id: int | None = None,
    settings: ModuleCSettings | None = None,
) -> list[IndexedDocumentResult]:
    """Indexe un lot de documents prétraités et retourne leurs résumés."""
    return [
        index_document(doc, embedder, store, owner_id=owner_id, settings=settings)
        for doc in docs
    ]
