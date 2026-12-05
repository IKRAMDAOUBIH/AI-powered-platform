"""Sous-module C.2 : chunking intelligent, embeddings multilingues et indexation vectorielle."""

from module_C.indexing.chunking import chunk_document, estimate_token_count
from module_C.indexing.embeddings import (
    EmbeddingError,
    EmbeddingProvider,
    HashEmbeddingProvider,
    OllamaEmbeddingProvider,
    SentenceTransformerEmbeddingProvider,
    cosine_similarity,
    create_embedding_provider,
    l2_normalize,
)
from module_C.indexing.pipeline import index_document, index_documents_batch
from module_C.indexing.store import LocalPersistentVectorStore, PgVectorStore, VectorStore

__all__ = [
    "EmbeddingError",
    "EmbeddingProvider",
    "HashEmbeddingProvider",
    "LocalPersistentVectorStore",
    "OllamaEmbeddingProvider",
    "PgVectorStore",
    "SentenceTransformerEmbeddingProvider",
    "VectorStore",
    "chunk_document",
    "cosine_similarity",
    "create_embedding_provider",
    "estimate_token_count",
    "index_document",
    "index_documents_batch",
    "l2_normalize",
]
