"""Fournisseurs d'embeddings multilingues adaptés au français (C.2).

Deux implémentations réelles pour la production :
1. `OllamaEmbeddingProvider` : appelle Ollama (`/api/embed` ou `/v1/embeddings` compatible OpenAI),
   recommandé avec `bge-m3` (1024 dimensions, excellent en français et arabe). Aucune dépendance
   supplémentaire requise (utilise `urllib.request` de la bibliothèque standard).
2. `SentenceTransformerEmbeddingProvider` : exécution locale Python via `sentence-transformers`
   (ex. `intfloat/multilingual-e5-base`, 768 dimensions, avec préfixes `passage:` / `query:`).

Plus un fournisseur déterministe `HashEmbeddingProvider` réservé exclusivement aux tests unitaires
hors ligne (jamais sélectionné par défaut).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from collections import OrderedDict
import threading
from typing import Sequence

from module_C.config import ModuleCSettings, load_settings
from module_C.http_utils import open_http_request as _open_http_request


class EmbeddingError(RuntimeError):
    """Erreur levée lors du calcul d'embeddings (modèle indisponible, dimension incohérente…)."""


def l2_normalize(vector: Sequence[float]) -> list[float]:
    """Normalise un vecteur en norme L2 (unit vector) pour la similarité cosinus."""
    norm = math.sqrt(sum(float(x) * float(x) for x in vector))
    if norm == 0.0:
        return [0.0 for _ in vector]
    return [float(x) / norm for x in vector]


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Calcule la similarité cosinus entre deux vecteurs de même dimension."""
    if len(vec_a) != len(vec_b) or not vec_a:
        raise ValueError(f"Dimensions incompatibles : {len(vec_a)} vs {len(vec_b)}")
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class EmbeddingProvider(ABC):
    """Interface commune à tous les moteurs d'embeddings."""

    model_name: str
    dimension: int

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Calcule les embeddings L2-normalisés d'un lot de passages."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Calcule l'embedding L2-normalisé d'une requête de recherche."""


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Client HTTP léger compatible Ollama (`/api/embed`) et API OpenAI (`/v1/embeddings`)."""

    def __init__(
        self,
        model_name: str = "bge-m3",
        base_url: str = "http://localhost:11434/v1",
        api_key: str = "ollama",
        dimension: int = 1024,
        batch_size: int = 32,
        timeout_s: float = 120.0,
        query_cache_size: int = 256,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.dimension = dimension
        self.batch_size = max(1, batch_size)
        self.timeout_s = timeout_s
        self._query_cache_size = max(0, query_cache_size)
        self._query_cache: OrderedDict[str, list[float]] = OrderedDict()
        self._cache_lock = threading.Lock()

    def _endpoint_and_payload(self, texts: list[str]) -> tuple[str, dict, bool]:
        if self.base_url.endswith("/v1"):
            return f"{self.base_url}/embeddings", {"model": self.model_name, "input": texts}, True
        return f"{self.base_url}/api/embed", {"model": self.model_name, "input": texts}, False

    def _call_batch(self, texts: list[str]) -> list[list[float]]:
        url, payload, is_openai_style = self._endpoint_and_payload(texts)
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with _open_http_request(req, timeout=self.timeout_s) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise EmbeddingError(
                f"Erreur HTTP {exc.code} du serveur d'embeddings ({url}, modèle '{self.model_name}') : {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise EmbeddingError(
                f"Impossible de joindre le serveur d'embeddings ({url}). "
                f"Vérifiez qu'Ollama est démarré et que le modèle '{self.model_name}' est installé "
                f"(ex. `ollama pull {self.model_name}`)."
            ) from exc

        if is_openai_style:
            items = sorted(body.get("data", []), key=lambda x: x.get("index", 0))
            vectors = [item["embedding"] for item in items]
        else:
            vectors = body.get("embeddings") or []

        if len(vectors) != len(texts):
            raise EmbeddingError(
                f"Nombre d'embeddings incohérent : attendu {len(texts)}, reçu {len(vectors)}."
            )

        normalized: list[list[float]] = []
        for vec in vectors:
            if len(vec) != self.dimension:
                raise EmbeddingError(
                    f"Dimension d'embedding inattendue pour '{self.model_name}' : "
                    f"reçu {len(vec)}, configuré MODULE_C_EMBED_DIM={self.dimension}."
                )
            normalized.append(l2_normalize(vec))
        return normalized

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        out: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            out.extend(self._call_batch(texts[start : start + self.batch_size]))
        return out

    def embed_query(self, text: str) -> list[float]:
        key = " ".join((text or "").split())
        if self._query_cache_size > 0 and key:
            with self._cache_lock:
                cached = self._query_cache.get(key)
                if cached is not None:
                    self._query_cache.move_to_end(key)
                    return list(cached)
        vec = self._call_batch([text])[0]
        if self._query_cache_size > 0 and key:
            with self._cache_lock:
                self._query_cache[key] = list(vec)
                self._query_cache.move_to_end(key)
                while len(self._query_cache) > self._query_cache_size:
                    self._query_cache.popitem(last=False)
        return vec


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """Fournisseur local Python via `sentence-transformers` (ex. `intfloat/multilingual-e5-base`)."""

    def __init__(
        self,
        model_name: str = "intfloat/multilingual-e5-base",
        dimension: int | None = None,
        batch_size: int = 32,
        device: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.batch_size = max(1, batch_size)
        self._device = device
        self._model = None
        self._uses_e5_prefix = "e5" in model_name.lower()
        self.dimension = dimension or (768 if "e5-base" in model_name.lower() else 1024)

    def _get_model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise EmbeddingError(
                    "Le paquet `sentence-transformers` est requis pour le mode local."
                ) from exc
            self._model = SentenceTransformer(self.model_name, device=self._device)
            detected_dim = self._model.get_sentence_embedding_dimension()
            if detected_dim:
                self.dimension = int(detected_dim)
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        prepared = [f"passage: {t}" for t in texts] if self._uses_e5_prefix else texts
        matrix = model.encode(
            prepared,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [row.tolist() for row in matrix]

    def embed_query(self, text: str) -> list[float]:
        model = self._get_model()
        prepared = f"query: {text}" if self._uses_e5_prefix else text
        vec = model.encode(
            prepared,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vec.tolist()


class HashEmbeddingProvider(EmbeddingProvider):
    """Fournisseur déterministe par hachage de n-grammes de mots — TESTS UNITAIRES UNIQUEMENT.

    Ne remplace pas un modèle neuronal multilingue en production, mais permet de tester
    rapidement et sans réseau la chaîne complète (chunking → embeddings → stockage → similarité).
    """

    def __init__(self, dimension: int = 64) -> None:
        self.model_name = f"test-hash-{dimension}d"
        self.dimension = dimension

    @staticmethod
    def _tokens(text: str) -> list[str]:
        nfkd = unicodedata.normalize("NFKD", (text or "").lower())
        cleaned = "".join(c for c in nfkd if not unicodedata.combining(c))
        words = re.findall(r"[a-z0-9]{2,}", cleaned)
        # Ajoute des bigrammes pour capturer les expressions composées ("iso 9001", "moyens materiels")
        bigrams = [f"{words[i]}_{words[i + 1]}" for i in range(len(words) - 1)]
        return words + bigrams

    def _encode_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        for tok in self._tokens(text):
            h = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(h[:4], "little") % self.dimension
            sign = 1.0 if (h[4] & 1) == 0 else -1.0
            vec[idx] += sign
        return l2_normalize(vec)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode_one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode_one(text)


def create_embedding_provider(settings: ModuleCSettings | None = None) -> EmbeddingProvider:
    """Instancie le moteur d'embeddings configuré (`ollama` ou `sentence_transformers`)."""
    cfg = settings or load_settings()
    if cfg.embed_provider == "ollama":
        return OllamaEmbeddingProvider(
            model_name=cfg.embed_model,
            base_url=cfg.embed_base_url,
            api_key=cfg.embed_api_key,
            dimension=cfg.embed_dim,
        )
    if cfg.embed_provider in ("sentence_transformers", "local", "st"):
        return SentenceTransformerEmbeddingProvider(
            model_name=cfg.embed_model,
            dimension=cfg.embed_dim,
        )
    raise EmbeddingError(
        f"Fournisseur d'embeddings inconnu : '{cfg.embed_provider}'. "
        "Valeurs attendues : 'ollama' ou 'sentence_transformers'."
    )
