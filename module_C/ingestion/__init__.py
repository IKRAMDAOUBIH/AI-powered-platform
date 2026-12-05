"""Sous-module C.1 : collecte, extraction, classification, métadonnées et anonymisation."""

from module_C.ingestion.anonymize import anonymize_pages, anonymize_text
from module_C.ingestion.classify import classify_document
from module_C.ingestion.extract import (
    ALLOWED_EXTENSIONS,
    DocumentValidationError,
    extract_document,
    validate_document_file,
)
from module_C.ingestion.metadata import extract_metadata
from module_C.ingestion.pipeline import preprocess_document

__all__ = [
    "ALLOWED_EXTENSIONS",
    "DocumentValidationError",
    "anonymize_pages",
    "anonymize_text",
    "classify_document",
    "extract_document",
    "extract_metadata",
    "preprocess_document",
    "validate_document_file",
]
