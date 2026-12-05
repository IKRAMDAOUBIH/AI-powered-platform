"""Correspondance entre sections du Mémoire Technique, types de documents SOURCE 2 et requêtes DCE (C.3)."""

from __future__ import annotations

from module_C.schemas import (
    CompanyDocType,
    NormalizedDCEAnalysis,
    NormalizedRequirement,
    ProposalSectionKey,
    TenderContext,
)

# Types de documents entreprise prioritaires pour chaque section du mémoire technique
SECTION_DOC_TYPES: dict[ProposalSectionKey, list[CompanyDocType]] = {
    "presentation_entreprise": ["memoire_technique", "reference_projet", "certification"],
    "comprehension_besoin": ["memoire_technique", "methodologie", "reference_projet"],
    "methodologie": ["methodologie", "memoire_technique", "reference_projet"],
    "organisation_projet": ["rh", "methodologie", "memoire_technique"],
    "moyens_humains": ["cv", "rh", "memoire_technique"],
    "moyens_materiels": ["materiel", "memoire_technique", "methodologie"],
    "planning": ["methodologie", "memoire_technique", "reference_projet"],
    "assurance_qualite": ["certification", "methodologie", "memoire_technique"],
    "securite_risques": ["methodologie", "certification", "memoire_technique"],
}

# Mots-clés métier ciblés par section pour enrichir la requête RAG en français
SECTION_QUERY_HINTS: dict[ProposalSectionKey, str] = {
    "presentation_entreprise": "présentation entreprise références projets similaires attestations bonne exécution qualifications agréments",
    "comprehension_besoin": "compréhension besoin contexte prestations techniques contraintes projet",
    "methodologie": "méthodologie exécution mode opératoire solution technique plans exécution récolement",
    "organisation_projet": "organisation chantier gouvernance pilotage coordination réunions suivi",
    "moyens_humains": "équipe intervenants CV diplômes expériences chef de projet ingénieur encadrement organigramme",
    "moyens_materiels": "parc matériel équipements engins outillage véhicules moyens techniques",
    "planning": "planning prévisionnel délais exécution phasage jalons livraison",
    "assurance_qualite": "plan assurance qualité PAQ ISO 9001 contrôles essais réception garantie",
    "securite_risques": "sécurité HSE hygiène environnement prévention risques chantier ISO 45001",
}


def default_doc_types_for_section(section_key: ProposalSectionKey) -> list[CompanyDocType]:
    """Retourne les types de documents SOURCE 2 recommandés pour une section donnée."""
    return list(SECTION_DOC_TYPES[section_key])


def build_section_query(
    section_key: ProposalSectionKey,
    context: TenderContext,
    requirements: list[NormalizedRequirement],
    *,
    max_req_snippets: int = 6,
) -> str:
    """Construit une requête de recherche riche à partir du contexte marché et des exigences Module B."""
    parts: list[str] = [SECTION_QUERY_HINTS[section_key]]

    if context.title:
        parts.append(context.title[:220])
    if context.domain:
        parts.append(context.domain)
    if context.tender_type:
        parts.append(context.tender_type)

    for req in requirements[:max_req_snippets]:
        parts.append(req.text[:160])

    # Pour la compréhension, la méthodologie et le matériel, ajoute un aperçu des chapitres BPU
    if section_key in ("comprehension_besoin", "methodologie", "moyens_materiels") and context.bpu_chapters:
        bpu_terms: list[str] = []
        for ch in context.bpu_chapters[:4]:
            bpu_terms.extend(ch.sample_designations[:2])
        if bpu_terms:
            parts.append(" ".join(bpu_terms)[:250])

    return " | ".join(p.strip() for p in parts if p and p.strip())


def build_query_from_analysis(
    section_key: ProposalSectionKey,
    analysis: NormalizedDCEAnalysis,
) -> tuple[str, list[NormalizedRequirement], list[CompanyDocType]]:
    """Prépare (requête, exigences_ciblées, doc_types) pour une section à partir de l'analyse Module B."""
    reqs = analysis.requirements_for_section(section_key)
    query = build_section_query(section_key, analysis.context, reqs)
    doc_types = default_doc_types_for_section(section_key)
    return query, reqs, doc_types
