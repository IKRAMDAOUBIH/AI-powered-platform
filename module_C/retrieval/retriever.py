"""Système de recherche intelligent (C.3) : sémantique + lexical français + fusion RRF + garde anti-bruit.

Garanties clés :
- Recherche hybride (cosinus `pgvector`/local + plein texte français) fusionnée par Reciprocal Rank Fusion.
- Filtrage strict par `owner_id`, `company_id`, `doc_type`, `document_ids` et métadonnées
  (`min_year`, `required_certifications`, `language`).
- Garde-fou anti-bruit : rejette tout chunk sous le seuil minimal de pertinence (ne retourne jamais
  des passages hors sujet pour « remplir » le top-K).
- Diversité par document (`max_per_doc`) et déduplication pour éviter de saturer le contexte avec
  des extraits redondants d'un seul fichier.
- Traçabilité complète : chaque extrait reçoit son identifiant de citation `[S1]`, `[S2]`…
"""

from __future__ import annotations

import hashlib
import re
import time
from collections import Counter
from typing import Sequence

from module_C.config import ModuleCSettings, load_settings
from module_C.indexing.embeddings import EmbeddingProvider
from module_C.indexing.store import VectorStore
from module_C.retrieval.section_mapping import build_query_from_analysis
from module_C.schemas import (
    DocumentChunk,
    NormalizedDCEAnalysis,
    ProposalSectionKey,
    RetrievalFilters,
    RetrievalResult,
    RetrievedEvidence,
    SearchHit,
)


def _text_fingerprint(text: str) -> str:
    norm = re.sub(r"\s+", " ", (text or "").strip().lower())
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()


def _make_excerpt(text: str, max_len: int = 240) -> str:
    compact = re.sub(r"\s+", " ", (text or "").strip())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1].rstrip() + "…"


def _matches_metadata_filters(chunk: DocumentChunk, filters: RetrievalFilters) -> bool:
    """Applique les filtres fins sur les métadonnées stockées dans le chunk."""
    meta = chunk.metadata or {}

    if filters.language is not None:
        doc_lang = meta.get("language")
        if doc_lang and doc_lang != filters.language:
            return False

    if filters.min_year is not None:
        years = meta.get("years_mentioned") or []
        if not years or max(int(y) for y in years) < filters.min_year:
            return False

    if filters.required_certifications:
        chunk_certs = {str(c).upper() for c in (meta.get("certifications_mentioned") or [])}
        chunk_text_upper = chunk.text.upper()
        for req_cert in filters.required_certifications:
            target = req_cert.strip().upper()
            if not target:
                continue
            if target not in chunk_certs and target not in chunk_text_upper:
                return False

    return True


def fuse_rrf(
    semantic_hits: Sequence[SearchHit],
    lexical_hits: Sequence[SearchHit],
    *,
    rrf_k: int = 60,
    semantic_weight: float = 0.65,
    lexical_weight: float = 0.35,
) -> list[SearchHit]:
    """Combine les classements sémantique et lexical par Reciprocal Rank Fusion (RRF)."""
    by_uid: dict[str, dict] = {}

    for rank, hit in enumerate(semantic_hits, start=1):
        uid = hit.chunk.chunk_uid
        entry = by_uid.setdefault(
            uid,
            {"chunk": hit.chunk, "sem": 0.0, "lex": 0.0, "rrf": 0.0},
        )
        entry["sem"] = max(entry["sem"], float(hit.score_semantic))
        entry["rrf"] += semantic_weight / (rrf_k + rank)

    for rank, hit in enumerate(lexical_hits, start=1):
        uid = hit.chunk.chunk_uid
        entry = by_uid.setdefault(
            uid,
            {"chunk": hit.chunk, "sem": 0.0, "lex": 0.0, "rrf": 0.0},
        )
        entry["lex"] = max(entry["lex"], float(hit.score_lexical))
        entry["rrf"] += lexical_weight / (rrf_k + rank)

    fused = [
        SearchHit(
            chunk=data["chunk"],
            score_semantic=round(data["sem"], 6),
            score_lexical=round(data["lex"], 6),
            score_final=round(data["rrf"], 6),
        )
        for data in by_uid.values()
    ]
    fused.sort(key=lambda h: (h.score_final, h.score_semantic, h.score_lexical), reverse=True)
    return fused


class HybridRetriever:
    """Retriever principal du Module C (compatible `PgVectorStore` et `LocalPersistentVectorStore`)."""

    def __init__(
        self,
        store: VectorStore,
        embedder: EmbeddingProvider,
        *,
        settings: ModuleCSettings | None = None,
        rrf_k: int = 60,
        semantic_weight: float = 0.65,
        lexical_weight: float = 0.35,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self.settings = settings or load_settings()
        self.rrf_k = rrf_k
        self.semantic_weight = semantic_weight
        self.lexical_weight = lexical_weight

    def retrieve(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k: int | None = None,
        hybrid: bool = True,
        min_semantic_score: float | None = None,
        min_lexical_score: float = 0.05,
        max_per_doc: int | None = None,
        allow_broad_fallback: bool = False,
        section_key: ProposalSectionKey | None = None,
    ) -> RetrievalResult:
        """Recherche les extraits pertinents et vérifiés dans le corpus de l'entreprise."""
        t0 = time.perf_counter()
        cleaned_query = (query or "").strip()
        f = filters or RetrievalFilters()
        k = top_k if top_k is not None else self.settings.retrieval_top_k
        min_sem = min_semantic_score if min_semantic_score is not None else self.settings.retrieval_min_cosine
        cap_doc = max_per_doc if max_per_doc is not None else self.settings.retrieval_max_per_doc

        if not cleaned_query:
            return RetrievalResult(
                query="",
                section_key=section_key,
                hybrid_used=hybrid,
                warnings=["Requête vide : aucune recherche effectuée."],
            )

        query_vec = self.embedder.embed_query(cleaned_query)
        evidences, total_cand, low_score_dropped = self._run_pass(
            cleaned_query=cleaned_query,
            query_vec=query_vec,
            filters=f,
            top_k=k,
            hybrid=hybrid,
            min_sem=min_sem,
            min_lex=min_lexical_score,
            max_per_doc=cap_doc,
        )

        fallback_used = False
        warnings: list[str] = []

        # Repli élargi optionnel : si le filtre `doc_types` n'a rien donné mais qu'on autorise
        # l'élargissement, on relance sur tous les types en gardant le seuil strict anti-bruit.
        if not evidences and allow_broad_fallback and f.doc_types:
            broad_filters = f.model_copy(update={"doc_types": None})
            evidences, broad_cand, broad_dropped = self._run_pass(
                cleaned_query=cleaned_query,
                query_vec=query_vec,
                filters=broad_filters,
                top_k=k,
                hybrid=hybrid,
                min_sem=min_sem,
                min_lex=min_lexical_score,
                max_per_doc=cap_doc,
            )
            total_cand += broad_cand
            low_score_dropped += broad_dropped
            if evidences:
                fallback_used = True
                warnings.append(
                    f"Aucun extrait pertinent dans les types prioritaires ({', '.join(f.doc_types)}) : "
                    "recherche élargie aux autres documents de l'entreprise."
                )

        if not evidences:
            warnings.append(
                "Aucun extrait pertinent trouvé dans les documents indexés de l'entreprise "
                "au-dessus du seuil de fiabilité."
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return RetrievalResult(
            query=cleaned_query,
            section_key=section_key,
            hybrid_used=hybrid,
            fallback_used=fallback_used,
            evidences=evidences,
            total_candidates=total_cand,
            filtered_out_low_score=low_score_dropped,
            duration_ms=elapsed_ms,
            warnings=warnings,
        )

    def _run_pass(
        self,
        *,
        cleaned_query: str,
        query_vec: Sequence[float],
        filters: RetrievalFilters,
        top_k: int,
        hybrid: bool,
        min_sem: float,
        min_lex: float,
        max_per_doc: int,
    ) -> tuple[list[RetrievedEvidence], int, int]:
        pool_k = max(top_k * 4, 25)

        # On récupère les candidats sans seuil bas côté store afin de mesurer exactement
        # combien sont rejetés par la porte anti-bruit.
        sem_hits = self.store.search_semantic(
            query_vec,
            top_k=pool_k,
            owner_id=filters.owner_id,
            company_id=filters.company_id,
            doc_types=filters.doc_types,
            document_ids=filters.document_ids,
            min_score=-1.0,
        )
        lex_hits = (
            self.store.search_lexical(
                cleaned_query,
                top_k=pool_k,
                owner_id=filters.owner_id,
                company_id=filters.company_id,
                doc_types=filters.doc_types,
                document_ids=filters.document_ids,
            )
            if hybrid
            else []
        )

        # Conserve la carte des scores sémantiques réels pour la porte anti-bruit
        sem_score_map = {h.chunk.chunk_uid: float(h.score_semantic) for h in sem_hits}

        if hybrid:
            candidates = fuse_rrf(
                sem_hits,
                lex_hits,
                rrf_k=self.rrf_k,
                semantic_weight=self.semantic_weight,
                lexical_weight=self.lexical_weight,
            )
        else:
            candidates = list(sem_hits)

        total_candidates = len(candidates)
        low_score_dropped = 0
        seen_fingerprints: set[str] = set()
        per_doc_counts: Counter[str] = Counter()
        evidences: list[RetrievedEvidence] = []

        for hit in candidates:
            ch = hit.chunk
            sem_s = sem_score_map.get(ch.chunk_uid, float(hit.score_semantic))
            lex_s = float(hit.score_lexical)

            # 1. Porte anti-bruit : rejette les passages non pertinents
            if hybrid:
                # Accepté si score sémantique >= min_sem OU correspondance lexicale solide
                # (ex. acronyme exact "ISO 9001" ou référence précise)
                passes_gate = (sem_s >= min_sem) or (lex_s >= min_lex and sem_s >= min_sem * 0.45)
            else:
                passes_gate = sem_s >= min_sem

            if not passes_gate:
                low_score_dropped += 1
                continue

            # 2. Filtres métadonnées (année min, certifications, langue)
            if not _matches_metadata_filters(ch, filters):
                continue

            # 3. Déduplication de contenu identique
            fp = _text_fingerprint(ch.text)
            if fp in seen_fingerprints:
                continue

            # 4. Plafond par document pour garantir la diversité des sources (ex. plusieurs CV)
            doc_key = str(ch.document_id) if ch.document_id is not None else ch.document_uid
            if per_doc_counts[doc_key] >= max_per_doc:
                continue

            seen_fingerprints.add(fp)
            per_doc_counts[doc_key] += 1
            citation_idx = len(evidences) + 1
            evidences.append(
                RetrievedEvidence(
                    citation_id=f"S{citation_idx}",
                    chunk_uid=ch.chunk_uid,
                    document_uid=ch.document_uid,
                    document_id=ch.document_id,
                    document_name=ch.document_name,
                    doc_type=ch.doc_type,
                    section_title=ch.section_title,
                    page_start=ch.page_start,
                    page_end=ch.page_end,
                    text=ch.text,
                    excerpt=_make_excerpt(ch.text),
                    score_semantic=round(sem_s, 6),
                    score_lexical=round(lex_s, 6),
                    score_final=round(float(hit.score_final), 6),
                    metadata=dict(ch.metadata),
                )
            )
            if len(evidences) >= top_k:
                break

        return evidences, total_candidates, low_score_dropped

    def retrieve_for_section(
        self,
        section_key: ProposalSectionKey,
        analysis: NormalizedDCEAnalysis,
        *,
        owner_id: int | None = None,
        company_id: int | None = None,
        top_k: int | None = None,
        hybrid: bool = True,
        min_semantic_score: float | None = None,
        doc_types_override: list | None = None,
        allow_broad_fallback: bool = True,
    ) -> RetrievalResult:
        """Recherche contextualisée pour une section du Mémoire Technique à partir de Module B."""
        query, _, default_types = build_query_from_analysis(section_key, analysis)
        filters = RetrievalFilters(
            owner_id=owner_id,
            company_id=company_id,
            doc_types=doc_types_override if doc_types_override is not None else default_types,
        )
        return self.retrieve(
            query,
            filters=filters,
            top_k=top_k,
            hybrid=hybrid,
            min_semantic_score=min_semantic_score,
            allow_broad_fallback=allow_broad_fallback,
            section_key=section_key,
        )
