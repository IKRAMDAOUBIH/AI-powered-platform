"""Utilitaires HTTP partagés (embeddings C.2 et LLM C.5), sans dépendance externe."""

from __future__ import annotations

import urllib.parse
import urllib.request

_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def open_http_request(req: urllib.request.Request, timeout: float):
    """Exécute une requête HTTP en contournant le proxy système pour localhost/127.0.0.1.

    Sur certains postes Windows, les variables HTTP_PROXY/HTTPS_PROXY interceptent aussi les
    appels vers Ollama local (erreurs 403/501) : on les ignore pour les adresses de bouclage.
    """
    host = (urllib.parse.urlparse(req.full_url).hostname or "").lower()
    if host in _LOOPBACK_HOSTS:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return opener.open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)
