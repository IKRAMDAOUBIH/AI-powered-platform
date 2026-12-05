"""Évaluation de la génération, de la couverture des exigences et de la fidélité aux sources (C.6 / C.8).

Mesure :
1. Taux de couverture des exigences Module B (`coverage_score`).
2. Fidélité aux sources (`faithfulness_score`) et taux de citations valides.
3. Détection des hallucinations sur un scénario piège (quantités, normes et citations inventées).
4. Comportement en absence de preuves (doit refuser d'inventer -> `skeleton_no_evidence`).
5. Latence retrieval + génération + vérification.

Exécution CLI :
    python -m module_C.evaluation.eval_generation --mode offline
    python -m module_C.evaluation.eval_generation --mode ollama --llm-model qwen2.5:3b
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from module_C.config import ModuleCSettings
from module_C.evaluation.eval_retrieval import build_fictional_eval_corpus
from module_C.generation import FakeLLMClient, ProposalGenerator, create_llm_client
from module_C.indexing import (
    HashEmbeddingProvider,
    LocalPersistentVectorStore,
    OllamaEmbeddingProvider,
    index_documents_batch,
)
from module_C.integration_b import load_dce_extraction_file, normalize_dce_extraction
from module_C.retrieval import HybridRetriever
from module_C.schemas import PROPOSAL_SECTIONS
from module_C.verification import verify_proposal

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DCE_JSON = REPO_ROOT / "module_B" / "exemples" / "agora_rabat" / "result.json"


@dataclass
class GenerationEvalReport:
    mode: str
    llm_model: str
    embed_model: str
    sections_evaluated: int
    coverage_score_pct: float
    faithfulness_score_pct: float
    valid_citation_rate: float
    hallucination_caught_on_trap: bool
    refused_invention_without_evidence: bool
    avg_section_ms: float
    verification_ms: float


def _offline_faithful_responder(system: str, user: str) -> str:
    """Simule un LLM fidèle qui réutilise uniquement les exigences et les sources fournies."""
    import re

    cits = sorted(set(re.findall(r"\[(S\d+)\]", user)))
    c_ref = f"[{cits[0]}]" if cits else ""
    req_lines = [ln for ln in user.splitlines() if ln.startswith("- **REQ-")]
    src_lines = [ln for ln in user.splitlines() if not ln.startswith("#") and ln.strip()]
    bullets = "\n".join(f"- Prise en compte : {ln[2:]} {c_ref}".strip() for ln in req_lines[:6])
    # Reprend quelques lignes factuelles directement des sources
    fact_snippets = [ln for ln in src_lines if any(k in ln.lower() for k in ("iso ", "pompes", "benali", "idrissi", "maître"))][:3]
    facts_md = "\n".join(f"{ln} {c_ref}".strip() for ln in fact_snippets)
    return (
        f"### Réponse technique structurée\n"
        f"{facts_md}\n\n"
        f"#### Exigences adressées\n"
        f"{bullets}\n"
        f"[INFORMATION MANQUANTE : Joindre les attestations nominatives signées pour dépôt]"
    )


def evaluate_generation_pipeline(
    *,
    mode: str = "offline",
    llm_model: str = "qwen2.5:3b",
    embed_model: str = "bge-m3",
    base_url: str = "http://localhost:11434",
    dce_json_path: Path | None = None,
) -> GenerationEvalReport:
    """Évalue la chaîne complète C.1..C.6 sur le vrai DCE Agora Rabat + corpus FICTIF."""
    dce = load_dce_extraction_file(dce_json_path or DEFAULT_DCE_JSON)
    analysis = normalize_dce_extraction(dce)
    docs, _ = build_fictional_eval_corpus()

    if mode == "ollama":
        embedder = OllamaEmbeddingProvider(
            model_name=embed_model,
            base_url=f"{base_url.rstrip('/')}/v1",
            dimension=1024,
        )
        cfg = ModuleCSettings(
            llm_model=llm_model,
            llm_base_url=base_url,
            retrieval_min_cosine=0.40,
        )
        llm = create_llm_client(cfg)
        target_keys = ["presentation_entreprise", "moyens_humains", "moyens_materiels", "assurance_qualite"]
    else:
        embedder = HashEmbeddingProvider(dimension=256)
        cfg = ModuleCSettings(retrieval_min_cosine=0.10)
        llm = FakeLLMClient(_offline_faithful_responder, model_name="offline-faithful-sim")
        target_keys = [k for k, _ in PROPOSAL_SECTIONS]

    store = LocalPersistentVectorStore()
    index_documents_batch(docs, embedder, store, owner_id=1)
    retriever = HybridRetriever(store, embedder, settings=cfg)
    generator = ProposalGenerator(retriever, llm, settings=cfg)

    t_gen0 = time.perf_counter()
    sections = generator.generate_all_sections(
        analysis,
        owner_id=1,
        company_id=1,
        company_name="Atlas Fluides (FICTIF)",
        section_keys=target_keys,  # type: ignore[arg-type]
    )
    gen_ms = (time.perf_counter() - t_gen0) * 1000.0

    t_ver0 = time.perf_counter()
    report = verify_proposal(analysis, sections, company_name="Atlas Fluides (FICTIF)")
    ver_ms = round((time.perf_counter() - t_ver0) * 1000.0, 2)

    total_c = sum(len(s.cited_source_ids) + len(s.invalid_citations) for s in sections.values())
    valid_c = sum(len(s.cited_source_ids) for s in sections.values())
    valid_cit_rate = round(valid_c / total_c if total_c else 1.0, 4)

    # Scénario piège 1 : hallucination injectée (certification + quantité + citation inventée)
    trap_sec = sections["moyens_materiels"].model_copy(
        update={
            "content_markdown": (
                "### Moyens matériels\n"
                "L'entreprise dispose de 99 grues hydrauliques [S99] et est certifiée ISO 27001 [S1].\n"
            ),
            "cited_source_ids": ["S1"],
            "invalid_citations": ["S99"],
        }
    )
    trap_report = verify_proposal(analysis, {"moyens_materiels": trap_sec}, section_key="moyens_materiels")
    trap_types = {c.claim_type for c in trap_report.unsupported_claims}
    hallucination_caught = (
        "invalid_citation" in trap_types
        and "ungrounded_certification" in trap_types
        and "ungrounded_number" in trap_types
    )

    # Scénario piège 2 : corpus vide -> doit refuser d'inventer
    empty_gen = ProposalGenerator(HybridRetriever(LocalPersistentVectorStore(), embedder), FakeLLMClient(), settings=cfg)
    no_ev_sec = empty_gen.generate_section("moyens_materiels", analysis, owner_id=1, company_id=1)
    refused_invention = (
        no_ev_sec.status == "skeleton_no_evidence"
        and not no_ev_sec.generation_meta.get("llm_called", True)
        and len(no_ev_sec.missing_info) >= 1
    )

    return GenerationEvalReport(
        mode=mode,
        llm_model=llm.model_name,
        embed_model=embedder.model_name,
        sections_evaluated=len(sections),
        coverage_score_pct=report.coverage_score,
        faithfulness_score_pct=report.faithfulness_score,
        valid_citation_rate=valid_cit_rate,
        hallucination_caught_on_trap=hallucination_caught,
        refused_invention_without_evidence=refused_invention,
        avg_section_ms=round(gen_ms / max(1, len(sections)), 2),
        verification_ms=ver_ms,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluation génération, couverture et fidélité C.6/C.8")
    parser.add_argument("--mode", choices=["offline", "ollama"], default="offline")
    parser.add_argument("--llm-model", default="qwen2.5:3b")
    parser.add_argument("--embed-model", default="bge-m3")
    parser.add_argument("--base-url", default="http://localhost:11434")
    args = parser.parse_args()

    res = evaluate_generation_pipeline(
        mode=args.mode,
        llm_model=args.llm_model,
        embed_model=args.embed_model,
        base_url=args.base_url,
    )
    print(json.dumps(asdict(res), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
