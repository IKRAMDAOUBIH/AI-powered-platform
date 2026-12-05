"""Adaptateur Module B -> Module C (lecture seule, sans modification de Module B).

Charge dynamiquement le contrat réel `DCEExtraction` de `module_B/schemas.py`,
valide la sortie du Module B (fichier `result.json` ou réponse API) et la
normalise en `NormalizedDCEAnalysis` (contexte marché + exigences sourcées
routées vers les 9 sections du Mémoire Technique).
"""

from __future__ import annotations

import importlib.util
import json
import re
import unicodedata
from collections import OrderedDict
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from module_C.config import MODULE_B_DIR
from module_C.schemas import (
    BpuChapterSummary,
    NormalizedDCEAnalysis,
    NormalizedRequirement,
    ProposalSectionKey,
    RequirementCategory,
    SourceRef,
    TenderContext,
)

# Cache du module `module_B/schemas.py` chargé de manière isolée
_MODULE_B_SCHEMAS: Any = None

# Champs financiers/juridiques de `autres_champs` qui ne relèvent pas du mémoire technique
_NON_TECHNICAL_OTHER_KEYS = frozenset({"nantissement", "cautionnement", "caution_definitive"})

# Règles de routage vers les 9 sections du mémoire technique (appliquées sur texte normalisé)
_SECTION_ROUTING_RULES: tuple[tuple[ProposalSectionKey, re.Pattern[str]], ...] = (
    (
        "moyens_humains",
        re.compile(
            r"organigramme|personnel|moyens?\s+humains?|equipe|cv\b|curriculum|"
            r"encadrement|effectif|chef\s+de\s+projet|conducteur\s+de\s+travaux|ingenieur"
        ),
    ),
    (
        "moyens_materiels",
        re.compile(
            r"materiel|moyens?\s+(?:humains?\s+et\s+)?techniques?|equipement|engin|"
            r"outillage|vehicule|parc\s+materiel|logiciel|infrastructure\s+technique"
        ),
    ),
    (
        "planning",
        re.compile(
            r"planning|delai|calendrier|echeancier|jalon|retard|penalite|"
            r"duree\s+d.execution|phase|livraison"
        ),
    ),
    (
        "methodologie",
        re.compile(
            r"methodolog|solution\s+technique|mode\s+operatoire|execution\s+des\s+(?:travaux|prestations)|"
            r"recollement|plans?\s+d.execution|procedure\s+d.execution|processus"
        ),
    ),
    (
        "organisation_projet",
        re.compile(
            r"organis|rendez[- ]?vous\s+de\s+chantier|reunion|coordination|"
            r"pilotage|suivi|visite\s+des\s+lieux|gouvernance|reporting"
        ),
    ),
    (
        "presentation_entreprise",
        re.compile(
            r"reference|similaire|attestation\s+de\s+reference|qualification|"
            r"agrement|classification|chiffre\s+d.affaires|experience\s+de\s+l.entreprise"
        ),
    ),
    (
        "assurance_qualite",
        re.compile(
            r"qualite|conforme\s+au\s+cps|norme|iso\s*\d+|essai|reception|"
            r"garantie|nettoyage|controle|plan\s+d.assurance|cps\s+signe"
        ),
    ),
    (
        "securite_risques",
        re.compile(
            r"securite|\bhse\b|hygiene|environnement|risque|eliminatoire|"
            r"resiliation|ecartee|rejet|reserve|prevention|chantier\s+propre"
        ),
    ),
)


def _strip_accents_lower(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    cleaned = "".join(c for c in nfkd if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", cleaned).strip()


def load_module_b_schemas(module_b_dir: Path | None = None):
    """Charge `module_B/schemas.py` sans polluer `sys.path` ni modifier Module B."""
    global _MODULE_B_SCHEMAS
    if _MODULE_B_SCHEMAS is not None and module_b_dir is None:
        return _MODULE_B_SCHEMAS

    target_dir = Path(module_b_dir or MODULE_B_DIR)
    schemas_path = target_dir / "schemas.py"
    if not schemas_path.is_file():
        raise FileNotFoundError(
            f"Contrat Module B introuvable : {schemas_path}. "
            "Vérifiez que `module_B/` est présent dans le dépôt."
        )

    mod_name = "_module_b_schemas_isolated"
    spec = importlib.util.spec_from_file_location(mod_name, schemas_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Impossible de charger {schemas_path}")
    mod = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    if module_b_dir is None:
        _MODULE_B_SCHEMAS = mod
    return mod


def validate_dce_extraction(raw: dict[str, Any], module_b_dir: Path | None = None):
    """Valide un dictionnaire brut avec le vrai schéma `DCEExtraction` de Module B."""
    schemas_mod = load_module_b_schemas(module_b_dir)
    return schemas_mod.DCEExtraction.model_validate(raw)


def load_dce_extraction_file(path: Path | str, module_b_dir: Path | None = None):
    """Charge et valide un fichier `result.json` produit par Module B."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Le fichier result.json de Module B doit contenir un objet JSON.")
    return validate_dce_extraction(raw, module_b_dir=module_b_dir)


def extract_ref_consultation(*urls: str | None) -> str | None:
    """Extrait `refConsultation` d'une URL marchespublics.gov.ma (même logique que Module B)."""
    for url in urls:
        if not url:
            continue
        values = parse_qs(urlparse(str(url)).query).get("refConsultation")
        if values and values[0].strip():
            return values[0].strip()
    return None


def safe_tender_key(reference: str | None, *urls: str | None) -> str:
    """Calcule la clé compatible `module_B/api.py` (`refConsultation` ou référence assainie)."""
    rc = extract_ref_consultation(*urls)
    if rc:
        return rc
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(reference or "")).strip("_")[:64] or "sans_id"


def route_requirement_sections(
    text: str,
    excerpt: str | None = None,
    default_section: ProposalSectionKey = "comprehension_besoin",
) -> list[ProposalSectionKey]:
    """Détermine quelles sections du mémoire technique doivent traiter une exigence."""
    combined = _strip_accents_lower(f"{text} {excerpt or ''}")
    matched: list[ProposalSectionKey] = []
    for section_key, pattern in _SECTION_ROUTING_RULES:
        if pattern.search(combined):
            matched.append(section_key)
    return matched or [default_section]


def _source_from_obj(obj: Any) -> SourceRef:
    """Construit un `SourceRef` depuis un objet `Sourced[T]` de Module B ou un dict."""
    if obj is None:
        return SourceRef()
    if isinstance(obj, dict):
        page = obj.get("page")
        return SourceRef(
            file=obj.get("file"),
            page=page if isinstance(page, int) and page >= 1 else None,
            excerpt=obj.get("excerpt"),
            confidence=float(obj.get("confidence") or 0.0),
            verified=bool(obj.get("verified", False)),
        )
    page = getattr(obj, "page", None)
    return SourceRef(
        file=getattr(obj, "file", None),
        page=page if isinstance(page, int) and page >= 1 else None,
        excerpt=getattr(obj, "excerpt", None),
        confidence=float(getattr(obj, "confidence", 0.0) or 0.0),
        verified=bool(getattr(obj, "verified", False)),
    )


def _summarize_bpu(lines: list[Any], max_chapters: int = 12, samples_per_chapter: int = 4) -> list[BpuChapterSummary]:
    """Regroupe les lignes BPU / Détail Estimatif par chapitre numérique lisible."""
    if not lines:
        return []

    def _prefix(numero: str, depth: int) -> str:
        parts = [p for p in re.split(r"[.\-/\s]+", (numero or "").strip()) if p]
        if not parts:
            return "Général"
        return ".".join(parts[:depth])

    # Si toutes les lignes partagent le même préfixe niveau 1 (ex. lot unique "3.x.y"),
    # on descend automatiquement au niveau 2 ("3.1", "3.2", ...) pour un résumé utile.
    lvl1 = {_prefix(getattr(line, "numero", ""), 1) for line in lines}
    depth = 2 if len(lvl1) == 1 and len(lines) > 5 else 1

    grouped: OrderedDict[str, list[Any]] = OrderedDict()
    for line in lines:
        key = _prefix(getattr(line, "numero", ""), depth)
        grouped.setdefault(key, []).append(line)

    summaries: list[BpuChapterSummary] = []
    for prefix, items in list(grouped.items())[:max_chapters]:
        samples: list[str] = []
        pages: set[int] = set()
        for item in items:
            des = (getattr(item, "designation", "") or "").strip()
            if des and len(samples) < samples_per_chapter:
                unite = getattr(item, "unite", None)
                qty = getattr(item, "quantite", None)
                suffix = ""
                if qty is not None and unite:
                    suffix = f" ({qty:g} {unite})"
                elif unite:
                    suffix = f" ({unite})"
                samples.append(f"{des[:120]}{suffix}")
            p = getattr(item, "page", None)
            if isinstance(p, int) and p >= 1:
                pages.add(p)
        summaries.append(
            BpuChapterSummary(
                prefix=prefix,
                item_count=len(items),
                sample_designations=samples,
                pages=sorted(pages),
            )
        )
    return summaries


def _humanize_other_key(key: str) -> str:
    return key.replace("_", " ").strip().capitalize()


def normalize_dce_extraction(
    extraction: Any,
    tender_meta: dict[str, Any] | None = None,
    module_b_dir: Path | None = None,
) -> NormalizedDCEAnalysis:
    """Convertit une `DCEExtraction` (ou dict brut) + métadonnées AO (M7/A) en données Module C.

    Garantie : aucune exigence n'est inventée ; chaque exigence conserve son fichier,
    son numéro de page, son extrait et son indicateur `verified` d'origine.
    """
    dce = (
        validate_dce_extraction(extraction, module_b_dir=module_b_dir)
        if isinstance(extraction, dict)
        else extraction
    )
    meta = tender_meta or {}
    avis = dce.avis or {}
    extra = meta.get("extra") if isinstance(meta.get("extra"), dict) else {}

    # 1. Contexte consolidé (priorité DCE vérifié, repli métadonnées M7 / avis A)
    ref_consultation = (
        avis.get("ref_consultation")
        or extract_ref_consultation(
            meta.get("url"),
            meta.get("dce_url"),
            avis.get("url"),
            avis.get("dce_url"),
        )
    )

    region_val = meta.get("region") or avis.get("region")
    if isinstance(region_val, list):
        region_str = ", ".join(str(x) for x in region_val if x)
    else:
        region_str = str(region_val) if region_val else None

    bpu_source = dce.detail_estimatif or dce.bpu or []
    bpu_chapters = _summarize_bpu(bpu_source)

    alerts = list(dce.alertes or [])
    attention_points: list[str] = []
    if dce.gonogo:
        for b in dce.gonogo.bloquants:
            alerts.append(f"[Bloquant Go/No-Go] {b}")
        attention_points = list(dce.gonogo.points_attention or [])

    caution_val = dce.caution_provisoire.value.montant_mad if dce.caution_provisoire.value else None
    mode_val = dce.mode_jugement.value

    context = TenderContext(
        reference=dce.reference or meta.get("reference") or avis.get("reference"),
        ref_consultation=ref_consultation,
        buyer=dce.acheteur or meta.get("buyer"),
        title=dce.objet or extra.get("full_title") or meta.get("title"),
        domain=meta.get("domain") or avis.get("domain"),
        tender_type=meta.get("type") or avis.get("type"),
        region=region_str,
        execution_location=meta.get("execution_location") or avis.get("execution_location"),
        estimated_budget_mad=(
            dce.estimation_mad.value
            if dce.estimation_mad.value is not None
            else (float(meta["estimated_budget"]) if meta.get("estimated_budget") is not None else None)
        ),
        provisional_deposit_mad=caution_val,
        execution_delay_days=dce.delai_execution_jours.value,
        submission_deadline=(
            dce.date_limite_remise.value
            or (str(meta["deadline"]) if meta.get("deadline") else None)
            or avis.get("submission_deadline")
        ),
        judgment_mode=mode_val.type if mode_val else None,
        judgment_formula=mode_val.formule_ponderation if mode_val else None,
        gonogo_decision=dce.gonogo.decision if dce.gonogo else None,
        gonogo_score=dce.gonogo.score if dce.gonogo else None,
        dce_files=list(dce.stats.fichiers or []),
        bpu_item_count=len(bpu_source),
        bpu_chapters=bpu_chapters,
        alerts=alerts,
        attention_points=attention_points,
    )

    # 2. Normalisation des exigences avec traçabilité complète
    tech_reqs: list[NormalizedRequirement] = []
    admin_reqs: list[NormalizedRequirement] = []
    req_counter = 0

    def _add_req(
        category: RequirementCategory,
        text: str,
        src_obj: Any,
        *,
        mandatory: bool = True,
        when: str | None = None,
        default_section: ProposalSectionKey = "comprehension_besoin",
        technical_scope: bool = True,
        extra_sections: tuple[ProposalSectionKey, ...] = (),
    ) -> None:
        nonlocal req_counter
        cleaned_text = re.sub(r"\s+", " ", (text or "")).strip()
        if not cleaned_text:
            return
        req_counter += 1
        src = _source_from_obj(src_obj)
        if technical_scope:
            sections = route_requirement_sections(
                cleaned_text,
                excerpt=src.excerpt,
                default_section=default_section,
            )
            for sec in extra_sections:
                if sec not in sections:
                    sections.append(sec)
        else:
            sections = []

        req = NormalizedRequirement(
            id=f"REQ-{req_counter:03d}",
            category=category,
            text=cleaned_text,
            mandatory=mandatory,
            when=when,  # type: ignore[arg-type]
            target_sections=sections,
            source=src,
            technical_scope=technical_scope,
        )
        if technical_scope:
            tech_reqs.append(req)
        else:
            admin_reqs.append(req)

    # 2a. Pièces exigées par le RC
    for piece_sourced in dce.pieces:
        pv = piece_sourced.value
        if pv is None or not pv.intitule:
            continue
        if pv.dossier == "offre_technique":
            _add_req(
                "piece_offre_technique",
                pv.intitule,
                piece_sourced,
                mandatory=pv.obligatoire,
                when=pv.quand,
                default_section="methodologie",
            )
        elif pv.dossier in ("technique", "additif"):
            _add_req(
                "piece_technique",
                pv.intitule,
                piece_sourced,
                mandatory=pv.obligatoire,
                when=pv.quand,
                default_section="presentation_entreprise",
            )
        elif pv.dossier == "administratif":
            _add_req(
                "piece_administrative",
                pv.intitule,
                piece_sourced,
                mandatory=pv.obligatoire,
                when=pv.quand,
                technical_scope=False,
            )
        elif pv.dossier == "offre_financiere":
            _add_req(
                "piece_financiere",
                pv.intitule,
                piece_sourced,
                mandatory=pv.obligatoire,
                when=pv.quand,
                technical_scope=False,
            )

    # 2b. Qualifications, références et capacité financière
    for qual in dce.qualifications_exigees:
        if qual.value:
            _add_req(
                "qualification",
                qual.value,
                qual,
                default_section="presentation_entreprise",
                extra_sections=("presentation_entreprise",),
            )
    if dce.references_exigees.value:
        _add_req(
            "references",
            dce.references_exigees.value,
            dce.references_exigees,
            default_section="presentation_entreprise",
            extra_sections=("presentation_entreprise",),
        )
    if dce.ca_minimum_mad.value is not None:
        _add_req(
            "capacite_financiere",
            f"Chiffre d'affaires minimum exigé : {dce.ca_minimum_mad.value:,.2f} MAD".replace(",", " "),
            dce.ca_minimum_mad,
            default_section="presentation_entreprise",
            extra_sections=("presentation_entreprise",),
        )

    # 2c. Clauses éliminatoires (priorité critique)
    for clause in dce.clauses_eliminatoires:
        if clause.value:
            _add_req(
                "clause_eliminatoire",
                clause.value,
                clause,
                mandatory=True,
                default_section="securite_risques",
                extra_sections=("securite_risques",),
            )

    # 2d. Délai, pénalités, mode de jugement
    if dce.delai_execution_jours.value is not None:
        _add_req(
            "delai",
            f"Délai global d'exécution : {dce.delai_execution_jours.value} jours",
            dce.delai_execution_jours,
            default_section="planning",
            extra_sections=("planning",),
        )
    if dce.penalites_retard.value:
        _add_req(
            "penalite",
            f"Pénalités de retard : {dce.penalites_retard.value}",
            dce.penalites_retard,
            default_section="planning",
            extra_sections=("planning",),
        )
    if mode_val is not None:
        desc = f"Mode de jugement des offres : {mode_val.type}"
        if mode_val.formule_ponderation:
            desc += f" ({mode_val.formule_ponderation})"
        _add_req(
            "jugement",
            desc,
            dce.mode_jugement,
            default_section="comprehension_besoin",
            extra_sections=("comprehension_besoin",),
        )

    # 2e. Obligations opérationnelles supplémentaires extraites par le LLM dans `autres_champs`
    for key, val in (dce.autres_champs or {}).items():
        if key.lower() in _NON_TECHNICAL_OTHER_KEYS:
            continue
        if isinstance(val, dict) and val.get("value") not in (None, "", []):
            label = _humanize_other_key(key)
            _add_req(
                "obligation_cps",
                f"{label} : {val['value']}",
                val,
                mandatory=True,
                default_section="methodologie",
            )

    unverified_ids = [r.id for r in tech_reqs if not r.source.verified]

    return NormalizedDCEAnalysis(
        context=context,
        requirements=tech_reqs,
        administrative_checklist=admin_reqs,
        unverified_requirement_ids=unverified_ids,
    )
