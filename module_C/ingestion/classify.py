"""Classification automatique des documents d'entreprise (C.1).

Classe un document parmi 8 types métier :
- memoire_technique
- cv
- reference_projet
- rh
- materiel
- methodologie
- certification
- autre

Fonctionne par règles pondérées transparentes (nom de fichier + contenu français),
sans nécessiter de LLM, avec possibilité de surcharge manuelle par l'utilisateur.
"""

from __future__ import annotations

import re
import unicodedata

from module_C.schemas import ClassificationResult, CompanyDocType

# (pattern_regex, poids, libellé_signal)
_FILENAME_RULES: dict[CompanyDocType, list[tuple[str, float, str]]] = {
    "cv": [(r"\bcv\b|curriculum|profil[_ -]?expert|intervenant", 4.0, "nom_fichier:cv")],
    "memoire_technique": [(r"memoire|offre[_ -]?technique|proposition[_ -]?technique", 4.0, "nom_fichier:memoire")],
    "reference_projet": [(r"reference|attestation[_ -]?bonne|marche[_ -]?realise|portfolio", 4.0, "nom_fichier:reference")],
    "rh": [(r"\brh\b|organigramme|effectif|ressources[_ -]?humaines|equipe", 3.5, "nom_fichier:rh")],
    "materiel": [(r"materiel|equipement|parc[_ -]?engin|outillage|moyens[_ -]?techniques", 4.0, "nom_fichier:materiel")],
    "methodologie": [(r"methodolog|procedure|processus|plan[_ -]?qualite|paq|\bhse\b|mode[_ -]?operatoire", 3.5, "nom_fichier:methodologie")],
    "certification": [(r"certificat|iso[_ -]?\d+|agrement|qualification|classification", 4.0, "nom_fichier:certification")],
    "autre": [],
}

_CONTENT_RULES: dict[CompanyDocType, list[tuple[str, float, str]]] = {
    "cv": [
        (r"\bcurriculum\s+vitae\b", 4.5, "contenu:curriculum_vitae"),
        (r"\bformation\s+academique\b|\bdiplomes?\b|\bingenieur\s+d.etat\b", 2.0, "contenu:formation"),
        (r"\bexperiences?\s+professionnelles?\b|\bparcours\s+professionnel\b", 3.0, "contenu:experience_pro"),
        (r"\blangues?\s+parlees?\b|\bcompetences?\s+techniques?\b", 1.5, "contenu:competences"),
        (r"\bdate\s+de\s+naissance\b|\bnationalite\b", 1.5, "contenu:etat_civil"),
    ],
    "reference_projet": [
        (r"\battestation\s+de\s+(?:bonne\s+execution|reference)\b", 5.0, "contenu:attestation_reference"),
        (r"\bmaitre\s+d.ouvrage\b.*\bmontant\b|\bmontant\s+(?:du\s+marche|ttc|ht)\b", 2.5, "contenu:moa_montant"),
        (r"\bliste\s+des\s+references?\b|\bprojets?\s+similaires?\b|\bmarches?\s+realises?\b", 3.5, "contenu:liste_references"),
        (r"\breception\s+(?:provisoire|definitive)\b", 2.5, "contenu:reception"),
    ],
    "materiel": [
        (r"\bparc\s+materiel\b|\bliste\s+du\s+materiel\b|\bmoyens\s+materiels?\b", 4.5, "contenu:parc_materiel"),
        (r"\bimmatriculation\b|\bnumero\s+de\s+serie\b|\bcarte\s+grise\b", 2.5, "contenu:immatriculation"),
        (r"\bengin[s]?\b|\boutillage\b|\bvehicules?\s+utilitaires?\b|\bequipements?\s+techniques?\b", 2.0, "contenu:equipements"),
        (r"\bpropriete\b.*\blocation\b|\betat\s+du\s+materiel\b", 2.0, "contenu:propriete_materiel"),
    ],
    "rh": [
        (r"\borganigramme\b|\beffectif\s+global\b|\bressources\s+humaines\b", 4.0, "contenu:organigramme_rh"),
        (r"\bmoyens\s+humains\b|\bequipe\s+d.encadrement\b|\bpersonnel\s+affecte\b", 3.0, "contenu:moyens_humains"),
        (r"\bdeclaration\s+cnss\b|\bbordereau\s+cnss\b|\bmasses?\s+salariales?\b", 3.0, "contenu:cnss"),
    ],
    "memoire_technique": [
        (r"\bmemoire\s+technique\b|\boffre\s+technique\b", 4.5, "contenu:memoire_technique"),
        (r"\bcomprehension\s+du\s+besoin\b|\bmethodologie\s+d.execution\b", 2.5, "contenu:structure_memoire"),
        (r"\bplanning\s+previsionnel\b|\bassurance\s+qualite\b", 2.0, "contenu:sections_memoire"),
    ],
    "methodologie": [
        (r"\bplan\s+d.assurance\s+qualite\b|\bpaq\b|\bplan\s+hse\b|\bplan\s+hygiene\b", 4.0, "contenu:paq_hse"),
        (r"\bmode\s+operatoire\b|\bprocedure\s+d.execution\b|\bmanuel\s+qualite\b", 3.5, "contenu:mode_operatoire"),
        (r"\bmanagement\s+des\s+risques\b|\bcontrole\s+qualite\b|\bmethodologie\b", 2.0, "contenu:methodologie"),
    ],
    "certification": [
        (r"\bcertificat\s+de\s+qualification\b|\bqualification\s+et\s+classification\b", 4.5, "contenu:certificat_qualification"),
        (r"\bcertifie[e]?\s+iso\s*\d+\b|\bcertificat\s+iso\s*\d+\b|\biso\s*9001\b|\biso\s*14001\b|\biso\s*45001\b", 3.5, "contenu:iso"),
        (r"\bagrement\s+ministeriel\b|\bministere\s+de\s+l.equipement\b|\bvalidite\s+du\s+certificat\b", 3.0, "contenu:agrement"),
    ],
    "autre": [],
}


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    s = "".join(c for c in nfkd if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", s).strip()


def classify_document(
    text: str,
    *,
    filename: str = "",
    override_doc_type: CompanyDocType | None = None,
) -> ClassificationResult:
    """Classe un document d'entreprise à partir de son nom et de son contenu."""
    if override_doc_type is not None:
        return ClassificationResult(
            doc_type=override_doc_type,
            confidence=1.0,
            matched_signals=[f"manuel:{override_doc_type}"],
            overridden=True,
        )

    norm_name = _norm(filename)
    # On inspecte en priorité les 12 000 premiers caractères (page de garde + sommaire + début)
    norm_body = _norm(text[:12000])

    scores: dict[CompanyDocType, float] = {}
    signals: dict[CompanyDocType, list[str]] = {}

    for doc_type, rules in _FILENAME_RULES.items():
        if doc_type == "autre":
            continue
        score = 0.0
        hits: list[str] = []
        for pattern, weight, label in rules:
            if norm_name and re.search(pattern, norm_name):
                score += weight
                hits.append(label)
        for pattern, weight, label in _CONTENT_RULES[doc_type]:
            if norm_body and re.search(pattern, norm_body):
                score += weight
                hits.append(label)
        scores[doc_type] = score
        signals[doc_type] = hits

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_type, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0

    if best_score < 2.0:
        return ClassificationResult(
            doc_type="autre",
            confidence=0.35 if norm_body else 0.1,
            matched_signals=[],
            overridden=False,
        )

    # Confiance calibrée selon le score absolu et l'écart avec la 2e catégorie
    margin = (best_score - second_score) / max(best_score, 1.0)
    confidence = min(0.98, round(0.45 + 0.07 * min(best_score, 6.0) + 0.15 * margin, 2))

    return ClassificationResult(
        doc_type=best_type,
        confidence=confidence,
        matched_signals=signals[best_type],
        overridden=False,
    )
