"""Pipeline complet RAG + LLM de génération et d'édition des sections (C.5).

Flux exact pour chaque section :
1. Récupère les exigences ciblées et le contexte marché depuis `NormalizedDCEAnalysis` (Modules A/B).
2. Interroge le `HybridRetriever` (C.3) sur les documents indexés de l'entreprise (SOURCE 2).
3. Construit le prompt structuré (C.4).
4. Si 0 source pertinente n'est trouvée :
   - Soit appelle le LLM en mode cadré strict (si `generate_skeleton_with_llm=True`),
   - Soit construit une trame déterministe sans LLM (`skeleton_no_evidence`), toujours avec des
     blocs explicites `[INFORMATION MANQUANTE : ...]` — JAMAIS d'invention.
5. Analyse la réponse : extrait les citations `[Sx]`, repère toute citation invalide/inventée,
   extrait les `[INFORMATION MANQUANTE : ...]`, associe les exigences adressées et retourne un
   `GeneratedSection` traçable et éditable.
"""

from __future__ import annotations

import re
import time
import unicodedata

from module_C.config import ModuleCSettings, load_settings
from module_C.generation.llm import LLMClient
from module_C.generation.prompts import SECTION_SPECS, SECTION_TITLES, build_section_prompt
from module_C.retrieval.retriever import HybridRetriever
from module_C.schemas import (
    PROPOSAL_SECTIONS,
    CompanyDocType,
    GeneratedSection,
    MissingInfoItem,
    NormalizedDCEAnalysis,
    NormalizedRequirement,
    ProposalSectionKey,
    RetrievalResult,
    RetrievedEvidence,
    SourceCitation,
)

_CITATION_RE = re.compile(r"\[S(\d+)\]")
_MISSING_BLOCK_RE = re.compile(r"\[INFORMATION\s+MANQUANTE\s*:\s*([^\]]+)\]", re.IGNORECASE)
_REQ_ID_RE = re.compile(r"\bREQ-\d{3}\b")
_TOKEN_RE = re.compile(r"[a-z0-9]{4,}")
_FR_STOPWORDS = frozenset(
    {
        "pour", "avec", "dans", "sans", "sous", "cette", "etre", "avoir", "faire",
        "projet", "travaux", "marche", "entreprise", "document", "piece", "present",
        "exige", "obligatoire", "offre", "technique", "section", "conforme",
    }
)


def _norm_tokens(text: str) -> set[str]:
    nfkd = unicodedata.normalize("NFKD", (text or "").lower())
    cleaned = "".join(c for c in nfkd if not unicodedata.combining(c))
    return {t for t in _TOKEN_RE.findall(cleaned) if t not in _FR_STOPWORDS}


def extract_citations(markdown_text: str, available_ids: set[str]) -> tuple[list[str], list[str]]:
    """Retourne `(citations_valides_ordonnees, citations_invalides)` trouvées dans un texte."""
    valid: list[str] = []
    invalid: list[str] = []
    seen_v: set[str] = set()
    seen_inv: set[str] = set()

    for m in _CITATION_RE.finditer(markdown_text or ""):
        cid = f"S{m.group(1)}"
        if cid in available_ids:
            if cid not in seen_v:
                seen_v.add(cid)
                valid.append(cid)
        else:
            if cid not in seen_inv:
                seen_inv.add(cid)
                invalid.append(cid)
    return valid, invalid


def extract_missing_info(markdown_text: str) -> list[MissingInfoItem]:
    """Extrait tous les blocs `[INFORMATION MANQUANTE : ...]` présents dans le texte."""
    items: list[MissingInfoItem] = []
    seen: set[str] = set()
    for m in _MISSING_BLOCK_RE.finditer(markdown_text or ""):
        raw = re.sub(r"\s+", " ", m.group(1)).strip()
        if not raw or raw in ("...", "…") or raw in seen:
            continue
        seen.add(raw)
        req_ids = sorted(set(_REQ_ID_RE.findall(raw)))
        items.append(MissingInfoItem(text=raw, requirement_ids=req_ids))
    return items


def _evidences_to_citations(evidences: list[RetrievedEvidence]) -> list[SourceCitation]:
    return [
        SourceCitation(
            citation_id=ev.citation_id,
            chunk_uid=ev.chunk_uid,
            document_id=ev.document_id,
            document_name=ev.document_name,
            doc_type=ev.doc_type,
            section_title=ev.section_title,
            page_start=ev.page_start,
            page_end=ev.page_end,
            excerpt=ev.excerpt,
            text=ev.text,
            score_final=ev.score_final,
        )
        for ev in evidences
    ]


def infer_addressed_requirements(
    markdown_text: str,
    requirements: list[NormalizedRequirement],
    cited_ids: list[str],
) -> list[str]:
    """Identifie de manière conservatrice quelles exigences ont reçu un début de réponse sourcée."""
    if not requirements:
        return []

    # Retire les lignes de manque explicite avant de juger si l'exigence est réellement traitée
    text_without_missing = _MISSING_BLOCK_RE.sub("", markdown_text or "")
    body_tokens = _norm_tokens(text_without_missing)
    explicit_reqs = set(_REQ_ID_RE.findall(text_without_missing))

    addressed: list[str] = []
    for req in requirements:
        if req.id in explicit_reqs:
            addressed.append(req.id)
            continue
        req_tokens = _norm_tokens(req.text)
        if not req_tokens:
            continue
        overlap = len(req_tokens & body_tokens) / len(req_tokens)
        # Si au moins 30 % des mots-clés de l'exigence apparaissent (ou 2+ mots-clés avec citation)
        if overlap >= 0.30 or (cited_ids and len(req_tokens & body_tokens) >= 2):
            addressed.append(req.id)
    return addressed


def build_no_evidence_skeleton(
    section_key: ProposalSectionKey,
    analysis: NormalizedDCEAnalysis,
) -> str:
    """Construit une trame honnête et structurée lorsqu'aucun document entreprise pertinent n'existe."""
    spec = SECTION_SPECS[section_key]
    reqs = analysis.requirements_for_section(section_key)
    ctx = analysis.context

    lines = [
        f"### {spec.title}",
        "",
        f"> **Avertissement** : Aucun extrait pertinent n'a été trouvé dans les documents indexés "
        f"de l'entreprise pour la section « {spec.title} ». Aucune donnée entreprise n'a été inventée.",
        "",
    ]
    if ctx.reference or ctx.title:
        lines.append(
            f"**Contexte du marché** : {ctx.title or 'N/A'} "
            f"(référence `{ctx.reference or 'N/A'}`, Maître d'Ouvrage : {ctx.buyer or 'N/A'})."
        )
        lines.append("")

    lines.append("#### Éléments attendus à compléter avant soumission")
    if reqs:
        for req in reqs:
            src_lbl = f"{req.source.file} p.{req.source.page}" if req.source.file and req.source.page else "DCE"
            lines.append(
                f"- [INFORMATION MANQUANTE : Fournir les justificatifs/contenus de l'entreprise répondant à "
                f"« {req.text} » ({src_lbl}) — exigé par {req.id}]"
            )
    else:
        for item in spec.expected_structure:
            lines.append(f"- [INFORMATION MANQUANTE : Renseigner « {item} » avec les pièces de l'entreprise]")

    return "\n".join(lines)


class ProposalGenerator:
    """Orchestrateur RAG + LLM (C.5) produisant des sections sourcées et éditables."""

    def __init__(
        self,
        retriever: HybridRetriever,
        llm: LLMClient,
        *,
        settings: ModuleCSettings | None = None,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.settings = settings or load_settings()

    def generate_section(
        self,
        section_key: ProposalSectionKey,
        analysis: NormalizedDCEAnalysis,
        *,
        owner_id: int | None = None,
        company_id: int | None = None,
        company_name: str | None = None,
        company_description: str | None = None,
        top_k: int | None = None,
        doc_types_override: list[CompanyDocType] | None = None,
        allow_broad_fallback: bool = True,
        user_instructions: str | None = None,
        call_llm_when_no_evidence: bool = False,
    ) -> GeneratedSection:
        """Exécute le pipeline RAG complet pour une section du Mémoire Technique."""
        t0 = time.perf_counter()
        title = SECTION_TITLES[section_key]
        section_reqs = analysis.requirements_for_section(section_key)
        targeted_ids = [r.id for r in section_reqs]

        # 1. Retrieval C.3 contextualisé par les exigences Module B
        retrieval: RetrievalResult = self.retriever.retrieve_for_section(
            section_key,
            analysis,
            owner_id=owner_id,
            company_id=company_id,
            top_k=top_k,
            doc_types_override=doc_types_override,
            allow_broad_fallback=allow_broad_fallback,
        )

        available_sources = _evidences_to_citations(retrieval.evidences)
        available_ids = {s.citation_id for s in available_sources}
        warnings = list(retrieval.warnings)

        # Avertissement si des exigences ciblées proviennent d'une extraction non vérifiée par Module B
        unverified_in_sec = [r.id for r in section_reqs if not r.source.verified]
        if unverified_in_sec:
            warnings.append(
                f"Exigence(s) non vérifiée(s) dans le DCE d'origine ({', '.join(unverified_in_sec)}) : "
                "validation humaine recommandée."
            )

        # 2. Cas sans aucune source entreprise : pas d'invention !
        if not available_sources and not call_llm_when_no_evidence:
            content = build_no_evidence_skeleton(section_key, analysis)
            missing = extract_missing_info(content)
            return GeneratedSection(
                section_key=section_key,
                title=title,
                content_markdown=content,
                status="skeleton_no_evidence",
                is_edited=False,
                available_sources=[],
                cited_source_ids=[],
                invalid_citations=[],
                requirements_targeted=targeted_ids,
                requirements_addressed=[],
                missing_info=missing,
                warnings=warnings,
                generation_meta={
                    "retrieval_ms": retrieval.duration_ms,
                    "total_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "llm_called": False,
                },
            )

        # 3. Construction du prompt structuré C.4
        t_prompt_0 = time.perf_counter()
        bundle = build_section_prompt(
            section_key,
            analysis,
            retrieval.evidences,
            company_name=company_name,
            company_description=company_description,
            user_instructions=user_instructions,
            settings=self.settings,
        )
        prompt_build_ms = round((time.perf_counter() - t_prompt_0) * 1000.0, 2)
        if bundle.truncated_evidence_ids:
            warnings.append(
                f"Certaines sources ({', '.join(bundle.truncated_evidence_ids)}) ont été tronquées "
                "ou omises pour respecter la fenêtre de contexte du modèle."
            )

        # 4. Appel LLM
        resp = self.llm.generate(bundle.system, bundle.user)
        content = resp.content

        # 5. Audit immédiat des citations et des manques dans le texte produit
        t_post_0 = time.perf_counter()
        cited_ids, invalid_citations = extract_citations(content, available_ids)
        if invalid_citations:
            warnings.append(
                f"Citation(s) invalide(s) détectée(s) dans la génération ({', '.join(invalid_citations)}) : "
                "aucune source correspondante n'a été fournie au modèle."
            )

        missing = extract_missing_info(content)
        addressed = infer_addressed_requirements(content, section_reqs, cited_ids)
        postprocess_ms = round((time.perf_counter() - t_post_0) * 1000.0, 2)

        if available_sources and not cited_ids:
            warnings.append(
                "Le texte généré ne cite aucune source `[Sx]` alors que des documents étaient fournis : "
                "vérifier la traçabilité avant export."
            )

        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        status = "generated" if available_sources else "generated_without_evidence"
        return GeneratedSection(
            section_key=section_key,
            title=title,
            content_markdown=content,
            status=status,
            is_edited=False,
            available_sources=available_sources,
            cited_source_ids=cited_ids,
            invalid_citations=invalid_citations,
            requirements_targeted=targeted_ids,
            requirements_addressed=addressed,
            missing_info=missing,
            warnings=warnings,
            generation_meta={
                "model": resp.usage.model,
                "prompt_tokens": resp.usage.prompt_tokens,
                "completion_tokens": resp.usage.completion_tokens,
                "llm_duration_ms": resp.usage.duration_ms,
                "ollama_load_ms": resp.usage.load_duration_ms,
                "ollama_prompt_eval_ms": resp.usage.prompt_eval_duration_ms,
                "ollama_eval_ms": resp.usage.eval_duration_ms,
                "tokens_per_sec": resp.usage.tokens_per_sec,
                "retrieval_ms": retrieval.duration_ms,
                "prompt_build_ms": prompt_build_ms,
                "postprocess_ms": postprocess_ms,
                "total_ms": total_ms,
                "prompt_chars": bundle.total_chars,
                "llm_called": True,
                "hybrid_retrieval": retrieval.hybrid_used,
                "fallback_retrieval": retrieval.fallback_used,
            },
        )

    def generate_all_sections(
        self,
        analysis: NormalizedDCEAnalysis,
        *,
        owner_id: int | None = None,
        company_id: int | None = None,
        company_name: str | None = None,
        company_description: str | None = None,
        section_keys: list[ProposalSectionKey] | None = None,
        top_k: int | None = None,
    ) -> dict[ProposalSectionKey, GeneratedSection]:
        """Génère séquentiellement toutes les sections demandées (par défaut les 9 sections)."""
        keys = section_keys or [k for k, _ in PROPOSAL_SECTIONS]
        results: dict[ProposalSectionKey, GeneratedSection] = {}
        for key in keys:
            results[key] = self.generate_section(
                key,
                analysis,
                owner_id=owner_id,
                company_id=company_id,
                company_name=company_name,
                company_description=company_description,
                top_k=top_k,
            )
        return results


def apply_user_edit(
    section: GeneratedSection,
    new_content_markdown: str,
    analysis: NormalizedDCEAnalysis | None = None,
) -> GeneratedSection:
    """Met à jour une section après édition manuelle en recalculant citations et manques."""
    available_ids = {s.citation_id for s in section.available_sources}
    cited_ids, invalid_citations = extract_citations(new_content_markdown, available_ids)
    missing = extract_missing_info(new_content_markdown)

    addressed = section.requirements_addressed
    if analysis is not None:
        sec_reqs = analysis.requirements_for_section(section.section_key)
        addressed = infer_addressed_requirements(new_content_markdown, sec_reqs, cited_ids)

    warnings = [w for w in section.warnings if "Citation(s) invalide(s)" not in w and "ne cite aucune source" not in w]
    if invalid_citations:
        warnings.append(
            f"Citation(s) invalide(s) après édition ({', '.join(invalid_citations)})."
        )

    return section.model_copy(
        update={
            "content_markdown": new_content_markdown,
            "status": "edited",
            "is_edited": True,
            "cited_source_ids": cited_ids,
            "invalid_citations": invalid_citations,
            "requirements_addressed": addressed,
            "missing_info": missing,
            "warnings": warnings,
        }
    )
