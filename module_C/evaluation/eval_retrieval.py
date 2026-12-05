"""Benchmark d'évaluation du système de recherche C.3 (Recall@K, Precision@K, MRR, rejet du bruit, latence).

Compare automatiquement :
1. Recherche sémantique seule (`hybrid=False`)
2. Recherche hybride sémantique + lexicale fusionnée par RRF (`hybrid=True`)

Le jeu de test intégré est **EXPLICITEMENT FICTIF** (uniquement destiné aux tests et benchmarks).
Exécution CLI :
    python -m module_C.evaluation.eval_retrieval --provider hash
    python -m module_C.evaluation.eval_retrieval --provider ollama --model bge-m3 --dim 1024
"""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import asdict, dataclass
from typing import Sequence

from module_C.indexing import (
    EmbeddingProvider,
    HashEmbeddingProvider,
    LocalPersistentVectorStore,
    OllamaEmbeddingProvider,
    SentenceTransformerEmbeddingProvider,
    index_documents_batch,
)
from module_C.retrieval import HybridRetriever
from module_C.schemas import (
    AnonymizationStats,
    ClassificationResult,
    CompanyDocType,
    DocumentMetadata,
    ExtractedPage,
    PreprocessedDocument,
    RetrievalFilters,
)


@dataclass(frozen=True)
class EvalQueryCase:
    """Cas de test annoté : requête métier + identifiants de documents pertinents attendus."""

    case_id: str
    query: str
    expected_doc_uids: tuple[str, ...]  # vide => requête hors sujet (doit retourner 0 résultat)
    doc_types: tuple[CompanyDocType, ...] | None = None


@dataclass
class RetrievalEvalMetrics:
    mode: str
    embedder: str
    top_k: int
    total_queries: int
    in_domain_queries: int
    out_of_domain_queries: int
    recall_at_k: float
    precision_at_k: float
    mrr: float
    noise_rejection_rate: float
    avg_latency_ms: float
    p95_latency_ms: float


def build_fictional_eval_corpus() -> tuple[list[PreprocessedDocument], list[EvalQueryCase]]:
    """Construit un corpus de test FICTIF multi-documents représentatif d'une entreprise BTP/Fluides."""

    def _doc(uid: str, name: str, doc_type: CompanyDocType, text: str, years: list[int], certs: list[str]) -> PreprocessedDocument:
        return PreprocessedDocument(
            document_uid=uid,
            company_id=1,
            original_name=name,
            classification=ClassificationResult(doc_type=doc_type, confidence=0.95),
            metadata=DocumentMetadata(
                title=f"[FICTIF] {name}",
                original_name=name,
                file_extension=".docx",
                size_bytes=2048,
                sha256=uid.ljust(64, "0")[:64],
                page_count=1,
                word_count=len(text.split()),
                table_count=0,
                language="fr",
                years_mentioned=years,
                certifications_mentioned=certs,
            ),
            anonymization=AnonymizationStats(enabled=(doc_type in ("cv", "rh"))),
            pages=[ExtractedPage(file=name, page=1, text=text, method="docx", tables=[])],
        )

    docs = [
        _doc(
            "fictif-cv-chef",
            "CV_Chef_Projet_Fluides_FICTIF.docx",
            "cv",
            "# Curriculum Vitae – Karim Benali (FICTIF)\n\n"
            "Ingénieur d'État en Génie Énergétique et Fluides (EMI Rabat, 2013), 12 ans d'expérience "
            "en pilotage de chantiers CVC, plomberie sanitaire et désenfumage pour bâtiments publics.",
            [2013, 2024],
            [],
        ),
        _doc(
            "fictif-cv-hse",
            "CV_Responsable_HSE_FICTIF.docx",
            "cv",
            "# Curriculum Vitae – Salma Idrissi (FICTIF)\n\n"
            "Responsable Hygiène Sécurité Environnement (HSE) certifiée ISO 45001, 8 ans d'expérience "
            "en prévention des risques chantiers, plans de sécurité, audits chantier propre et formation EPI.",
            [2018, 2025],
            ["ISO 45001"],
        ),
        _doc(
            "fictif-mat-fluides",
            "Parc_Materiel_Fluides_FICTIF.pdf",
            "materiel",
            "# Parc Matériel et Équipements Techniques (FICTIF)\n\n"
            "Moyens matériels en propriété : 3 pompes d'épreuve hydraulique 40 bars avec manomètre étalonné, "
            "2 postes de soudure PEHD par électrofusion DN 20 à DN 160, 2 analyseurs de combustion, "
            "cintreuses hydrauliques, sertisseuses multicouche et 3 véhicules utilitaires.",
            [2025],
            [],
        ),
        _doc(
            "fictif-ref-hopital",
            "Attestation_Reference_Hopital_FICTIF.pdf",
            "reference_projet",
            "# Attestation de bonne exécution (FICTIF)\n\n"
            "Maître d'ouvrage : Centre Hospitalier Régional. Travaux similaires de plomberie sanitaire, "
            "climatisation centrale et réseaux fluides médicaux. Montant TTC : 14 200 000 MAD. "
            "Réception définitive sans réserve en novembre 2024.",
            [2024],
            ["ISO 9001"],
        ),
        _doc(
            "fictif-paq-qualite",
            "Plan_Assurance_Qualite_PAQ_FICTIF.docx",
            "methodologie",
            "# Plan d'Assurance Qualité (PAQ) et Méthodologie d'Exécution (FICTIF)\n\n"
            "Procédure de contrôle qualité ISO 9001:2015 : établissement des plans d'exécution et notes de calcul, "
            "fiches de contrôle des essais d'étanchéité avant fermeture des gaines, gestion des non-conformités, "
            "nettoyage quotidien du chantier et remise du dossier de récolement sous 15 jours.",
            [2025],
            ["ISO 9001:2015"],
        ),
        _doc(
            "fictif-cert-iso",
            "Certificats_ISO_Qualification_FICTIF.pdf",
            "certification",
            "# Certificats de Qualification et Normes (FICTIF)\n\n"
            "Système de management certifié ISO 9001:2015 (Qualité) et ISO 45001 (Santé et Sécurité au travail). "
            "Certificat de qualification et classification du Ministère de l'Équipement secteur Fluides Classe 2.",
            [2024, 2025],
            ["ISO 9001:2015", "ISO 45001"],
        ),
        _doc(
            "fictif-rh-org",
            "Organigramme_Chantier_RH_FICTIF.docx",
            "rh",
            "# Organisation de Chantier et Effectif Encadrement (FICTIF)\n\n"
            "Organigramme type de gouvernance chantier : Directeur de travaux, Chef de projet dédié, "
            "Conducteur de travaux fluides, Responsable HSE, participation hebdomadaire aux rendez-vous de chantier "
            "et reporting d'avancement auprès du Maître d'Ouvrage.",
            [2025],
            [],
        ),
    ]

    cases = [
        EvalQueryCase(
            "Q1-cv-chef",
            "Ingénieur chef de projet fluides CVC plomberie sanitaire expérience bâtiments publics",
            ("fictif-cv-chef",),
            ("cv", "rh"),
        ),
        EvalQueryCase(
            "Q2-materiel",
            "Moyens matériels postes de soudure PEHD électrofusion pompes épreuve hydraulique",
            ("fictif-mat-fluides",),
            ("materiel", "methodologie"),
        ),
        EvalQueryCase(
            "Q3-reference",
            "Attestation de bonne exécution travaux similaires plomberie climatisation réception définitive",
            ("fictif-ref-hopital",),
            ("reference_projet", "memoire_technique"),
        ),
        EvalQueryCase(
            "Q4-qualite-recollement",
            "Plan assurance qualité plans d'exécution essais étanchéité nettoyage chantier récolement 15 jours",
            ("fictif-paq-qualite",),
            ("methodologie", "certification"),
        ),
        EvalQueryCase(
            "Q5-certifications",
            "Qualification classification Ministère Équipement ISO 9001:2015 ISO 45001",
            ("fictif-cert-iso", "fictif-paq-qualite", "fictif-cv-hse"),
            None,
        ),
        EvalQueryCase(
            "Q6-organisation-rdv",
            "Organigramme chantier gouvernance conducteur de travaux rendez-vous de chantier reporting",
            ("fictif-rh-org",),
            ("rh", "methodologie"),
        ),
        EvalQueryCase(
            "Q7-hse-securite",
            "Responsable HSE prévention risques chantier formation EPI ISO 45001",
            ("fictif-cv-hse",),
            ("cv", "methodologie", "certification"),
        ),
        # Requêtes hors domaine : doivent être rejetées (0 résultat retourné)
        EvalQueryCase(
            "Q8-hors-sujet-agriculture",
            "Tracteurs agricoles semences blé irrigation goutte à goutte élevage bovin",
            (),
            None,
        ),
        EvalQueryCase(
            "Q9-hors-sujet-cyber",
            "Audit pentest pare-feu SIEM cybersécurité SOC Kubernetes blockchain",
            (),
            None,
        ),
    ]
    return docs, cases


def evaluate_retriever(
    embedder: EmbeddingProvider,
    *,
    hybrid: bool = True,
    top_k: int = 3,
    min_semantic_score: float = 0.25,
    docs: Sequence[PreprocessedDocument] | None = None,
    cases: Sequence[EvalQueryCase] | None = None,
) -> RetrievalEvalMetrics:
    """Exécute le benchmark complet et calcule Recall@K, Precision@K, MRR, rejet du bruit et latence."""
    default_docs, default_cases = build_fictional_eval_corpus()
    eval_docs = list(docs) if docs is not None else default_docs
    eval_cases = list(cases) if cases is not None else default_cases

    store = LocalPersistentVectorStore()
    index_documents_batch(eval_docs, embedder, store, owner_id=1)
    retriever = HybridRetriever(store, embedder)

    recalls: list[float] = []
    precisions: list[float] = []
    rrs: list[float] = []
    ood_rejected = 0
    ood_total = 0
    latencies: list[float] = []

    for case in eval_cases:
        filters = RetrievalFilters(
            owner_id=1,
            company_id=1,
            doc_types=list(case.doc_types) if case.doc_types else None,
        )
        res = retriever.retrieve(
            case.query,
            filters=filters,
            top_k=top_k,
            hybrid=hybrid,
            min_semantic_score=min_semantic_score,
        )
        latencies.append(res.duration_ms)
        returned_uids = [ev.document_uid for ev in res.evidences]

        if not case.expected_doc_uids:
            ood_total += 1
            if not returned_uids:
                ood_rejected += 1
            continue

        expected_set = set(case.expected_doc_uids)
        unique_returned = list(dict.fromkeys(returned_uids))
        hits = [uid for uid in unique_returned if uid in expected_set]

        recalls.append(len(hits) / len(expected_set))
        precisions.append(len(hits) / max(1, len(unique_returned)))

        rr = 0.0
        for rank, uid in enumerate(unique_returned, start=1):
            if uid in expected_set:
                rr = 1.0 / rank
                break
        rrs.append(rr)

    sorted_lat = sorted(latencies)
    p95_idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat))) if sorted_lat else 0

    return RetrievalEvalMetrics(
        mode="hybrid_rrf" if hybrid else "semantic_only",
        embedder=embedder.model_name,
        top_k=top_k,
        total_queries=len(eval_cases),
        in_domain_queries=len(recalls),
        out_of_domain_queries=ood_total,
        recall_at_k=round(statistics.mean(recalls) if recalls else 0.0, 4),
        precision_at_k=round(statistics.mean(precisions) if precisions else 0.0, 4),
        mrr=round(statistics.mean(rrs) if rrs else 0.0, 4),
        noise_rejection_rate=round(ood_rejected / ood_total if ood_total else 1.0, 4),
        avg_latency_ms=round(statistics.mean(latencies) if latencies else 0.0, 2),
        p95_latency_ms=round(sorted_lat[p95_idx] if sorted_lat else 0.0, 2),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluation du système de recherche C.3")
    parser.add_argument("--provider", choices=["hash", "ollama", "sentence_transformers"], default="hash")
    parser.add_argument("--model", default="bge-m3")
    parser.add_argument("--base-url", default="http://localhost:11434/v1")
    parser.add_argument("--dim", type=int, default=256)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--min-score", type=float, default=0.20)
    args = parser.parse_args()

    if args.provider == "hash":
        embedder: EmbeddingProvider = HashEmbeddingProvider(dimension=args.dim)
    elif args.provider == "ollama":
        embedder = OllamaEmbeddingProvider(model_name=args.model, base_url=args.base_url, dimension=args.dim)
    else:
        embedder = SentenceTransformerEmbeddingProvider(model_name=args.model, dimension=args.dim)

    sem_metrics = evaluate_retriever(embedder, hybrid=False, top_k=args.top_k, min_semantic_score=args.min_score)
    hyb_metrics = evaluate_retriever(embedder, hybrid=True, top_k=args.top_k, min_semantic_score=args.min_score)
    print(json.dumps({"semantic_only": asdict(sem_metrics), "hybrid_rrf": asdict(hyb_metrics)}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
