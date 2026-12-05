"""Ingénierie de prompts structurés pour les 9 sections du Mémoire Technique (C.4).

Chaque section dispose :
- D'un objectif rédactionnel précis adapté aux marchés publics marocains (décret n° 2-22-431).
- De consignes strictes anti-hallucination : interdiction absolue d'inventer des expériences,
  CV, diplômes, équipements, certifications ou chiffres non présents dans les sources `[Sx]`.
- D'une gestion explicite des manques : `[INFORMATION MANQUANTE : ...]` dès qu'une exigence
  du DCE ne trouve aucun appui documentaire.
- D'un budget de caractères maîtrisé pour rester compatible avec les contextes Ollama (8192 tokens).
"""

from __future__ import annotations

from dataclasses import dataclass

from module_C.config import ModuleCSettings, load_settings
from module_C.schemas import (
    PROPOSAL_SECTIONS,
    NormalizedDCEAnalysis,
    NormalizedRequirement,
    PromptBundle,
    ProposalSectionKey,
    RetrievedEvidence,
    TenderContext,
)

SECTION_TITLES: dict[ProposalSectionKey, str] = dict(PROPOSAL_SECTIONS)


@dataclass(frozen=True)
class SectionPromptSpec:
    """Spécification rédactionnelle dédiée à une section du mémoire technique."""

    key: ProposalSectionKey
    title: str
    objective: str
    expected_structure: tuple[str, ...]
    grounding_focus: str


SECTION_SPECS: dict[ProposalSectionKey, SectionPromptSpec] = {
    "presentation_entreprise": SectionPromptSpec(
        key="presentation_entreprise",
        title=SECTION_TITLES["presentation_entreprise"],
        objective=(
            "Présenter l'entreprise candidate, son positionnement métier, ses qualifications/"
            "certifications prouvées et ses références de marchés similaires."
        ),
        expected_structure=(
            "Identité et domaine d'activité prouvés de l'entreprise",
            "Qualifications, agréments et certifications vérifiés",
            "Tableau ou liste structurée des références de projets similaires (maître d'ouvrage, objet, montant, année, réception)",
            "Adéquation globale avec les exigences du DCE",
        ),
        grounding_focus=(
            "Ne cite aucune référence, aucun montant de marché passé, aucun agrément ou norme ISO "
            "qui ne figure pas explicitement dans les sources [Sx] ou dans le profil entreprise."
        ),
    ),
    "comprehension_besoin": SectionPromptSpec(
        key="comprehension_besoin",
        title=SECTION_TITLES["comprehension_besoin"],
        objective=(
            "Démontrer une compréhension fine de l'objet du marché, des contraintes du site/acheteur, "
            "du mode de jugement, des clauses éliminatoires et des grandes familles techniques du BPU."
        ),
        expected_structure=(
            "Rappel précis de l'objet du marché, du Maître d'Ouvrage et du lieu d'exécution",
            "Analyse des enjeux techniques et des postes majeurs du Détail Estimatif / BPU",
            "Prise en compte des contraintes réglementaires, clauses éliminatoires et critères de jugement",
            "Retour d'expérience mobilisable issu des sources entreprise [Sx]",
        ),
        grounding_focus=(
            "Appuie les données du marché sur le contexte DCE fourni et les retours d'expérience sur [Sx]. "
            "Ne fabrique aucune visite de site ni donnée technique non présente dans le DCE ou [Sx]."
        ),
    ),
    "methodologie": SectionPromptSpec(
        key="methodologie",
        title=SECTION_TITLES["methodologie"],
        objective=(
            "Décrire de façon opérationnelle la méthodologie d'exécution, les modes opératoires, "
            "la solution technique proposée et la conformité aux obligations du CPS."
        ),
        expected_structure=(
            "Approche technique générale et phase préparatoire (études d'exécution, validation des plans)",
            "Modes opératoires par grande famille de prestations",
            "Interface avec le Maître d'Ouvrage / maîtrise d'œuvre et livrables (plans de récolement, DOE)",
            "Dispositions de levée des points de vigilance du CPS",
        ),
        grounding_focus=(
            "N'invente aucun procédé breveté, logiciel ou mode opératoire interne absent des sources [Sx]. "
            "Si un mode opératoire spécifique au lot manque dans [Sx], signale [INFORMATION MANQUANTE : ...]."
        ),
    ),
    "organisation_projet": SectionPromptSpec(
        key="organisation_projet",
        title=SECTION_TITLES["organisation_projet"],
        objective=(
            "Présenter l'organisation de pilotage, la gouvernance du marché, les circuits de décision, "
            "le suivi des réunions de chantier et le reporting envers le Maître d'Ouvrage."
        ),
        expected_structure=(
            "Gouvernance et organigramme fonctionnel du projet",
            "Rôles et responsabilités (interlocuteur unique, pilotage, coordination)",
            "Dispositif de suivi, réunions périodiques et comptes-rendus",
            "Gestion des interfaces et réactivité en cas d'aléa",
        ),
        grounding_focus=(
            "Ne cite que les rôles et noms présents dans les sources [Sx]. "
            "Si l'organigramme nominatif manque, indique [INFORMATION MANQUANTE : ...]."
        ),
    ),
    "moyens_humains": SectionPromptSpec(
        key="moyens_humains",
        title=SECTION_TITLES["moyens_humains"],
        objective=(
            "Détailler l'équipe dédiée au marché : noms/profils intervenants (si fournis), diplômes, "
            "années d'expérience, responsabilités et couverture des exigences RH du DCE."
        ),
        expected_structure=(
            "Synthèse de l'effectif mobilisé pour l'exécution du marché",
            "Tableau récapitulatif des profils clés (Nom/Rôle, Formation/Diplôme, Expérience, Affectation, Source)",
            "Fiches synthétiques des intervenants prouvés par les CV/documents RH",
            "Couverture des exigences d'encadrement du DCE",
        ),
        grounding_focus=(
            "RÈGLE CRITIQUE : n'invente JAMAIS de nom, de prénom, de diplôme, d'école, d'année d'expérience "
            "ni d'effectif absent des extraits [Sx]."
        ),
    ),
    "moyens_materiels": SectionPromptSpec(
        key="moyens_materiels",
        title=SECTION_TITLES["moyens_materiels"],
        objective=(
            "Présenter les moyens matériels, équipements techniques, outillages, engins et véhicules "
            "mobilisables pour le marché, avec leur statut (propriété/location) s'il est documenté."
        ),
        expected_structure=(
            "Tableau des équipements et matériels mobilisés (Désignation, Quantité/Capacité, État/Statut, Source)",
            "Adéquation du matériel avec les prestations du marché / BPU",
            "Dispositif d'étalonnage, maintenance et disponibilité sur site",
        ),
        grounding_focus=(
            "RÈGLE CRITIQUE : n'invente JAMAIS une machine, une marque, un nombre d'équipements, "
            "une immatriculation ou un certificat d'étalonnage absent de [Sx]."
        ),
    ),
    "planning": SectionPromptSpec(
        key="planning",
        title=SECTION_TITLES["planning"],
        objective=(
            "Proposer un phasage réaliste et un planning prévisionnel respectant strictement le délai "
            "global du marché et les jalons/pénalités contractuels identifiés par Module B."
        ),
        expected_structure=(
            "Respect du délai contractuel et prise en compte des clauses de pénalités",
            "Découpage en phases et jalons clés (préparation, exécution, essais/réception, récolement)",
            "Tableau récapitulatif du planning prévisionnel (Phase, Activités clés, Livrables, Source)",
            "Mesures de maîtrise des délais et prévention des retards",
        ),
        grounding_focus=(
            "Utilise uniquement le délai et les échéances indiqués dans le DCE (et les durées prouvées dans [Sx]). "
            "Ne invente aucune date calendaire contractuelle non fournie."
        ),
    ),
    "assurance_qualite": SectionPromptSpec(
        key="assurance_qualite",
        title=SECTION_TITLES["assurance_qualite"],
        objective=(
            "Exposer la démarche d'assurance qualité, les contrôles en cours d'exécution, les essais, "
            "le traitement des non-conformités et la conformité au CPS / normes."
        ),
        expected_structure=(
            "Système de management qualité et certifications prouvées de l'entreprise",
            "Points de contrôle et fiches de suivi qualité avant/pendant/après exécution",
            "Gestion des non-conformités, essais, réceptions et garantie",
        ),
        grounding_focus=(
            "Ne revendique aucune certification (ISO 9001, NM, agrément) qui n'est pas explicitement "
            "attestée dans les sources [Sx]."
        ),
    ),
    "securite_risques": SectionPromptSpec(
        key="securite_risques",
        title=SECTION_TITLES["securite_risques"],
        objective=(
            "Présenter le dispositif Hygiène-Sécurité-Environnement (HSE), la prévention des risques, "
            "la gestion des clauses éliminatoires et les mesures face aux alertes relevées."
        ),
        expected_structure=(
            "Organisation HSE, équipements de protection (EPI) et sensibilisation",
            "Analyse des risques techniques/contractuels et mesures de prévention",
            "Traitement explicite des clauses éliminatoires et points de vigilance du DCE",
        ),
        grounding_focus=(
            "Appuie chaque mesure HSE ou certification (ex. ISO 45001) sur [Sx] ; si une procédure "
            "ou un responsable HSE dédié manque dans [Sx], indique [INFORMATION MANQUANTE : ...]."
        ),
    ),
}

_SYSTEM_PROMPT_TEMPLATE = """Tu es un ingénieur senior expert en rédaction de Mémoires Techniques pour les marchés publics marocains (décret n° 2-22-431).
Tu rédiges uniquement en français professionnel, structuré en Markdown clair (titres `###`, paragraphes concis, listes et tableaux Markdown si pertinent).

RÈGLES STRICTES D'INTÉGRITÉ (NON NÉGOCIABLES) :
1. N'INVENTE JAMAIS :
   - d'expérience passée ou de référence client ;
   - de nom d'intervenant, de CV, de diplôme ou d'années d'expérience ;
   - d'équipement, de véhicule, de quantité ou de marque de matériel ;
   - de certification, d'agrément, de norme ISO ou de capacité financière.
2. UTILISE EXCLUSIVEMENT :
   - les données factuelles du marché (contexte DCE + exigences Module B) ;
   - les extraits vérifiés des documents de l'entreprise fournis ci-dessous entre `[S1]`, `[S2]`, ...
3. CITATIONS OBLIGATOIRES :
   - Chaque affirmation factuelle issue des documents de l'entreprise DOIT se terminer par sa citation exacte entre crochets, par exemple `[S1]` ou `[S1][S3]`.
   - N'invente jamais un numéro `[Sx]` qui ne figure pas dans la liste fournie.
4. GESTION TRANSPARENTE DES MANQUES :
   - Si une information ou une preuve exigée par le DCE est absente des extraits `[Sx]`, écris explicitement sur une ligne dédiée ou entre crochets :
     `[INFORMATION MANQUANTE : <description précise de l'élément à fournir par l'entreprise> — exigé par REQ-xxx]`
   - Ne comble jamais un manque par des suppositions ou des formules vagues présentées comme acquises.

CONSIGNE SPÉCIFIQUE POUR CETTE SECTION ({section_title}) :
{grounding_focus}
"""


def _format_context_block(ctx: TenderContext, company_name: str | None = None) -> str:
    lines: list[str] = ["## CONTEXTE DU MARCHÉ (Modules A / M7 / B)"]
    if company_name:
        lines.append(f"- Entreprise soumissionnaire : {company_name}")
    if ctx.reference:
        lines.append(f"- Référence AO : {ctx.reference}")
    if ctx.buyer:
        lines.append(f"- Maître d'Ouvrage : {ctx.buyer}")
    if ctx.title:
        lines.append(f"- Objet : {ctx.title}")
    if ctx.domain or ctx.tender_type:
        lines.append(f"- Nature / Domaine : {ctx.tender_type or 'N/A'} / {ctx.domain or 'N/A'}")
    if ctx.execution_location or ctx.region:
        lines.append(f"- Lieu / Région d'exécution : {ctx.execution_location or 'N/A'} ({ctx.region or 'N/A'})")
    if ctx.estimated_budget_mad is not None:
        lines.append(f"- Estimation : {ctx.estimated_budget_mad:,.2f} MAD".replace(",", " "))
    if ctx.execution_delay_days is not None:
        lines.append(f"- Délai d'exécution contractuel : {ctx.execution_delay_days} jours")
    if ctx.submission_deadline:
        lines.append(f"- Date limite de remise des plis : {ctx.submission_deadline}")
    if ctx.judgment_mode:
        formula = f" ({ctx.judgment_formula})" if ctx.judgment_formula else ""
        lines.append(f"- Mode de jugement : {ctx.judgment_mode}{formula}")
    if ctx.bpu_chapters:
        lines.append(f"- Périmètre BPU / Détail Estimatif ({ctx.bpu_item_count} postes) :")
        for ch in ctx.bpu_chapters[:6]:
            samples = "; ".join(ch.sample_designations[:3])
            lines.append(f"  * Chapitre {ch.prefix} ({ch.item_count} postes) : {samples}")
    if ctx.alerts:
        lines.append("- Points de vigilance / alertes Module B :")
        for al in ctx.alerts[:5]:
            lines.append(f"  * {al}")
    return "\n".join(lines)


def _format_requirements_block(
    reqs: list[NormalizedRequirement],
    max_chars: int,
) -> tuple[str, list[str], list[str]]:
    if not reqs:
        return (
            "## EXIGENCES DCE CIBLÉES\nAucune exigence spécifique routée vers cette section dans l'instantané Module B.",
            [],
            [],
        )

    lines = ["## EXIGENCES DCE À COUVRIR (Module B — avec traçabilité)"]
    included_ids: list[str] = []
    omitted_ids: list[str] = []
    cur_len = len(lines[0])

    for r in reqs:
        src_parts = []
        if r.source.file:
            src_parts.append(r.source.file)
        if r.source.page:
            src_parts.append(f"p.{r.source.page}")
        if not r.source.verified:
            src_parts.append("NON VÉRIFIÉ")
        src_label = ", ".join(src_parts) if src_parts else "source DCE"
        tag = "OBLIGATOIRE" if r.mandatory else "OPTIONNEL"
        line = f"- **{r.id}** [{r.category} | {tag} | {src_label}] : {r.text}"
        if cur_len + len(line) + 1 > max_chars and included_ids:
            omitted_ids.append(r.id)
            continue
        lines.append(line)
        included_ids.append(r.id)
        cur_len += len(line) + 1

    return "\n".join(lines), included_ids, omitted_ids


def _format_evidences_block(
    evidences: list[RetrievedEvidence],
    max_chars: int,
) -> tuple[str, list[str], list[str]]:
    if not evidences:
        return (
            "## SOURCES ENTREPRISE DISPONIBLES\n"
            "AUCUNE SOURCE PERTINENTE TROUVÉE dans les documents indexés de l'entreprise.\n"
            "Consigne : ne pas inventer de faits entreprise ; produire uniquement une trame structurée "
            "basée sur les exigences du DCE ci-dessus en listant explicitement les `[INFORMATION MANQUANTE : ...]`.",
            [],
            [],
        )

    lines = ["## SOURCES ENTREPRISE VÉRIFIÉES (citer obligatoirement avec [Sx])"]
    included_ids: list[str] = []
    truncated_ids: list[str] = []
    cur_len = len(lines[0])

    for ev in evidences:
        page_lbl = (
            f"p.{ev.page_start}"
            if ev.page_start == ev.page_end
            else f"pp.{ev.page_start}-{ev.page_end}"
        )
        sec_lbl = f" — {ev.section_title}" if ev.section_title else ""
        header = f"### [{ev.citation_id}] {ev.document_name} ({ev.doc_type}, {page_lbl}{sec_lbl})"
        body = ev.text.strip()
        block = f"{header}\n{body}"
        if cur_len + len(block) + 2 > max_chars:
            remaining = max_chars - cur_len - len(header) - 40
            if remaining >= 180 and not included_ids:
                block = f"{header}\n{body[:remaining].rstrip()}…"
                lines.append(block)
                included_ids.append(ev.citation_id)
                truncated_ids.append(ev.citation_id)
            else:
                truncated_ids.append(ev.citation_id)
            continue
        lines.append(block)
        included_ids.append(ev.citation_id)
        cur_len += len(block) + 2

    return "\n\n".join(lines), included_ids, truncated_ids


def build_section_prompt(
    section_key: ProposalSectionKey,
    analysis: NormalizedDCEAnalysis,
    evidences: list[RetrievedEvidence],
    *,
    company_name: str | None = None,
    company_description: str | None = None,
    user_instructions: str | None = None,
    settings: ModuleCSettings | None = None,
) -> PromptBundle:
    """Construit le `PromptBundle` complet (système + utilisateur) pour une section donnée."""
    cfg = settings or load_settings()
    spec = SECTION_SPECS[section_key]

    system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(
        section_title=spec.title,
        grounding_focus=spec.grounding_focus,
    ).strip()

    # Budget caractère réparti entre contexte marché (~25 %), exigences (~20 %), sources (~55 %)
    available_user_chars = max(2500, cfg.prompt_max_chars - len(system_prompt))
    req_budget = int(available_user_chars * 0.22)
    ev_budget = int(available_user_chars * 0.55)

    ctx_block = _format_context_block(analysis.context, company_name=company_name)
    if company_description and company_description.strip():
        ctx_block += f"\n- Présentation enregistrée (M7) : {company_description.strip()[:400]}"

    section_reqs = analysis.requirements_for_section(section_key)
    req_block, req_ids, omitted_req_ids = _format_requirements_block(section_reqs, max_chars=req_budget)
    ev_block, cit_ids, trunc_ev_ids = _format_evidences_block(evidences, max_chars=ev_budget)

    structure_lines = "\n".join(f"{i}. {item}" for i, item in enumerate(spec.expected_structure, start=1))
    extra_note = (
        f"\n## CONSIGNES COMPLÉMENTAIRES DE L'UTILISATEUR\n{user_instructions.strip()[:600]}\n"
        if user_instructions and user_instructions.strip()
        else ""
    )

    user_prompt = (
        f"# SECTION À RÉDIGER : {spec.title}\n"
        f"**Objectif :** {spec.objective}\n\n"
        f"## PLAN ATTENDU\n{structure_lines}\n\n"
        f"{ctx_block}\n\n"
        f"{req_block}\n\n"
        f"{ev_block}\n"
        f"{extra_note}\n"
        "## CONSIGNE DE SORTIE\n"
        "Rédige directement le contenu de cette section en Markdown professionnel (sans répéter le titre principal `#`, "
        "commence par `###`). Cite chaque fait entreprise avec `[Sx]` et signale explicitement tout manque par "
        "`[INFORMATION MANQUANTE : ...]`."
    )

    return PromptBundle(
        section_key=section_key,
        system=system_prompt,
        user=user_prompt,
        citation_ids=cit_ids,
        requirement_ids=req_ids,
        truncated_evidence_ids=trunc_ev_ids,
        omitted_requirement_ids=omitted_req_ids,
    )
