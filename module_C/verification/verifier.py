"""Contrôle qualité et vérification anti-hallucination (C.6).

Vérifie de façon transparente et déterministe (avec audit LLM sémantique optionnel) :
1. Couverture des exigences DCE extraites par Module B (couvertes / partielles / non couvertes).
2. Cohérence entre les contraintes du marché (délai, budget, caution, mode de jugement) et le texte.
3. Appui documentaire : traçabilité des citations `[Sx]` et regroupement des sources justificatives.
4. Informations manquantes (`[INFORMATION MANQUANTE : ...]`).
5. Affirmations non supportées et hallucinations potentielles :
   - citations `[Sx]` inexistantes ;
   - certifications/normes (ISO, NM, QUALIBAT, agrément) absentes des sources ;
   - chiffres financiers/expérience/équipements (MAD, %, ans, quantités) non présents dans les sources/DCE ;
   - cellules numériques dans des tableaux de ressources non justifiées par les sources ;
   - incohérences temporelles (ex. délai différent du CPS).
6. Avertissements nécessitant une validation humaine (dont alertes et champs `verified=False` de Module B).
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from typing import Iterable, Sequence

from module_C.generation.generator import extract_citations, extract_missing_info
from module_C.generation.llm import LLMClient
from module_C.schemas import (
    GeneratedSection,
    MissingInfoItem,
    NormalizedDCEAnalysis,
    NormalizedRequirement,
    ProposalSectionKey,
    RequirementCoverageItem,
    SourceCitation,
    SupportingSourceSummary,
    TenderContext,
    UnsupportedClaim,
    VerificationReport,
    VerificationWarning,
)

_MISSING_BLOCK_RE = re.compile(r"\[INFORMATION\s+MANQUANTE\s*:[^\]]+\]", re.IGNORECASE)
_CITATION_TAG_RE = re.compile(r"\[S\d+\]")
_TOKEN_RE = re.compile(r"[a-z0-9]{4,}")

_FR_STOPWORDS = frozenset(
    {
        "pour", "avec", "dans", "sans", "sous", "cette", "etre", "avoir", "faire",
        "projet", "travaux", "marche", "entreprise", "document", "piece", "present",
        "exige", "obligatoire", "offre", "technique", "section", "conforme", "conformement",
        "mise", "place", "suivi", "gestion", "selon", "toute", "toutes", "tous", "autres",
        "note", "indiquant", "moyens", "liste", "proposee", "proposes",
    }
)

# Extracteurs d'entités sensibles à ancrer obligatoirement dans les sources/DCE
_CERT_CLAIM_RE = re.compile(
    r"\b(?:ISO\s*\d{4,5}(?:[:\-]\d{4})?|OHSAS\s*18001|NM\s*\d{2}\.\d\.\d{3}|"
    r"QUALIBAT|CEFRI|LEED|HQE)\b",
    re.IGNORECASE,
)
_EXPERIENCE_CLAIM_RE = re.compile(
    r"\b(\d{1,2})\s+ans?\s+d['’]exp[ée]rience\b",
    re.IGNORECASE,
)
_AMOUNT_CLAIM_RE = re.compile(
    r"\b(\d[\d\s.,]{1,18})\s*(?:MAD|DH|DHS|dirhams?)\b",
    re.IGNORECASE,
)
_EQUIP_QTY_CLAIM_RE = re.compile(
    r"\b(\d{1,4})\s+(postes?|pompes?|camions?|engins?|grues?|v[ée]hicules?|utilitaires?|"
    r"analyseurs?|cintreuses?|sertisseuses?|ing[ée]nieurs?|techniciens?|conducteurs?|"
    r"chefs?\s+de\s+projet|ouvriers?)\b",
    re.IGNORECASE,
)
_DELAY_DAYS_RE = re.compile(r"\b(\d{1,4})\s+jours?\b", re.IGNORECASE)
_DELAY_MONTHS_RE = re.compile(r"\b(\d{1,3})\s+mois\b", re.IGNORECASE)
_TABLE_ROW_RE = re.compile(r"^\|(.+)\|$")


def _strip_accents_lower(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _norm_tokens(text: str) -> set[str]:
    cleaned = _strip_accents_lower(text)
    return {t for t in _TOKEN_RE.findall(cleaned) if t not in _FR_STOPWORDS}


def _compact_digits(text: str) -> str:
    """Compacte uniquement les séparateurs de milliers entre chiffres, sans fusionner les lignes."""
    return re.sub(r"(?<=\d)[ \t\u00a0]+(?=\d)", "", text or "").replace(",", ".")


def _build_grounding_corpus(
    section: GeneratedSection,
    analysis: NormalizedDCEAnalysis,
    company_name: str | None = None,
) -> tuple[str, str]:
    """Construit `(texte_sources_entreprise, texte_sources_plus_dce)` en minuscules sans accents."""
    src_parts = [s.text or s.excerpt for s in section.available_sources]
    company_pool = "\n".join(p for p in src_parts if p)

    ctx = analysis.context
    dce_parts = [
        company_name or "",
        ctx.reference or "",
        ctx.buyer or "",
        ctx.title or "",
        ctx.domain or "",
        ctx.region or "",
        ctx.execution_location or "",
        str(ctx.estimated_budget_mad or ""),
        f"{ctx.estimated_budget_mad:.2f}" if ctx.estimated_budget_mad is not None else "",
        str(ctx.provisional_deposit_mad or ""),
        f"{ctx.provisional_deposit_mad:.2f}" if ctx.provisional_deposit_mad is not None else "",
        str(ctx.execution_delay_days or ""),
        ctx.submission_deadline or "",
        f"{ctx.bpu_item_count} postes" if ctx.bpu_item_count else "",
        *[f"{ch.item_count} postes" for ch in ctx.bpu_chapters],
        *[r.text for r in analysis.requirements],
        *[r.source.excerpt or "" for r in analysis.requirements],
        *[d for ch in ctx.bpu_chapters for d in ch.sample_designations],
    ]
    dce_pool = "\n".join(p for p in dce_parts if p)
    full_pool = company_pool + "\n" + dce_pool
    return _strip_accents_lower(company_pool), _strip_accents_lower(full_pool), _strip_accents_lower(dce_pool)


def _extract_non_missing_body(markdown_text: str) -> str:
    """Retire les blocs `[INFORMATION MANQUANTE : ...]` et les bannières d'avertissement squelette."""
    cleaned = _MISSING_BLOCK_RE.sub(" ", markdown_text or "")
    lines = [
        ln
        for ln in cleaned.splitlines()
        if not ln.strip().startswith("> **Avertissement**")
    ]
    return "\n".join(lines)


def _number_appears_in_pool(num_str: str, pool_compact: str) -> bool:
    """Vérifie si un nombre (entier ou décimal, avec séparateurs) figure dans le corpus d'ancrage."""
    norm = re.sub(r"[\s\u00a0]", "", num_str).replace(",", ".")
    if not norm:
        return True
    # Normalise les zéros finaux décimaux (.40 -> .4, .00 -> entier)
    variants = {norm}
    if "." in norm:
        trimmed = norm.rstrip("0").rstrip(".")
        if trimmed:
            variants.add(trimmed)
    # Vérifie correspondance sur frontière non numérique
    for v in variants:
        if re.search(rf"(?<!\d){re.escape(v)}(?!\d)", pool_compact):
            return True
    return False


def _audit_section_claims(
    section: GeneratedSection,
    analysis: NormalizedDCEAnalysis,
    *,
    company_name: str | None = None,
) -> list[UnsupportedClaim]:
    """Détecte les citations invalides, entités non sourcées, quantités inventées et conflits DCE."""
    claims: list[UnsupportedClaim] = []
    seen_keys: set[tuple[str, str]] = set()

    def _add(
        claim_type: str,
        severity: str,
        claim_text: str,
        reason: str,
    ) -> None:
        key = (claim_type, claim_text.strip().lower())
        if key in seen_keys:
            return
        seen_keys.add(key)
        claims.append(
            UnsupportedClaim(
                section_key=section.section_key,
                claim_type=claim_type,  # type: ignore[arg-type]
                severity=severity,  # type: ignore[arg-type]
                claim_text=claim_text[:220],
                reason=reason,
            )
        )

    # 1. Citations [Sx] inexistantes
    available_ids = {s.citation_id for s in section.available_sources}
    _, invalid_cits = extract_citations(section.content_markdown, available_ids)
    for bad_id in invalid_cits:
        _add(
            "invalid_citation",
            "high",
            f"[{bad_id}]",
            f"Citation [{bad_id}] absente des sources récupérées pour cette section.",
        )

    # Si c'est uniquement un squelette sans sources, il n'y a pas de faits entreprise générés à auditer
    if section.status == "skeleton_no_evidence":
        return claims

    body = _extract_non_missing_body(section.content_markdown)
    if not body.strip():
        return claims

    company_pool, full_pool, dce_pool = _build_grounding_corpus(section, analysis, company_name=company_name)
    full_compact = _compact_digits(full_pool)
    company_compact = _compact_digits(company_pool)
    dce_compact = _compact_digits(dce_pool)

    # 2. Certifications / normes revendiquées
    for m in _CERT_CLAIM_RE.finditer(body):
        cert_raw = re.sub(r"\s+", " ", m.group(0)).strip()
        cert_norm = _strip_accents_lower(cert_raw).replace(" ", "")
        pool_no_space = full_pool.replace(" ", "")
        if cert_norm not in pool_no_space:
            _add(
                "ungrounded_certification",
                "high",
                cert_raw,
                f"La norme/certification « {cert_raw} » ne figure dans aucune source entreprise ni exigence DCE.",
            )

    # 3. Années d'expérience ("12 ans d'expérience")
    for m in _EXPERIENCE_CLAIM_RE.finditer(body):
        years_val = m.group(1)
        if not _number_appears_in_pool(years_val, company_compact):
            _add(
                "ungrounded_number",
                "high",
                m.group(0),
                f"Durée d'expérience « {m.group(0)} » absente des documents entreprise indexés.",
            )

    # 4. Montants financiers en MAD/DH
    for m in _AMOUNT_CLAIM_RE.finditer(body):
        raw_num = m.group(1)
        if not _number_appears_in_pool(raw_num, full_compact):
            _add(
                "ungrounded_number",
                "high",
                m.group(0),
                f"Montant « {m.group(0)} » introuvable dans les sources entreprise et les données DCE.",
            )

    # 5. Quantités explicites d'équipements ou d'effectifs ("50 camions", "10 grues")
    for m in _EQUIP_QTY_CLAIM_RE.finditer(body):
        qty, noun = m.group(1), m.group(2)
        noun_stem = _strip_accents_lower(noun).rstrip("s")
        # Les "postes" peuvent désigner les postes du BPU issus du DCE (ex. "214 postes", "34 postes")
        target_pool = full_pool if noun_stem == "poste" else company_pool
        # Vérifie que le mot ET la quantité figurent près l'un de l'autre dans le pool approprié
        if noun_stem not in target_pool:
            _add(
                "ungrounded_number",
                "high",
                m.group(0),
                f"Ressource/effectif « {m.group(0)} » introuvable dans les sources entreprise.",
            )
        elif not re.search(rf"(?<!\d){re.escape(qty)}(?!\d).{{0,45}}{re.escape(noun_stem)}", target_pool):
            _add(
                "ungrounded_number",
                "medium",
                m.group(0),
                f"La quantité « {qty} » associée à « {noun} » n'apparaît pas avec cet objet dans les sources entreprise.",
            )

    # 6. Audit spécifique des lignes de tableaux Markdown (attrape ex. "| Cintreuses hydrauliques | 1 |"
    #    lorsque la source mentionne "cintreuses hydrauliques" sans quantité)
    for line in body.splitlines():
        s = line.strip()
        if not _TABLE_ROW_RE.match(s):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2:
            continue
        # Ignore la ligne séparatrice "| --- | --- |" et la ligne d'en-tête
        if all(set(c.replace("-", "").replace(":", "").strip()) == set() for c in cells):
            continue
        if any(h in _strip_accents_lower(cells[0]) for h in ("designation", "equipement", "nom", "phase", "profil")):
            continue

        row_label_tokens = _norm_tokens(cells[0])
        if not row_label_tokens:
            continue
        # Cherche des cellules purement numériques dans les colonnes suivantes (ex. Quantité = 1)
        for cell in cells[1:]:
            num_match = re.fullmatch(r"(\d+(?:[.,]\d+)?)", cell)
            if not num_match:
                continue
            num_val = num_match.group(1)
            # Vérifie s'il existe dans company_pool un extrait contenant à la fois le nombre ET un mot-clé de la ligne
            matched_in_source = False
            for src in section.available_sources:
                src_text = _strip_accents_lower(src.text or src.excerpt)
                if any(tok in src_text for tok in row_label_tokens):
                    for tok in row_label_tokens:
                        if tok in src_text:
                            # Fenêtre locale autour du mot-clé
                            for occ in re.finditer(re.escape(tok), src_text):
                                window = src_text[max(0, occ.start() - 40) : occ.end() + 40]
                                if re.search(rf"(?<!\d){re.escape(num_val)}(?!\d)", window):
                                    matched_in_source = True
                                    break
                        if matched_in_source:
                            break
                if matched_in_source:
                    break
            if not matched_in_source:
                _add(
                    "ungrounded_table_quantity",
                    "medium",
                    f"{cells[0]} -> {num_val}",
                    f"Quantité/valeur « {num_val} » dans le tableau pour « {cells[0]} » non confirmée dans les sources.",
                )

    # 7. Cohérence du délai d'exécution avec le DCE (Module B)
    ctx_delay = analysis.context.execution_delay_days
    if section.section_key == "planning" and ctx_delay is not None:
        for m in _DELAY_DAYS_RE.finditer(body):
            d_val = int(m.group(1))
            if d_val >= 30 and abs(d_val - ctx_delay) > 5:
                # Tolère les sous-jalons (ex. 15 jours de récolement), signale si grand écart avec délai global
                if not re.search(
                    r"\b(?:recollement|plans?|etapes?|phases?|jalons?|retards?)\b",
                    _strip_accents_lower(body[max(0, m.start() - 50) : m.end() + 30]),
                ):
                    _add(
                        "consistency_conflict",
                        "high",
                        m.group(0),
                        f"Délai « {m.group(0)} » incohérent avec le délai global du DCE ({ctx_delay} jours).",
                    )
        for m in _DELAY_MONTHS_RE.finditer(body):
            months_days = int(m.group(1)) * 30
            if int(m.group(1)) >= 3 and abs(months_days - ctx_delay) > 35:
                if "global" in _strip_accents_lower(body[max(0, m.start() - 60) : m.end() + 20]):
                    _add(
                        "consistency_conflict",
                        "high",
                        m.group(0),
                        f"Délai global « {m.group(0)} » (~{months_days} j) incohérent avec le DCE ({ctx_delay} jours).",
                    )

    # 8. Phrases factuelles sans aucune citation lorsque des sources étaient disponibles
    if section.available_sources:
        sentences = re.split(r"(?<=[.!?])\s+", body)
        for sent in sentences:
            s_clean = sent.strip()
            if len(s_clean) < 40 or s_clean.startswith("#") or s_clean.startswith("|"):
                continue
            has_citation = bool(_CITATION_TAG_RE.search(s_clean))
            has_sensitive_fact = bool(
                _CERT_CLAIM_RE.search(s_clean)
                or _AMOUNT_CLAIM_RE.search(s_clean)
                or _EXPERIENCE_CLAIM_RE.search(s_clean)
            )
            if has_sensitive_fact and not has_citation:
                # Les montants issus directement du DCE (ex. estimation budgétaire) n'ont pas de tag [Sx]
                only_dce_amounts = (
                    not _CERT_CLAIM_RE.search(s_clean)
                    and not _EXPERIENCE_CLAIM_RE.search(s_clean)
                    and all(
                        _number_appears_in_pool(am.group(1), dce_compact)
                        for am in _AMOUNT_CLAIM_RE.finditer(s_clean)
                    )
                )
                if only_dce_amounts:
                    continue
                _add(
                    "unverified_statement",
                    "medium",
                    s_clean,
                    "Affirmation chiffrée ou normative sans citation `[Sx]` explicite.",
                )

    return claims


def _evaluate_requirement_coverage(
    req: NormalizedRequirement,
    sections: dict[ProposalSectionKey, GeneratedSection],
) -> RequirementCoverageItem:
    """Évalue si une exigence Module B est couverte, partiellement couverte ou non couverte."""
    src_file = req.source.file
    src_page = req.source.page

    # Sections pertinentes pour cette exigence (cibles routées, ou toutes les sections fournies)
    candidate_keys = [k for k in req.target_sections if k in sections]
    if not candidate_keys:
        candidate_keys = list(sections.keys())

    if not candidate_keys:
        return RequirementCoverageItem(
            requirement_id=req.id,
            category=req.category,
            text=req.text,
            mandatory=req.mandatory,
            status="uncovered",
            source_file=src_file,
            source_page=src_page,
            dce_verified=req.source.verified,
            reason="Aucune section correspondante générée pour cette exigence.",
        )

    req_tokens = _norm_tokens(req.text)
    matched_sections: list[ProposalSectionKey] = []
    supporting_citations: list[str] = []
    best_overlap = 0.0
    has_missing_marker = False
    has_valid_citation = False
    only_skeleton = True

    for key in candidate_keys:
        sec = sections[key]
        if sec.status != "skeleton_no_evidence":
            only_skeleton = False

        # Vérifie si un bloc [INFORMATION MANQUANTE] vise explicitement cette exigence
        for mi in sec.missing_info:
            if req.id in mi.requirement_ids:
                has_missing_marker = True

        body = _extract_non_missing_body(sec.content_markdown)
        body_tokens = _norm_tokens(body)
        if req_tokens:
            overlap = len(req_tokens & body_tokens) / len(req_tokens)
        else:
            overlap = 1.0 if body.strip() else 0.0

        explicitly_addressed = req.id in sec.requirements_addressed
        if overlap >= 0.25 or explicitly_addressed:
            matched_sections.append(key)
            best_overlap = max(best_overlap, overlap)
            if sec.cited_source_ids:
                has_valid_citation = True
                for cid in sec.cited_source_ids:
                    if cid not in supporting_citations:
                        supporting_citations.append(cid)

    # Décision conservative et explicable :
    if only_skeleton or (not matched_sections and best_overlap < 0.20):
        status = "uncovered"
        reason = (
            "Aucune section générée avec preuves entreprise ne couvre cette exigence."
            if only_skeleton
            else "Les mots-clés et obligations de cette exigence n'apparaissent pas dans les sections générées."
        )
    elif has_missing_marker or not has_valid_citation or best_overlap < 0.40 or not req.source.verified:
        status = "partial"
        reasons: list[str] = []
        if has_missing_marker:
            reasons.append("information manquante signalée")
        if not has_valid_citation:
            reasons.append("aucune citation source [Sx]")
        if best_overlap < 0.40:
            reasons.append(f"couverture partielle ({int(best_overlap * 100)} % des termes clés)")
        if not req.source.verified:
            reasons.append("extraction Module B non vérifiée dans la page DCE")
        reason = "Couverture partielle : " + ", ".join(reasons) + "."
    else:
        status = "covered"
        reason = (
            f"Couverte dans {', '.join(matched_sections)} avec appui sur {', '.join(supporting_citations)}."
        )

    return RequirementCoverageItem(
        requirement_id=req.id,
        category=req.category,
        text=req.text,
        mandatory=req.mandatory,
        status=status,  # type: ignore[arg-type]
        matched_sections=matched_sections,
        supporting_citations=supporting_citations,
        source_file=src_file,
        source_page=src_page,
        dce_verified=req.source.verified,
        reason=reason,
    )


def _aggregate_supporting_sources(
    sections: Iterable[GeneratedSection],
) -> list[SupportingSourceSummary]:
    by_doc: dict[tuple[str, str], dict] = {}
    for sec in sections:
        cited_set = set(sec.cited_source_ids)
        for src in sec.available_sources:
            if src.citation_id not in cited_set:
                continue
            key = (src.document_name, src.doc_type)
            entry = by_doc.setdefault(
                key,
                {
                    "document_name": src.document_name,
                    "doc_type": src.doc_type,
                    "pages": set(),
                    "citation_ids": [],
                    "sections": [],
                },
            )
            for p in range(src.page_start, src.page_end + 1):
                entry["pages"].add(p)
            tag = f"{sec.section_key}:{src.citation_id}"
            if tag not in entry["citation_ids"]:
                entry["citation_ids"].append(tag)
            if sec.section_key not in entry["sections"]:
                entry["sections"].append(sec.section_key)

    return [
        SupportingSourceSummary(
            document_name=v["document_name"],
            doc_type=v["doc_type"],
            pages=sorted(v["pages"]),
            citation_ids=v["citation_ids"],
            sections_used_in=v["sections"],
        )
        for v in by_doc.values()
    ]


def _run_llm_entailment_check(
    section: GeneratedSection,
    llm: LLMClient,
) -> list[UnsupportedClaim]:
    """Vérification sémantique optionnelle par LLM (JSON strict, temperature=0)."""
    if section.status == "skeleton_no_evidence" or not section.available_sources:
        return []

    sources_block = "\n\n".join(
        f"[{s.citation_id}] {s.document_name} (p.{s.page_start}) : {s.text[:700]}"
        for s in section.available_sources[:8]
    )
    body = _extract_non_missing_body(section.content_markdown)[:3500]
    system = (
        "Tu es un auditeur strict de conformité documentaire. "
        "Compare le texte rédigé aux sources [Sx]. Réponds UNIQUEMENT en JSON valide : "
        '{"unsupported": [{"claim": "...", "reason": "..."}]}. '
        "Si tout est supporté par les sources ou relève de la formulation générale, retourne {\"unsupported\": []}."
    )
    user = f"## SOURCES\n{sources_block}\n\n## TEXTE À AUDITER\n{body}"

    try:
        resp = llm.generate(system, user, temperature=0.0, max_tokens=600, json_mode=True)
        raw = re.sub(r"^```(?:json)?|```$", "", resp.content.strip(), flags=re.M).strip()
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end < 0:
            return []
        data = json.loads(raw[start : end + 1])
        items = data.get("unsupported") or []
        out: list[UnsupportedClaim] = []
        for item in items:
            if isinstance(item, dict) and item.get("claim"):
                out.append(
                    UnsupportedClaim(
                        section_key=section.section_key,
                        claim_type="unverified_statement",
                        severity="medium",
                        claim_text=str(item["claim"])[:220],
                        reason=f"[Audit LLM] {str(item.get('reason') or 'Affirmation non étayée par les sources.')}",
                    )
                )
        return out
    except Exception:  # noqa: BLE001 - l'audit déterministe reste souverain si le LLM échoue
        return []


def verify_proposal(
    analysis: NormalizedDCEAnalysis,
    sections: dict[ProposalSectionKey, GeneratedSection] | Sequence[GeneratedSection],
    *,
    section_key: ProposalSectionKey | None = None,
    company_name: str | None = None,
    llm: LLMClient | None = None,
    use_llm: bool = False,
) -> VerificationReport:
    """Exécute le contrôle qualité complet (C.6) sur une section ou tout le mémoire technique."""
    sec_map: dict[ProposalSectionKey, GeneratedSection] = (
        dict(sections)
        if isinstance(sections, dict)
        else {s.section_key: s for s in sections}
    )
    if section_key is not None:
        target_map = {section_key: sec_map[section_key]} if section_key in sec_map else {}
        target_reqs = analysis.requirements_for_section(section_key)
    else:
        target_map = sec_map
        target_reqs = list(analysis.requirements)

    # 1. Couverture des exigences DCE
    covered: list[RequirementCoverageItem] = []
    partial: list[RequirementCoverageItem] = []
    uncovered: list[RequirementCoverageItem] = []
    for req in target_reqs:
        item = _evaluate_requirement_coverage(req, target_map)
        if item.status == "covered":
            covered.append(item)
        elif item.status == "partial":
            partial.append(item)
        else:
            uncovered.append(item)

    if target_reqs:
        coverage_score = round(
            100.0 * (len(covered) + 0.5 * len(partial)) / len(target_reqs),
            2,
        )
    else:
        coverage_score = 100.0

    # 2. Audit des affirmations non sourcées / hallucinations
    unsupported_claims: list[UnsupportedClaim] = []
    llm_actually_used = False
    for sec in target_map.values():
        unsupported_claims.extend(
            _audit_section_claims(sec, analysis, company_name=company_name)
        )
        if use_llm and llm is not None and sec.status != "skeleton_no_evidence" and sec.available_sources:
            llm_actually_used = True
            unsupported_claims.extend(_run_llm_entailment_check(sec, llm))

    # 3. Agrégation des informations manquantes
    all_missing: list[MissingInfoItem] = []
    seen_missing: set[str] = set()
    for sec in target_map.values():
        items = sec.missing_info or extract_missing_info(sec.content_markdown)
        for mi in items:
            if mi.text not in seen_missing:
                seen_missing.add(mi.text)
                all_missing.append(mi)

    # 4. Sources justificatives réellement citées
    supporting_sources = _aggregate_supporting_sources(target_map.values())

    # 5. Avertissements nécessitant validation humaine
    warnings: list[VerificationWarning] = []
    for al in analysis.context.alerts:
        warnings.append(
            VerificationWarning(
                code="MODULE_B_ALERT",
                severity="high" if "bloquant" in al.lower() or "contradictoire" in al.lower() else "medium",
                message=al,
            )
        )

    unverified_reqs = [r.id for r in target_reqs if not r.source.verified]
    if unverified_reqs:
        warnings.append(
            VerificationWarning(
                code="UNVERIFIED_DCE_REQUIREMENTS",
                severity="medium",
                message=(
                    f"{len(unverified_reqs)} exigence(s) Module B non vérifiée(s) dans la page DCE citée "
                    f"({', '.join(unverified_reqs[:6])}) : à contrôler dans le RC/CPS."
                ),
            )
        )

    for key, sec in target_map.items():
        if sec.status == "skeleton_no_evidence":
            warnings.append(
                VerificationWarning(
                    code="NO_COMPANY_EVIDENCE",
                    severity="high",
                    section_key=key,
                    message=f"Section « {sec.title} » sans preuve entreprise : trame à compléter manuellement.",
                )
            )
        elif sec.available_sources and not sec.cited_source_ids:
            warnings.append(
                VerificationWarning(
                    code="MISSING_CITATIONS",
                    severity="medium",
                    section_key=key,
                    message=f"Section « {sec.title} » rédigée sans aucune citation `[Sx]`.",
                )
            )

    if all_missing:
        warnings.append(
            VerificationWarning(
                code="MISSING_INFORMATION_ITEMS",
                severity="high",
                section_key=section_key,
                message=f"{len(all_missing)} information(s) marquée(s) [INFORMATION MANQUANTE] à compléter avant dépôt.",
            )
        )

    if unsupported_claims:
        high_n = sum(1 for c in unsupported_claims if c.severity == "high")
        warnings.append(
            VerificationWarning(
                code="UNSUPPORTED_CLAIMS_DETECTED",
                severity="high" if high_n > 0 else "medium",
                section_key=section_key,
                message=(
                    f"{len(unsupported_claims)} affirmation(s) potentiellement non sourcée(s) ou incohérente(s) "
                    f"(dont {high_n} critique(s)) : validation humaine requise."
                ),
            )
        )

    # 6. Score de fidélité aux sources (0-100)
    generated_secs = [s for s in target_map.values() if s.status != "skeleton_no_evidence"]
    if not generated_secs:
        faithfulness_score = 100.0  # Aucun texte inventé sans source
    else:
        total_cits = sum(len(s.cited_source_ids) + len(s.invalid_citations) for s in generated_secs)
        valid_cits = sum(len(s.cited_source_ids) for s in generated_secs)
        cit_ratio = (valid_cits / total_cits) if total_cits > 0 else 0.7
        penalty = sum(18.0 if c.severity == "high" else 8.0 for c in unsupported_claims)
        # Bonus/malus si des sections avaient des sources mais 0 citation
        uncited_penalty = sum(10.0 for s in generated_secs if s.available_sources and not s.cited_source_ids)
        faithfulness_score = round(max(0.0, min(100.0, 100.0 * cit_ratio - penalty - uncited_penalty)), 2)

    return VerificationReport(
        section_key=section_key,
        coverage_score=coverage_score,
        faithfulness_score=faithfulness_score,
        covered_requirements=covered,
        partial_requirements=partial,
        uncovered_requirements=uncovered,
        supporting_sources=supporting_sources,
        missing_info=all_missing,
        unsupported_claims=unsupported_claims,
        warnings=warnings,
        llm_check_used=llm_actually_used,
        metrics={
            "total_requirements": len(target_reqs),
            "covered_count": len(covered),
            "partial_count": len(partial),
            "uncovered_count": len(uncovered),
            "sections_checked": len(target_map),
            "unsupported_claims_count": len(unsupported_claims),
            "missing_info_count": len(all_missing),
            "supporting_documents_count": len(supporting_sources),
        },
    )
