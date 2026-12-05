"""Pont d'intégration lecture seule entre la plateforme M7 et le Module B.

Permet à Module C (côté M7) de récupérer les exigences d'un DCE selon 3 modes,
sans modifier aucun fichier de `module_B/` :
1. `import_module_b_json` : valide un `result.json` produit par Module B.
2. `fetch_from_module_b_api` : interroge `MODULE_B_API_URL` (`GET /tenders/{key}/analysis`).
3. `run_module_b_pipeline_on_files` : exécute `module_B/pipeline.py::analyze` sur les
   fichiers DCE déjà téléversés dans `tender_documents`.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

import httpx

from app.config import PROJECT_ROOT
from app.models import Tender, TenderDocument
from app.services.storage import resolve_stored_path
from module_C.config import load_settings
from module_C.integration_b import (
    normalize_dce_extraction,
    safe_tender_key,
    validate_dce_extraction,
)
from module_C.schemas import NormalizedDCEAnalysis

MODULE_B_DIR = PROJECT_ROOT / "module_B"


def tender_to_meta_dict(tender: Tender) -> dict[str, Any]:
    """Convertit un objet ORM `Tender` (M7) en dictionnaire de métadonnées pour `integration_b`."""
    return {
        "id": tender.id,
        "reference": tender.reference,
        "title": tender.title,
        "buyer": tender.buyer,
        "region": tender.region,
        "execution_location": tender.execution_location,
        "type": tender.type,
        "domain": tender.domain,
        "estimated_budget": float(tender.estimated_budget) if tender.estimated_budget is not None else None,
        "deadline": tender.deadline.isoformat() if tender.deadline else tender.deadline_text,
        "url": tender.url,
        "dce_url": tender.dce_url,
        "extra": tender.extra or {},
    }


def normalize_for_tender(raw_extraction: dict[str, Any], tender: Tender) -> tuple[dict[str, Any], NormalizedDCEAnalysis]:
    """Valide un dictionnaire `DCEExtraction` (Module B) et le normalise pour Module C."""
    validated = validate_dce_extraction(raw_extraction)
    raw_clean = validated.model_dump(mode="json")
    normalized = normalize_dce_extraction(validated, tender_meta=tender_to_meta_dict(tender))
    return raw_clean, normalized


def fetch_from_module_b_api(tender: Tender, api_url: str | None = None) -> dict[str, Any]:
    """Interroge l'API REST du Module B (`GET /tenders/{refConsultation}/analysis`)."""
    base = (api_url or load_settings().module_b_api_url or "").rstrip("/")
    if not base:
        raise RuntimeError(
            "MODULE_B_API_URL n'est pas configurée pour la synchronisation HTTP avec Module B."
        )
    key = safe_tender_key(tender.reference, tender.url, tender.dce_url)
    url = f"{base}/tenders/{key}/analysis"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(url)
    if resp.status_code == 404:
        raise FileNotFoundError(
            f"Aucune analyse disponible côté Module B pour la clé '{key}' ({url})."
        )
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict):
        raise ValueError("Réponse invalide de l'API Module B (objet JSON attendu).")
    return data


@contextlib.contextmanager
def _isolated_module_b_imports():
    """Active temporairement les imports à plat de `module_B/` sans polluer `app.*`."""
    b_str = str(MODULE_B_DIR)
    inserted = False
    if b_str not in sys.path:
        sys.path.insert(0, b_str)
        inserted = True
    try:
        yield
    finally:
        if inserted and b_str in sys.path:
            sys.path.remove(b_str)


def run_module_b_pipeline_on_tender_docs(
    tender: Tender,
    documents: list[TenderDocument],
    *,
    owner_id: int,
    no_llm: bool = True,
) -> dict[str, Any]:
    """Exécute `module_B/pipeline.py::analyze` sur les fichiers DCE déjà stockés par M7."""
    if not MODULE_B_DIR.is_dir():
        raise FileNotFoundError("Le dossier `module_B/` est introuvable dans le dépôt.")
    if not documents:
        raise FileNotFoundError(
            "Aucun document DCE n'est téléversé pour cet appel d'offres dans M7."
        )

    with tempfile.TemporaryDirectory(prefix="m7-modb-") as tmp:
        tmp_path = Path(tmp)
        in_dir = tmp_path / "dce"
        out_dir = tmp_path / "out"
        in_dir.mkdir(parents=True, exist_ok=True)

        # Copie / lien des fichiers stockés sous leur nom d'origine pour préserver la traçabilité
        for doc in documents:
            src_path = resolve_stored_path(owner_id, tender.id, doc.stored_name)
            if not src_path.is_file():
                continue
            dst_name = Path(doc.original_name).name
            dst = in_dir / dst_name
            if dst.exists():
                dst = in_dir / f"{doc.id}_{dst_name}"
            dst.write_bytes(src_path.read_bytes())

        if not any(in_dir.iterdir()):
            raise FileNotFoundError("Les fichiers DCE enregistrés sont introuvables sur le disque.")

        with _isolated_module_b_imports():
            from pipeline import analyze  # type: ignore[import-not-found]

            llm = None
            if not no_llm:
                from extract import LLM  # type: ignore[import-not-found]

                cfg = load_settings()
                llm = LLM(
                    os.getenv("MODULE_B_MODEL", cfg.llm_model),
                    os.getenv("MODULE_B_BASE_URL", f"{cfg.llm_base_url.rstrip('/')}/v1"),
                    os.getenv("MODULE_B_API_KEY", cfg.llm_api_key),
                )

            analyze(in_dir, llm=llm, out_dir=out_dir, workers=1, with_llm_summary=not no_llm)

        result_file = out_dir / "result.json"
        if not result_file.is_file():
            raise RuntimeError("Le pipeline Module B n'a produit aucun `result.json`.")
        return json.loads(result_file.read_text(encoding="utf-8"))
