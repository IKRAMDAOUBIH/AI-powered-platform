"""Client LLM compatible Ollama / vLLM / OpenAI (C.5 & C.6).

- Aucune clé API codée en dur : tout passe par `ModuleCSettings` / variables d'environnement.
- Supporte l'API native Ollama (`/api/chat` avec `options.num_ctx` configurable à 8192)
  ainsi que tout serveur compatible OpenAI (`/v1/chat/completions`).
- Propose aussi un `FakeLLMClient` réservé aux tests déterministes hors ligne.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable

from module_C.config import ModuleCSettings, load_settings
from module_C.http_utils import open_http_request
from module_C.schemas import LLMUsage


class LLMError(RuntimeError):
    """Erreur levée lors de l'appel au modèle de langage."""


@dataclass
class LLMResponse:
    content: str
    usage: LLMUsage


class LLMClient(ABC):
    """Interface abstraite pour le moteur de génération."""

    model_name: str

    @abstractmethod
    def generate(
        self,
        system: str,
        user: str,
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Exécute une complétion chat et retourne le texte généré + métriques d'usage."""


class OpenAICompatibleLLMClient(LLMClient):
    """Client HTTP sans dépendance lourde pour Ollama (`/api/chat`) et API OpenAI (`/v1/chat/completions`)."""

    def __init__(
        self,
        model_name: str = "qwen2.5:3b",
        base_url: str = "http://localhost:11434",
        api_key: str = "ollama",
        *,
        timeout_s: float = 600.0,
        default_temperature: float = 0.1,
        num_ctx: int = 4096,
        default_max_tokens: int = 750,
        keep_alive: str = "15m",
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_s = timeout_s
        self.default_temperature = default_temperature
        self.num_ctx = num_ctx
        self.default_max_tokens = default_max_tokens
        self.keep_alive = keep_alive

    def _build_request_payload(
        self,
        system: str,
        user: str,
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> tuple[str, dict, bool]:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        if self.base_url.endswith("/v1"):
            payload: dict = {
                "model": self.model_name,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            return f"{self.base_url}/chat/completions", payload, True

        # Endpoint natif Ollama (/api/chat) : permet de passer `num_ctx` et `keep_alive`
        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {
                "temperature": temperature,
                "num_ctx": self.num_ctx,
                "num_predict": max_tokens,
            },
        }
        if json_mode:
            payload["format"] = "json"
        return f"{self.base_url}/api/chat", payload, False

    def generate(
        self,
        system: str,
        user: str,
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        temp = self.default_temperature if temperature is None else temperature
        m_tok = self.default_max_tokens if max_tokens is None else max_tokens
        url, payload, is_openai_style = self._build_request_payload(
            system, user, temperature=temp, max_tokens=m_tok, json_mode=json_mode
        )

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        t0 = time.perf_counter()
        try:
            with open_http_request(req, timeout=self.timeout_s) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:350]
            raise LLMError(
                f"Erreur HTTP {exc.code} du serveur LLM ({url}, modèle '{self.model_name}') : {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise LLMError(
                f"Impossible de joindre le serveur LLM ({url}). "
                f"Vérifiez qu'Ollama est démarré et que '{self.model_name}' est installé "
                f"(ex. `ollama pull {self.model_name}`)."
            ) from exc

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        if is_openai_style:
            choices = body.get("choices") or []
            if not choices:
                raise LLMError("Réponse LLM invalide : champ `choices` vide.")
            content = (choices[0].get("message") or {}).get("content") or ""
            usage_raw = body.get("usage") or {}
            usage = LLMUsage(
                model=body.get("model") or self.model_name,
                prompt_tokens=usage_raw.get("prompt_tokens"),
                completion_tokens=usage_raw.get("completion_tokens"),
                duration_ms=elapsed_ms,
            )
        else:
            content = (body.get("message") or {}).get("content") or ""
            load_ms = round((body.get("load_duration") or 0) / 1e6, 2) if body.get("load_duration") is not None else None
            pe_ms = (
                round((body.get("prompt_eval_duration") or 0) / 1e6, 2)
                if body.get("prompt_eval_duration") is not None
                else None
            )
            ev_ms = round((body.get("eval_duration") or 0) / 1e6, 2) if body.get("eval_duration") is not None else None
            ev_cnt = body.get("eval_count")
            tps = round(ev_cnt / (ev_ms / 1000.0), 2) if (ev_cnt and ev_ms and ev_ms > 0) else None
            usage = LLMUsage(
                model=body.get("model") or self.model_name,
                prompt_tokens=body.get("prompt_eval_count"),
                completion_tokens=ev_cnt,
                duration_ms=elapsed_ms,
                load_duration_ms=load_ms,
                prompt_eval_duration_ms=pe_ms,
                eval_duration_ms=ev_ms,
                tokens_per_sec=tps,
            )

        if not content.strip():
            raise LLMError(f"Le modèle '{self.model_name}' a retourné une réponse vide.")

        return LLMResponse(content=content.strip(), usage=usage)


class FakeLLMClient(LLMClient):
    """Client déterministe réservé aux tests unitaires hors ligne."""

    def __init__(
        self,
        responder: Callable[[str, str], str] | None = None,
        model_name: str = "fake-llm-test",
    ) -> None:
        self.model_name = model_name
        self._responder = responder
        self.calls: list[dict] = []

    def generate(
        self,
        system: str,
        user: str,
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        self.calls.append(
            {
                "system": system,
                "user": user,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "json_mode": json_mode,
            }
        )
        content = self._responder(system, user) if self._responder else "### Contenu test [S1]\n"
        return LLMResponse(
            content=content,
            usage=LLMUsage(
                model=self.model_name,
                prompt_tokens=max(1, len(system + user) // 4),
                completion_tokens=max(1, len(content) // 4),
                duration_ms=1.0,
            ),
        )


def create_llm_client(settings: ModuleCSettings | None = None) -> LLMClient:
    """Instancie le client LLM configuré par variables d'environnement (`MODULE_C_LLM_*`)."""
    cfg = settings or load_settings()
    return OpenAICompatibleLLMClient(
        model_name=cfg.llm_model,
        base_url=cfg.llm_base_url,
        api_key=cfg.llm_api_key,
        timeout_s=cfg.llm_timeout_s,
        default_temperature=cfg.llm_temperature,
        num_ctx=cfg.llm_num_ctx,
        default_max_tokens=cfg.llm_max_tokens,
        keep_alive=cfg.llm_keep_alive,
    )
