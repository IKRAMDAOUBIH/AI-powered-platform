"""Stockage persistant des chunks et vecteurs : PostgreSQL (`pgvector`) + stockage local JSON/NumPy (C.2).

- `PgVectorStore` : implémentation principale sur la table `document_chunks` de PostgreSQL (M7),
  compatible avec les index HNSW (`vector_cosine_ops`) et GIN (`tsvector` français).
- `LocalPersistentVectorStore` : stockage persistant léger sur disque (`chunks.json` + `vectors.npz`),
  implémentant exactement le même contrat pour les tests hors ligne et l'usage autonome de `module_C/`.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from abc import ABC, abstractmethod
from collections import Counter
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from module_C.schemas import DocumentChunk, SearchHit


def _format_pgvector(vec: Sequence[float]) -> str:
    """Sérialise un vecteur au format littéral PostgreSQL pgvector : `[0.12345678,...]`."""
    return "[" + ",".join(f"{float(v):.8f}" for v in vec) + "]"


def _norm_tokens(text: str) -> list[str]:
    nfkd = unicodedata.normalize("NFKD", (text or "").lower())
    s = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]{2,}", s)


class VectorStore(ABC):
    """Interface commune de stockage et de recherche pour les chunks indexés."""

    @abstractmethod
    def upsert_document(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> int:
        """Remplace atomiquement tous les chunks d'un document (idempotent)."""

    @abstractmethod
    def delete_document(
        self,
        *,
        document_uid: str | None = None,
        document_id: int | None = None,
    ) -> int:
        """Supprime tous les chunks d'un document et retourne le nombre supprimé."""

    @abstractmethod
    def count_chunks(
        self,
        *,
        owner_id: int | None = None,
        company_id: int | None = None,
        document_id: int | None = None,
    ) -> int:
        """Compte les chunks stockés selon les filtres fournis."""

    @abstractmethod
    def search_semantic(
        self,
        query_embedding: Sequence[float],
        *,
        top_k: int = 10,
        owner_id: int | None = None,
        company_id: int | None = None,
        doc_types: Sequence[str] | None = None,
        document_ids: Sequence[int] | None = None,
        min_score: float = 0.0,
    ) -> list[SearchHit]:
        """Recherche par similarité cosinus (plus proche = score proche de 1.0)."""

    @abstractmethod
    def search_lexical(
        self,
        query_text: str,
        *,
        top_k: int = 10,
        owner_id: int | None = None,
        company_id: int | None = None,
        doc_types: Sequence[str] | None = None,
        document_ids: Sequence[int] | None = None,
    ) -> list[SearchHit]:
        """Recherche plein texte en français (préparée pour la recherche hybride C.3)."""


# ---------------------------------------------------------------------------
# Implémentation 1 : PostgreSQL + pgvector (production / plateforme M7)
# ---------------------------------------------------------------------------


class PgVectorStore(VectorStore):
    """Store persistant sur PostgreSQL (`document_chunks`) avec `pgvector` et FTS français.

    Accepte une `sqlalchemy.orm.Session` (M7 `get_db()`). Toutes les requêtes sont
    strictement paramétrées et isolées par `owner_id` / `company_id`.
    """

    def __init__(self, db_session: Any) -> None:
        self.db = db_session

    def upsert_document(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> int:
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"Nombre de chunks ({len(chunks)}) != nombre d'embeddings ({len(embeddings)})."
            )
        if not chunks:
            return 0

        from sqlalchemy import text

        first = chunks[0]
        if first.document_id is None:
            raise ValueError("PgVectorStore requiert `document_id` (clé étrangère `company_documents.id`).")
        if first.owner_id is None or first.company_id is None:
            raise ValueError("PgVectorStore requiert `owner_id` et `company_id` pour l'isolation multi-utilisateur.")

        # 1. Suppression idempotente des anciens chunks du document dans la transaction courante
        self.db.execute(
            text("DELETE FROM document_chunks WHERE document_id = :doc_id"),
            {"doc_id": first.document_id},
        )

        # 2. Insertion des nouveaux chunks + vecteurs
        insert_sql = text(
            """
            INSERT INTO document_chunks (
                chunk_uid, document_id, owner_id, company_id, document_name,
                chunk_index, doc_type, section_title, page_start, page_end,
                text, token_count, metadata_json, embedding
            ) VALUES (
                :chunk_uid, :document_id, :owner_id, :company_id, :document_name,
                :chunk_index, :doc_type, :section_title, :page_start, :page_end,
                :text, :token_count, CAST(:metadata_json AS jsonb), CAST(:embedding AS vector)
            )
            """
        )

        rows = [
            {
                "chunk_uid": ch.chunk_uid,
                "document_id": ch.document_id,
                "owner_id": ch.owner_id,
                "company_id": ch.company_id,
                "document_name": ch.document_name,
                "chunk_index": ch.chunk_index,
                "doc_type": ch.doc_type,
                "section_title": ch.section_title,
                "page_start": ch.page_start,
                "page_end": ch.page_end,
                "text": ch.text,
                "token_count": ch.token_count,
                "metadata_json": json.dumps(ch.metadata, ensure_ascii=False),
                "embedding": _format_pgvector(vec),
            }
            for ch, vec in zip(chunks, embeddings)
        ]
        self.db.execute(insert_sql, rows)
        return len(rows)

    def delete_document(
        self,
        *,
        document_uid: str | None = None,
        document_id: int | None = None,
    ) -> int:
        from sqlalchemy import text

        if document_id is not None:
            res = self.db.execute(
                text("DELETE FROM document_chunks WHERE document_id = :doc_id"),
                {"doc_id": document_id},
            )
            return int(res.rowcount or 0)
        if document_uid is not None:
            res = self.db.execute(
                text("DELETE FROM document_chunks WHERE chunk_uid LIKE :prefix"),
                {"prefix": f"{document_uid[:16]}-%"},
            )
            return int(res.rowcount or 0)
        return 0

    def count_chunks(
        self,
        *,
        owner_id: int | None = None,
        company_id: int | None = None,
        document_id: int | None = None,
    ) -> int:
        from sqlalchemy import text

        clauses, params = self._build_filters(
            owner_id=owner_id,
            company_id=company_id,
            document_ids=[document_id] if document_id is not None else None,
        )
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return int(self.db.execute(text(f"SELECT count(*) FROM document_chunks {where_sql}"), params).scalar() or 0)

    @staticmethod
    def _build_filters(
        *,
        owner_id: int | None = None,
        company_id: int | None = None,
        doc_types: Sequence[str] | None = None,
        document_ids: Sequence[int] | None = None,
    ) -> tuple[list[str], dict[str, Any]]:
        clauses: list[str] = []
        params: dict[str, Any] = {}
        if owner_id is not None:
            clauses.append("owner_id = :owner_id")
            params["owner_id"] = owner_id
        if company_id is not None:
            clauses.append("company_id = :company_id")
            params["company_id"] = company_id
        if doc_types:
            clauses.append("doc_type = ANY(:doc_types)")
            params["doc_types"] = list(doc_types)
        if document_ids:
            clauses.append("document_id = ANY(:document_ids)")
            params["document_ids"] = list(document_ids)
        return clauses, params

    @staticmethod
    def _row_to_chunk(row: Any) -> DocumentChunk:
        meta = row.metadata_json
        if isinstance(meta, str):
            meta = json.loads(meta)
        return DocumentChunk(
            chunk_uid=row.chunk_uid,
            document_uid=str(row.document_id),
            document_id=row.document_id,
            company_id=row.company_id,
            owner_id=row.owner_id,
            document_name=row.document_name,
            doc_type=row.doc_type,
            chunk_index=row.chunk_index,
            section_title=row.section_title,
            page_start=row.page_start,
            page_end=row.page_end,
            text=row.text,
            token_count=row.token_count,
            metadata=meta or {},
        )

    def search_semantic(
        self,
        query_embedding: Sequence[float],
        *,
        top_k: int = 10,
        owner_id: int | None = None,
        company_id: int | None = None,
        doc_types: Sequence[str] | None = None,
        document_ids: Sequence[int] | None = None,
        min_score: float = 0.0,
    ) -> list[SearchHit]:
        from sqlalchemy import text

        clauses, params = self._build_filters(
            owner_id=owner_id,
            company_id=company_id,
            doc_types=doc_types,
            document_ids=document_ids,
        )
        clauses.append("embedding IS NOT NULL")
        where_sql = "WHERE " + " AND ".join(clauses)
        params["qvec"] = _format_pgvector(query_embedding)
        params["top_k"] = top_k

        sql = text(
            f"""
            SELECT chunk_uid, document_id, owner_id, company_id, document_name,
                   chunk_index, doc_type, section_title, page_start, page_end,
                   text, token_count, metadata_json,
                   1.0 - (embedding <=> CAST(:qvec AS vector)) AS score_semantic
            FROM document_chunks
            {where_sql}
            ORDER BY embedding <=> CAST(:qvec AS vector) ASC
            LIMIT :top_k
            """
        )
        rows = self.db.execute(sql, params).fetchall()
        hits: list[SearchHit] = []
        for row in rows:
            score = float(row.score_semantic or 0.0)
            if score < min_score:
                continue
            hits.append(
                SearchHit(
                    chunk=self._row_to_chunk(row),
                    score_semantic=round(score, 6),
                    score_final=round(score, 6),
                )
            )
        return hits

    def search_lexical(
        self,
        query_text: str,
        *,
        top_k: int = 10,
        owner_id: int | None = None,
        company_id: int | None = None,
        doc_types: Sequence[str] | None = None,
        document_ids: Sequence[int] | None = None,
    ) -> list[SearchHit]:
        if not (query_text or "").strip():
            return []
        from sqlalchemy import text

        clauses, params = self._build_filters(
            owner_id=owner_id,
            company_id=company_id,
            doc_types=doc_types,
            document_ids=document_ids,
        )
        clauses.append("tsv @@ plainto_tsquery('french', :qtext)")
        where_sql = "WHERE " + " AND ".join(clauses)
        params["qtext"] = query_text.strip()
        params["top_k"] = top_k

        sql = text(
            f"""
            SELECT chunk_uid, document_id, owner_id, company_id, document_name,
                   chunk_index, doc_type, section_title, page_start, page_end,
                   text, token_count, metadata_json,
                   ts_rank_cd(tsv, plainto_tsquery('french', :qtext)) AS score_lexical
            FROM document_chunks
            {where_sql}
            ORDER BY score_lexical DESC
            LIMIT :top_k
            """
        )
        rows = self.db.execute(sql, params).fetchall()
        return [
            SearchHit(
                chunk=self._row_to_chunk(row),
                score_lexical=round(float(row.score_lexical or 0.0), 6),
                score_final=round(float(row.score_lexical or 0.0), 6),
            )
            for row in rows
        ]


# ---------------------------------------------------------------------------
# Implémentation 2 : Store persistant local (JSON + NumPy .npz) pour tests/autonome
# ---------------------------------------------------------------------------


class LocalPersistentVectorStore(VectorStore):
    """Store vectoriel persistant sur disque (JSON + matrice float32 NumPy).

    Même interface que `PgVectorStore` : utilisé pour les tests unitaires, l'évaluation
    locale et l'utilisation autonome de `module_C/` sans serveur PostgreSQL.
    """

    def __init__(self, storage_dir: Path | str | None = None) -> None:
        self.storage_dir = Path(storage_dir) if storage_dir is not None else None
        self._chunks: list[DocumentChunk] = []
        self._vectors: np.ndarray | None = None  # shape (N, D), float32 L2-normalisé
        if self.storage_dir is not None:
            self._load()

    def _chunks_file(self) -> Path:
        assert self.storage_dir is not None
        return self.storage_dir / "chunks.json"

    def _vectors_file(self) -> Path:
        assert self.storage_dir is not None
        return self.storage_dir / "vectors.npz"

    def _save(self) -> None:
        if self.storage_dir is None:
            return
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        payload = [ch.model_dump(mode="json") for ch in self._chunks]
        self._chunks_file().write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        mat = self._vectors if self._vectors is not None else np.empty((0, 0), dtype=np.float32)
        np.savez_compressed(str(self._vectors_file()), vectors=mat)

    def _load(self) -> None:
        if self.storage_dir is None or not self._chunks_file().is_file():
            return
        raw = json.loads(self._chunks_file().read_text(encoding="utf-8"))
        self._chunks = [DocumentChunk.model_validate(item) for item in raw]
        if self._vectors_file().is_file():
            data = np.load(str(self._vectors_file()))
            arr = data["vectors"].astype(np.float32)
            self._vectors = arr if arr.size > 0 else None

    def upsert_document(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> int:
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"Nombre de chunks ({len(chunks)}) != nombre d'embeddings ({len(embeddings)})."
            )
        if not chunks:
            return 0

        new_mat = np.asarray(embeddings, dtype=np.float32)
        if new_mat.ndim != 2:
            raise ValueError("Les embeddings doivent former une matrice 2D (N, D).")

        # Suppression préalable des anciens chunks du même document (idempotent)
        first = chunks[0]
        self.delete_document(document_uid=first.document_uid, document_id=first.document_id)

        if self._vectors is not None and self._vectors.shape[0] > 0:
            if self._vectors.shape[1] != new_mat.shape[1]:
                raise ValueError(
                    f"Dimension d'embedding incompatible dans le store : "
                    f"{self._vectors.shape[1]} existant vs {new_mat.shape[1]} nouveau."
                )
            self._vectors = np.vstack([self._vectors, new_mat])
        else:
            self._vectors = new_mat

        self._chunks.extend(chunks)
        self._save()
        return len(chunks)

    def delete_document(
        self,
        *,
        document_uid: str | None = None,
        document_id: int | None = None,
    ) -> int:
        if not self._chunks:
            return 0
        keep_indices: list[int] = []
        removed = 0
        for i, ch in enumerate(self._chunks):
            match_id = document_id is not None and ch.document_id == document_id
            match_uid = document_uid is not None and ch.document_uid == document_uid
            if match_id or match_uid:
                removed += 1
            else:
                keep_indices.append(i)
        if removed > 0:
            self._chunks = [self._chunks[i] for i in keep_indices]
            if self._vectors is not None:
                self._vectors = self._vectors[keep_indices] if keep_indices else None
            self._save()
        return removed

    def _matches(
        self,
        ch: DocumentChunk,
        *,
        owner_id: int | None = None,
        company_id: int | None = None,
        doc_types: Sequence[str] | None = None,
        document_ids: Sequence[int] | None = None,
    ) -> bool:
        if owner_id is not None and ch.owner_id != owner_id:
            return False
        if company_id is not None and ch.company_id != company_id:
            return False
        if doc_types and ch.doc_type not in doc_types:
            return False
        if document_ids and ch.document_id not in document_ids:
            return False
        return True

    def count_chunks(
        self,
        *,
        owner_id: int | None = None,
        company_id: int | None = None,
        document_id: int | None = None,
    ) -> int:
        doc_ids = [document_id] if document_id is not None else None
        return sum(
            1
            for ch in self._chunks
            if self._matches(ch, owner_id=owner_id, company_id=company_id, document_ids=doc_ids)
        )

    def search_semantic(
        self,
        query_embedding: Sequence[float],
        *,
        top_k: int = 10,
        owner_id: int | None = None,
        company_id: int | None = None,
        doc_types: Sequence[str] | None = None,
        document_ids: Sequence[int] | None = None,
        min_score: float = 0.0,
    ) -> list[SearchHit]:
        if not self._chunks or self._vectors is None:
            return []

        q = np.asarray(query_embedding, dtype=np.float32)
        q_norm = float(np.linalg.norm(q))
        if q_norm == 0.0:
            return []
        q = q / q_norm

        if q.shape[0] != self._vectors.shape[1]:
            raise ValueError(
                f"Dimension de requête ({q.shape[0]}) != dimension indexée ({self._vectors.shape[1]})."
            )

        # Normalise les vecteurs stockés par sécurité et calcule les cosinus en une opération vectorisée
        norms = np.linalg.norm(self._vectors, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        sims = (self._vectors / norms) @ q

        scored: list[tuple[float, int]] = []
        for idx, ch in enumerate(self._chunks):
            if not self._matches(
                ch,
                owner_id=owner_id,
                company_id=company_id,
                doc_types=doc_types,
                document_ids=document_ids,
            ):
                continue
            score = float(sims[idx])
            if score >= min_score:
                scored.append((score, idx))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [
            SearchHit(
                chunk=self._chunks[idx],
                score_semantic=round(score, 6),
                score_final=round(score, 6),
            )
            for score, idx in scored[:top_k]
        ]

    def search_lexical(
        self,
        query_text: str,
        *,
        top_k: int = 10,
        owner_id: int | None = None,
        company_id: int | None = None,
        doc_types: Sequence[str] | None = None,
        document_ids: Sequence[int] | None = None,
    ) -> list[SearchHit]:
        q_tokens = _norm_tokens(query_text)
        if not q_tokens or not self._chunks:
            return []

        candidates = [
            ch
            for ch in self._chunks
            if self._matches(
                ch,
                owner_id=owner_id,
                company_id=company_id,
                doc_types=doc_types,
                document_ids=document_ids,
            )
        ]
        if not candidates:
            return []

        # BM25 léger sur les candidats filtrés
        doc_tokens = [_norm_tokens(f"{c.section_title or ''} {c.text}") for c in candidates]
        n_docs = len(doc_tokens)
        avgdl = sum(len(t) for t in doc_tokens) / max(1, n_docs)
        df: Counter[str] = Counter()
        for toks in doc_tokens:
            for w in set(toks):
                df[w] += 1

        k1, b = 1.5, 0.75
        q_unique = set(q_tokens)
        scored: list[tuple[float, DocumentChunk]] = []
        for ch, toks in zip(candidates, doc_tokens):
            if not toks:
                continue
            tf = Counter(toks)
            dl = len(toks)
            score = 0.0
            for w in q_unique:
                if tf[w] == 0:
                    continue
                idf = math.log(1.0 + (n_docs - df[w] + 0.5) / (df[w] + 0.5))
                score += idf * (tf[w] * (k1 + 1.0)) / (tf[w] + k1 * (1.0 - b + b * dl / max(avgdl, 1.0)))
            if score > 0.0:
                scored.append((score, ch))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [
            SearchHit(
                chunk=ch,
                score_lexical=round(score, 6),
                score_final=round(score, 6),
            )
            for score, ch in scored[:top_k]
        ]
