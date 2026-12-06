"""Configuration centralisée du Module C (variables d'environnement).

Aucune clé API ni aucun secret n'est codé en dur. Toutes les valeurs peuvent être
surchargées via l'environnement ou un fichier `.env`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODULE_B_DIR = PROJECT_ROOT / "module_B"


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    value = int(raw)
    if value < minimum:
        raise ValueError(f"{name} doit être >= {minimum} (reçu : {value})")
    return value


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return float(raw)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "oui", "on"}


@dataclass(frozen=True)
class ModuleCSettings:
    """Paramètres d'exécution du Module C."""

    # Stockage / ingestion (C.1)
    max_file_mb: int = 25
    ocr_lang: str = "fra+ara"
    enable_ocr_fallback: bool = False
    anonymize_by_default_types: tuple[str, ...] = ("cv", "rh")

    # Chunking & Embeddings (C.2)
    chunk_target_chars: int = 2400
    chunk_overlap_chars: int = 400
    chunk_min_chars: int = 120
    embed_provider: str = "ollama"  # ollama | sentence_transformers
    embed_model: str = "bge-m3"
    embed_base_url: str = "http://localhost:11434/v1"
    embed_api_key: str = "ollama"
    embed_dim: int = 1024

    # Retrieval (C.3)
    retrieval_top_k: int = 5
    retrieval_min_cosine: float = 0.35
    retrieval_max_per_doc: int = 2

    # LLM (C.5 / C.6)
    # base_url se terminant par /v1 -> API compatible OpenAI (/chat/completions) ;
    # sinon -> API native Ollama (/api/chat), qui permet de fixer la taille de contexte (num_ctx).
    llm_model: str = "qwen2.5:3b"
    llm_base_url: str = "http://localhost:11434"
    llm_api_key: str = "ollama"
    llm_timeout_s: float = 600.0
    llm_temperature: float = 0.1
    llm_num_ctx: int = 4096
    llm_max_tokens: int = 750
    llm_keep_alive: str = "15m"
    prompt_max_chars: int = 7500

    # Intégration Module B
    module_b_api_url: str | None = None

    @property
    def max_file_bytes(self) -> int:
        return self.max_file_mb * 1024 * 1024


def load_settings() -> ModuleCSettings:
    """Charge la configuration courante depuis les variables d'environnement."""
    return ModuleCSettings(
        max_file_mb=_env_int("MODULE_C_MAX_FILE_MB", 25, minimum=1),
        ocr_lang=os.getenv("MODULE_C_OCR_LANG", "fra+ara").strip() or "fra+ara",
        enable_ocr_fallback=_env_bool("MODULE_C_ENABLE_OCR", False),
        chunk_target_chars=_env_int("MODULE_C_CHUNK_TARGET_CHARS", 2400, minimum=200),
        chunk_overlap_chars=_env_int("MODULE_C_CHUNK_OVERLAP_CHARS", 400, minimum=0),
        chunk_min_chars=_env_int("MODULE_C_CHUNK_MIN_CHARS", 120, minimum=20),
        embed_provider=os.getenv("MODULE_C_EMBED_PROVIDER", "ollama").strip().lower(),
        embed_model=os.getenv("MODULE_C_EMBED_MODEL", "bge-m3").strip(),
        embed_base_url=os.getenv("MODULE_C_EMBED_BASE_URL", "http://localhost:11434/v1").strip(),
        embed_api_key=os.getenv("MODULE_C_EMBED_API_KEY", "ollama").strip(),
        embed_dim=_env_int("MODULE_C_EMBED_DIM", 1024, minimum=32),
        retrieval_top_k=_env_int("MODULE_C_RETRIEVAL_TOP_K", 5, minimum=1),
        retrieval_min_cosine=_env_float("MODULE_C_RETRIEVAL_MIN_COSINE", 0.35),
        retrieval_max_per_doc=_env_int("MODULE_C_RETRIEVAL_MAX_PER_DOC", 2, minimum=1),
        llm_model=os.getenv("MODULE_C_LLM_MODEL", "qwen2.5:3b").strip(),
        llm_base_url=os.getenv("MODULE_C_LLM_BASE_URL", "http://localhost:11434").strip(),
        llm_api_key=os.getenv("MODULE_C_LLM_API_KEY", "ollama").strip(),
        llm_timeout_s=_env_float("MODULE_C_LLM_TIMEOUT_S", 600.0),
        llm_temperature=_env_float("MODULE_C_LLM_TEMPERATURE", 0.1),
        llm_num_ctx=_env_int("MODULE_C_LLM_NUM_CTX", 4096, minimum=2048),
        llm_max_tokens=_env_int("MODULE_C_LLM_MAX_TOKENS", 750, minimum=128),
        llm_keep_alive=os.getenv("MODULE_C_LLM_KEEP_ALIVE", "15m").strip() or "15m",
        prompt_max_chars=_env_int("MODULE_C_PROMPT_MAX_CHARS", 7500, minimum=2000),
        module_b_api_url=(os.getenv("MODULE_B_API_URL") or "").strip() or None,
    )
