"""Orchestrateur C.1 : validation → extraction → classification → métadonnées → anonymisation."""

from __future__ import annotations

import uuid
from pathlib import Path

from module_C.config import ModuleCSettings, load_settings
from module_C.ingestion.anonymize import anonymize_pages
from module_C.ingestion.classify import classify_document
from module_C.ingestion.extract import extract_document
from module_C.ingestion.metadata import extract_metadata
from module_C.schemas import CompanyDocType, PreprocessedDocument


def preprocess_document(
    path: Path | str,
    *,
    original_name: str | None = None,
    company_id: int | None = None,
    doc_type: CompanyDocType | None = None,
    anonymize: bool | None = None,
    mask_names: bool = False,
    document_uid: str | None = None,
    settings: ModuleCSettings | None = None,
) -> PreprocessedDocument:
    """Exécute la chaîne complète C.1 sur un fichier PDF ou DOCX d'entreprise.

    Paramètres :
    - `doc_type` : si fourni, force la catégorie ; sinon classification automatique.
    - `anonymize` : si `None`, activée automatiquement pour les types sensibles (`cv`, `rh`).
    - `mask_names` : si `True`, masque aussi les champs `Nom et prénom : ...`.
    """
    cfg = settings or load_settings()
    resolved = Path(path)
    display_name = original_name or resolved.name

    # 1. Validation & extraction page par page (texte + tableaux)
    extracted = extract_document(resolved, original_name=display_name, settings=cfg)
    raw_full_text = "\n\n".join(p.text for p in extracted.pages if p.text.strip())

    # 2. Classification (sur le texte avant anonymisation pour garder les signaux d'état civil CV)
    classification = classify_document(
        raw_full_text,
        filename=display_name,
        override_doc_type=doc_type,
    )

    # 3. Décision d'anonymisation
    should_anonymize = (
        anonymize
        if anonymize is not None
        else (classification.doc_type in cfg.anonymize_by_default_types)
    )
    final_pages, anon_stats = anonymize_pages(
        extracted.pages,
        enabled=should_anonymize,
        mask_names=mask_names,
    )

    # 4. Extraction des métadonnées (sur les pages finales anonymisées pour éviter toute fuite PII)
    metadata = extract_metadata(
        final_pages,
        original_name=display_name,
        file_extension=extracted.extension,
        size_bytes=extracted.size_bytes,
        sha256=extracted.sha256,
        title_hint=extracted.doc_title_hint,
    )

    return PreprocessedDocument(
        document_uid=document_uid or uuid.uuid4().hex,
        company_id=company_id,
        original_name=display_name,
        source_path=str(resolved),
        classification=classification,
        metadata=metadata,
        anonymization=anon_stats,
        pages=final_pages,
        warnings=list(extracted.warnings or []),
    )
