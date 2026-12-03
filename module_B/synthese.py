"""Synthèse d'une page (Markdown, et DOCX optionnel) construite UNIQUEMENT à partir des champs extraits."""
from __future__ import annotations
import json
import logging
import re
from pathlib import Path

from util import clean_text

log = logging.getLogger(__name__)

SUMMARY_TIMEOUT_S = 120   # le résumé est facultatif : jamais plus de 2 minutes, jamais de nouvel essai
DECISIONS = {"GO": "GO", "GO_CONDITIONNEL": "GO CONDITIONNEL", "NO_GO": "NO-GO"}


def mad(x) -> str:
    return "—" if x is None else f"{x:,.2f}".replace(",", " ").replace(".", ",") + " MAD"


def _src(n: dict | None) -> str:
    n = n or {}
    if n.get("value") is None:
        return "—"
    return f"{n.get('file') or '?'} p.{n.get('page') or '?'} " + ("✓" if n.get("verified") else "⚠ à vérifier")


def _cut(s: str, n: int = 140) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def resume_llm(data: dict, llm) -> str | None:
    """Court paragraphe rédigé par le LLM à partir du JSON extrait (jamais du texte brut). Facultatif."""
    keys = ("reference", "acheteur", "objet", "estimation_mad", "caution_provisoire", "delai_execution_jours",
            "date_limite_remise", "mode_jugement", "qualifications_exigees", "gonogo")
    payload = json.dumps({k: data.get(k) for k in keys}, ensure_ascii=False, default=str)[:6000]
    try:
        args = ("Tu rédiges en français, de façon factuelle. N'ajoute aucune information absente du JSON fourni.",
                "Résume ce marché public en 3 phrases maximum (objet, enjeu financier, principale contrainte) "
                "puis justifie la décision Go/No-Go en une phrase. Texte brut, sans titre.\n\n" + payload)
        try:
            txt = llm.complete(*args, timeout=SUMMARY_TIMEOUT_S)
        except TypeError:          # client sans paramètre de délai
            txt = llm.complete(*args)
        return _cut(txt, 700) or None
    except Exception as e:  # noqa: BLE001
        log.warning("Résumé rédigé par le LLM indisponible (%s) : synthèse sans paragraphe de résumé.", str(e)[:120])
        return None


def build(data: dict, llm=None) -> str:
    g = data.get("gonogo") or {}
    L = [f"# Synthèse DCE — {data.get('reference') or 'référence non trouvée'}", ""]
    L.append(f"**Acheteur :** {_cut(data.get('acheteur') or '—', 100)}  ")
    L.append(f"**Référence :** {data.get('reference') or '—'}  ")
    L.append(f"**Objet :** {_cut(data.get('objet') or '—', 220)}")
    L.append("")
    if g:
        tag = DECISIONS.get(g["decision"], g["decision"])
        L.append(f"## Recommandation : {tag} — compatibilité {g['score']} / 100" + ("" if g.get("profil_utilise") else " (indicatif, sans profil)"))
        if llm:
            r = resume_llm(data, llm)
            if r:
                L += ["", r]
        for b in g.get("bloquants", [])[:4]:
            L.append(f"- **Bloquant :** {_cut(b)}")
        L.append("")
    cj = data.get("caution_provisoire") or {}
    cv = cj.get("value") or {}
    mj = data.get("mode_jugement") or {}
    mv = mj.get("value") or {}
    rows = [
        ("Estimation", mad((data.get("estimation_mad") or {}).get("value")) + (" TTC" if (data.get("estimation_mad") or {}).get("ttc") else ""), data.get("estimation_mad")),
        ("Caution provisoire", (mad(cv.get("montant_mad")) + (f", validité {cv['validite_jours']} j" if cv.get("validite_jours") else "")) if cv else "—", cj),
        ("Délai d'exécution", f"{(data.get('delai_execution_jours') or {}).get('value')} jours" if (data.get("delai_execution_jours") or {}).get("value") is not None else "—", data.get("delai_execution_jours")),
        ("Remise des plis", (data.get("date_limite_remise") or {}).get("value") or "—", data.get("date_limite_remise")),
        ("Mode de jugement", (mv.get("type", "").replace("_", "-") + (f" ({_cut(mv['formule_ponderation'], 80)})" if mv.get("formule_ponderation") else "")) if mv else "—", mj),
        ("Pénalités de retard", _cut((data.get("penalites_retard") or {}).get("value") or "—", 100), data.get("penalites_retard")),
        ("CA minimum exigé", mad((data.get("ca_minimum_mad") or {}).get("value")), data.get("ca_minimum_mad")),
        ("Références exigées", _cut((data.get("references_exigees") or {}).get("value") or "—", 100), data.get("references_exigees")),
    ]
    L += ["## Données clés", "", "| Élément | Valeur | Source |", "|---|---|---|"]
    L += [f"| {a} | {b} | {_src(c)} |" for a, b, c in rows]
    quals = [q["value"] for q in data.get("qualifications_exigees") or []]
    if quals:
        L += ["", "**Qualifications / agréments exigés :** " + "; ".join(
            _cut(q["value"], 80) + ("" if q.get("verified") else " ⚠") for q in (data.get("qualifications_exigees") or [])[:5])]
    pieces = data.get("pieces") or []
    if pieces:
        parts = []
        names = {"administratif": "Administratif", "technique": "Technique", "additif": "Additif",
                 "offre_technique": "Offre technique", "offre_financiere": "Offre financière"}
        for d, label in names.items():
            it = [p["value"]["intitule"] for p in pieces if p["value"]["dossier"] == d]
            if it:
                parts.append(f"{label} ({len(it)}) : " + "; ".join(_cut(i, 45) for i in it[:3]) + ("…" if len(it) > 3 else ""))
        L += ["", "**Pièces exigées :** " + " — ".join(parts)]
    cl = data.get("clauses_eliminatoires") or []
    if cl:
        L += ["", "**Clauses éliminatoires :**"] + [f"- {_cut(c['value'])} ({_src(c)})" for c in cl[:4]]
    t = data.get("totaux_detail_estimatif")
    nb, nde = len(data.get("bpu") or []), len(data.get("detail_estimatif") or [])
    priced = any(l.get("prix_unitaire") is not None for l in data.get("detail_estimatif") or [])
    L += ["", f"**BPU / détail estimatif :** {nb} poste(s), {nde} avec quantité"
          + ("" if priced else " (prix unitaires vierges : à renseigner par le candidat)")
          + (f" ; total HT {mad(t.get('total_ht'))}, TTC {mad(t.get('total_ttc'))}" if t and t.get("total_ht") is not None else "") + "."]
    att = (g.get("points_attention") or []) + (data.get("alertes") or [])
    if att:
        L += ["", "## Points d'attention"] + [f"- {_cut(a, 180)}" for a in att[:6]]
    if g.get("facteurs"):
        L += ["", "## Détail du score", "", "| Facteur | Score | Poids | Constat |", "|---|---|---|---|"]
        L += [f"| {f['nom']} | {f['score']:.0f} | {f['poids_pct']:.0f} % | {_cut(f['detail'], 90)} |" for f in g["facteurs"]]
    L += ["", "_Aide à la décision : l'utilisateur valide chaque information avant dépôt. ✓ = extrait retrouvé dans la page citée._"]
    return "\n".join(L)


def md_to_docx(md: str, path: Path) -> None:
    import docx
    d = docx.Document()
    table = None
    for line in clean_text(md).splitlines():
        if line.startswith("|"):
            cells = [c.strip().replace("**", "") for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            if table is None:
                table = d.add_table(rows=0, cols=len(cells))
                table.style = "Table Grid"
            row = table.add_row().cells
            for i, c in enumerate(cells[:len(row)]):
                row[i].text = c
            continue
        table = None
        t = line.replace("**", "").replace("_", "") if line.startswith("_") else line.replace("**", "")
        if line.startswith("# "):
            d.add_heading(t[2:], 1)
        elif line.startswith("## "):
            d.add_heading(t[3:], 2)
        elif line.startswith("- "):
            d.add_paragraph(t[2:], style="List Bullet")
        elif t.strip():
            d.add_paragraph(t)
    d.save(str(path))
