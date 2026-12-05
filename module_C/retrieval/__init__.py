"""Sous-module C.3 : système de recherche intelligent hybride (sémantique + lexical français + RRF)."""

from module_C.retrieval.retriever import HybridRetriever, fuse_rrf
from module_C.retrieval.section_mapping import (
    SECTION_DOC_TYPES,
    SECTION_QUERY_HINTS,
    build_query_from_analysis,
    build_section_query,
    default_doc_types_for_section,
)

__all__ = [
    "HybridRetriever",
    "SECTION_DOC_TYPES",
    "SECTION_QUERY_HINTS",
    "build_query_from_analysis",
    "build_section_query",
    "default_doc_types_for_section",
    "fuse_rrf",
]
