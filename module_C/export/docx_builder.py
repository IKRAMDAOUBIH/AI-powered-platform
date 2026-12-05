"""Générateur professionnel de Mémoire Technique au format Word (.docx) (C.7).

Utilise `python-docx` (déjà dépendance de Module B) pour produire un document propre,
directement éditable dans Microsoft Word ou LibreOffice Writer :
1. Page de garde structurée (Marché, Référence, Maître d'Ouvrage, Entreprise, Version, Date).
2. Sommaire automatique (champ XML Word `TOC \\o "1-3" \\h \\z \\u` + `updateFields=true`).
3. Synthèse de conformité et couverture des exigences DCE (si `VerificationReport` fourni).
4. Corps du Mémoire Technique : les 9 sections dans l'ordre officiel, avec conversion du Markdown
   en vrais titres Word (`Heading 1/2/3`), paragraphes justifiés avec gras/italique, listes à puces
   et numérotées, vrais tableaux formatés, et encadrés ambre pour `[INFORMATION MANQUANTE : ...]`.
5. Annexe documentaire : traçabilité complète des sources `[S1..Sn]` utilisées.
6. En-tête et pied de page automatiques (`Page X / Y`) sur toutes les pages après la couverture.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

from module_C.ingestion.extract import clean_control_chars
from module_C.schemas import (
    PROPOSAL_SECTIONS,
    DocxExportResult,
    GeneratedSection,
    NormalizedDCEAnalysis,
    ProposalSectionKey,
    VerificationReport,
)

# Palette sobrie professionnelle adaptée aux dossiers d'appels d'offres
_COLOR_PRIMARY = RGBColor(0x1B, 0x36, 0x5D)   # Bleu marine institutionnel
_COLOR_ACCENT = RGBColor(0x2B, 0x6C, 0xB0)    # Bleu acier
_COLOR_TEXT = RGBColor(0x22, 0x22, 0x22)      # Gris anthracite lisible
_COLOR_MUTED = RGBColor(0x5A, 0x65, 0x77)     # Gris secondaire
_COLOR_WARN_TEXT = RGBColor(0x7C, 0x2D, 0x12) # Brun alerte pour manques

_HEX_PRIMARY = "1B365D"
_HEX_ZEBRA = "F4F6F9"
_HEX_BORDER = "CBD5E1"
_HEX_WARN_BG = "FEF3C7"
_HEX_WARN_BORDER = "D97706"
_HEX_QUOTE_BG = "F8FAFC"

_INLINE_TOKEN_RE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)")
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_ORDERED_LIST_RE = re.compile(r"^\d+[.)]\s+(.+)$")
_MISSING_RE = re.compile(r"\[INFORMATION\s+MANQUANTE\s*:[^\]]+\]", re.IGNORECASE)


def _clean(text: str | None) -> str:
    return clean_control_chars(text or "")


def _set_cell_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def _set_table_borders(table, border_hex: str = _HEX_BORDER) -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        "</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _set_paragraph_shading_and_border(paragraph, bg_hex: str, left_border_hex: str) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg_hex}"/>')
    p_bdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="18" w:space="8" w:color="{left_border_hex}"/>'
        "</w:pBdr>"
    )
    p_pr.append(shd)
    p_pr.append(p_bdr)


def _add_word_field(paragraph, instruction: str, placeholder_text: str = "") -> None:
    """Insère un champ Word XML (`PAGE`, `NUMPAGES`, `TOC ...`)."""
    run_begin = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run_begin._r.append(fld_begin)

    run_instr = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "
    run_instr._r.append(instr)

    run_sep = paragraph.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run_sep._r.append(fld_sep)

    if placeholder_text:
        r_ph = paragraph.add_run(placeholder_text)
        r_ph.font.color.rgb = _COLOR_MUTED
        r_ph.font.italic = True

    run_end = paragraph.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_end._r.append(fld_end)


def _enable_update_fields_on_open(doc: Document) -> None:
    """Demande à Word / LibreOffice de mettre à jour automatiquement le sommaire à l'ouverture."""
    settings_el = doc.settings.element
    if settings_el.find(qn("w:updateFields")) is None:
        upd = OxmlElement("w:updateFields")
        upd.set(qn("w:val"), "true")
        settings_el.append(upd)


def _configure_styles_and_layout(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = _COLOR_TEXT
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.15

    h1 = doc.styles["Heading 1"]
    h1.font.name = "Calibri"
    h1.font.size = Pt(15)
    h1.font.bold = True
    h1.font.color.rgb = _COLOR_PRIMARY
    h1.paragraph_format.space_before = Pt(14)
    h1.paragraph_format.space_after = Pt(6)
    h1.paragraph_format.keep_with_next = True

    h2 = doc.styles["Heading 2"]
    h2.font.name = "Calibri"
    h2.font.size = Pt(12.5)
    h2.font.bold = True
    h2.font.color.rgb = _COLOR_ACCENT
    h2.paragraph_format.space_before = Pt(10)
    h2.paragraph_format.space_after = Pt(4)
    h2.paragraph_format.keep_with_next = True

    h3 = doc.styles["Heading 3"]
    h3.font.name = "Calibri"
    h3.font.size = Pt(11)
    h3.font.bold = True
    h3.font.color.rgb = _COLOR_TEXT
    h3.paragraph_format.space_before = Pt(7)
    h3.paragraph_format.space_after = Pt(3)
    h3.paragraph_format.keep_with_next = True


def _configure_headers_and_footers(
    doc: Document,
    *,
    reference: str,
    company_name: str,
) -> None:
    section = doc.sections[0]
    header_p = section.header.paragraphs[0]
    header_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = header_p.add_run(f"Mémoire Technique — AO {_clean(reference)} | {_clean(company_name)}")
    hr.font.size = Pt(8.5)
    hr.font.color.rgb = _COLOR_MUTED

    footer_p = section.footer.paragraphs[0]
    footer_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    fr1 = footer_p.add_run("Page ")
    fr1.font.size = Pt(8.5)
    fr1.font.color.rgb = _COLOR_MUTED
    _add_word_field(footer_p, "PAGE", "1")
    fr2 = footer_p.add_run(" / ")
    fr2.font.size = Pt(8.5)
    fr2.font.color.rgb = _COLOR_MUTED
    _add_word_field(footer_p, "NUMPAGES", "1")


def _add_formatted_runs(paragraph, text: str, *, base_color: RGBColor | None = None, base_bold: bool = False) -> None:
    """Rend le Markdown inline (`**gras**`, `*italique*`, `` `code` ``) dans un paragraphe Word."""
    cleaned = _clean(text)
    pos = 0
    for match in _INLINE_TOKEN_RE.finditer(cleaned):
        if match.start() > pos:
            r = paragraph.add_run(cleaned[pos : match.start()])
            r.bold = base_bold
            if base_color:
                r.font.color.rgb = base_color
        tok = match.group(0)
        if tok.startswith("**") and tok.endswith("**"):
            r = paragraph.add_run(tok[2:-2])
            r.bold = True
            if base_color:
                r.font.color.rgb = base_color
        elif tok.startswith("*") and tok.endswith("*"):
            r = paragraph.add_run(tok[1:-1])
            r.italic = True
            r.bold = base_bold
            if base_color:
                r.font.color.rgb = base_color
        elif tok.startswith("`") and tok.endswith("`"):
            r = paragraph.add_run(tok[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(9.5)
            if base_color:
                r.font.color.rgb = base_color
        pos = match.end()

    if pos < len(cleaned):
        r = paragraph.add_run(cleaned[pos:])
        r.bold = base_bold
        if base_color:
            r.font.color.rgb = base_color


def _add_styled_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    if not headers:
        return
    n_cols = len(headers)
    tbl = doc.add_table(rows=1 + len(rows), cols=n_cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl)

    # En-tête
    hdr_cells = tbl.rows[0].cells
    for j, h_text in enumerate(headers):
        cell = hdr_cells[j]
        _set_cell_shading(cell, _HEX_PRIMARY)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(_clean(h_text))
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    # Corps
    for i, row_vals in enumerate(rows):
        cells = tbl.rows[i + 1].cells
        padded = list(row_vals[:n_cols]) + [""] * max(0, n_cols - len(row_vals))
        for j, val in enumerate(padded):
            cell = cells[j]
            if i % 2 == 1:
                _set_cell_shading(cell, _HEX_ZEBRA)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2.5)
            p.paragraph_format.space_after = Pt(2.5)
            _add_formatted_runs(p, val)
            for run in p.runs:
                run.font.size = Pt(9.5)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(3)


def _render_markdown_into_doc(doc: Document, markdown_text: str) -> None:
    """Convertit un contenu Markdown de section en éléments Word natifs propres."""
    lines = _clean(markdown_text).splitlines()
    i = 0
    n = len(lines)

    while i < n:
        raw = lines[i].strip()
        if not raw:
            i += 1
            continue

        # 1. Tableau Markdown contigu
        if raw.startswith("|") and "|" in raw[1:]:
            tbl_lines: list[str] = []
            while i < n and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            parsed_rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in tbl_lines]
            # Filtre la ligne séparatrice "---"
            if len(parsed_rows) >= 2 and all(
                set(c.replace("-", "").replace(":", "").strip()) == set() for c in parsed_rows[1]
            ):
                headers = parsed_rows[0]
                body_rows = parsed_rows[2:]
            else:
                headers = parsed_rows[0]
                body_rows = parsed_rows[1:]
            _add_styled_table(doc, headers, body_rows)
            continue

        # 2. Sous-titres Markdown (`###` -> Heading 2, `####` -> Heading 3)
        h_match = _MD_HEADING_RE.match(raw)
        if h_match:
            hashes, title_text = h_match.groups()
            # Le niveau 1 est réservé aux 9 grandes sections ; le contenu interne commence en niveau 2/3
            word_level = 2 if len(hashes) <= 3 else 3
            doc.add_heading(_clean(title_text), level=word_level)
            i += 1
            continue

        # 3. Bloc d'information manquante (mis en valeur pour relecture humaine)
        if _MISSING_RE.search(raw):
            clean_line = raw.lstrip("-* ").strip()
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.4)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(5)
            _set_paragraph_shading_and_border(p, _HEX_WARN_BG, _HEX_WARN_BORDER)
            _add_formatted_runs(p, clean_line, base_color=_COLOR_WARN_TEXT, base_bold=True)
            i += 1
            continue

        # 4. Citation / encadré (`> ...`)
        if raw.startswith(">"):
            quote_text = raw.lstrip("> ").strip()
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.4)
            _set_paragraph_shading_and_border(p, _HEX_QUOTE_BG, _HEX_PRIMARY)
            _add_formatted_runs(p, quote_text, base_color=_COLOR_MUTED)
            i += 1
            continue

        # 5. Listes à puces (`- ` ou `* `)
        if raw.startswith(("- ", "* ")):
            item_text = raw[2:].strip()
            p = doc.add_paragraph(style="List Bullet")
            _add_formatted_runs(p, item_text)
            i += 1
            continue

        # 6. Listes numérotées (`1. ...`)
        ord_match = _ORDERED_LIST_RE.match(raw)
        if ord_match:
            p = doc.add_paragraph(style="List Number")
            _add_formatted_runs(p, ord_match.group(1).strip())
            i += 1
            continue

        # 7. Paragraphe standard (regroupe les lignes contiguës non spéciales)
        para_lines = [raw]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("|", "#", ">", "- ", "* "))
                or _ORDERED_LIST_RE.match(nxt)
                or _MISSING_RE.search(nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1

        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        _add_formatted_runs(p, " ".join(para_lines))


def _add_cover_page(
    doc: Document,
    *,
    analysis: NormalizedDCEAnalysis,
    company_name: str,
    version_number: int,
    version_label: str | None,
    generated_at: datetime,
) -> None:
    ctx = analysis.context

    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_top.paragraph_format.space_before = Pt(36)
    r_kicker = p_top.add_run("ROYAUME DU MAROC — RÉPONSE À UN APPEL D'OFFRES PUBLIC")
    r_kicker.bold = True
    r_kicker.font.size = Pt(10)
    r_kicker.font.color.rgb = _COLOR_ACCENT

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(24)
    p_title.paragraph_format.space_after = Pt(12)
    r_title = p_title.add_run("MÉMOIRE TECHNIQUE")
    r_title.bold = True
    r_title.font.size = Pt(26)
    r_title.font.color.rgb = _COLOR_PRIMARY

    p_obj = doc.add_paragraph()
    p_obj.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_obj.paragraph_format.space_after = Pt(28)
    r_obj = p_obj.add_run(_clean(ctx.title or "Proposition technique"))
    r_obj.bold = True
    r_obj.font.size = Pt(13)
    r_obj.font.color.rgb = _COLOR_TEXT

    info_rows = [
        ["Entreprise soumissionnaire", company_name],
        ["Référence de la consultation", ctx.reference or "Non renseignée"],
        ["Maître d'Ouvrage", ctx.buyer or "Non renseigné"],
        ["Lieu / Région d'exécution", f"{ctx.execution_location or 'N/A'} ({ctx.region or 'N/A'})"],
        [
            "Délai d'exécution DCE",
            f"{ctx.execution_delay_days} jours" if ctx.execution_delay_days else "Non renseigné",
        ],
        ["Date limite de remise", ctx.submission_deadline or "Non renseignée"],
        [
            "Version du document",
            f"v{version_number}" + (f" — {version_label}" if version_label else ""),
        ],
        ["Date d'édition", generated_at.strftime("%d/%m/%Y %H:%M UTC")],
    ]
    _add_styled_table(doc, ["Champ", "Valeur"], info_rows)

    p_note = doc.add_paragraph()
    p_note.paragraph_format.space_before = Pt(18)
    p_note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_note = p_note.add_run(
        "Document généré avec traçabilité des sources documentaires — "
        "Les éventuels encadrés jaunes [INFORMATION MANQUANTE] doivent être complétés avant dépôt."
    )
    r_note.italic = True
    r_note.font.size = Pt(9)
    r_note.font.color.rgb = _COLOR_MUTED

    doc.add_page_break()


def _add_table_of_contents(doc: Document, ordered_sections: list[tuple[ProposalSectionKey, str]]) -> None:
    doc.add_heading("Sommaire", level=1)
    p_hint = doc.add_paragraph()
    r_hint = p_hint.add_run(
        "Sommaire automatique Word (clic droit → « Mettre à jour les champs » si les numéros de page n'apparaissent pas à l'ouverture) :"
    )
    r_hint.font.size = Pt(9)
    r_hint.font.italic = True
    r_hint.font.color.rgb = _COLOR_MUTED

    p_toc = doc.add_paragraph()
    _add_word_field(
        p_toc,
        'TOC \\o "1-3" \\h \\z \\u',
        "Sommaire dynamique généré à l'ouverture dans Microsoft Word / LibreOffice.",
    )

    # Plan statique propre en complément pour lisibilité immédiate dans tout lecteur
    plan_rows = [[f"{idx}", title] for idx, (_, title) in enumerate(ordered_sections, start=1)]
    _add_styled_table(doc, ["N°", "Section du Mémoire Technique"], plan_rows)
    doc.add_page_break()


def _add_verification_summary_section(doc: Document, report: VerificationReport) -> None:
    doc.add_heading("Synthèse de conformité et couverture des exigences DCE", level=1)

    kpi_rows = [
        ["Couverture des exigences Module B", f"{report.coverage_score:.1f} %"],
        ["Fidélité aux sources documentaires", f"{report.faithfulness_score:.1f} %"],
        [
            "Exigences couvertes / partielles / non couvertes",
            f"{len(report.covered_requirements)} / {len(report.partial_requirements)} / {len(report.uncovered_requirements)}",
        ],
        ["Informations manquantes signalées", str(len(report.missing_info))],
        ["Alertes / claims à vérifier", str(len(report.unsupported_claims))],
    ]
    _add_styled_table(doc, ["Indicateur qualité", "Valeur"], kpi_rows)

    all_reqs = (
        report.covered_requirements
        + report.partial_requirements
        + report.uncovered_requirements
    )
    if all_reqs:
        status_labels = {
            "covered": "Couverte",
            "partial": "Partielle",
            "uncovered": "Non couverte",
        }
        req_rows = [
            [
                r.requirement_id,
                status_labels.get(r.status, r.status),
                f"{r.source_file or 'DCE'} p.{r.source_page or '?'}",
                r.text[:140],
            ]
            for r in all_reqs[:30]
        ]
        _add_styled_table(doc, ["ID", "Statut", "Source DCE", "Exigence"], req_rows)

    if report.warnings:
        doc.add_heading("Points de vigilance avant soumission", level=2)
        for w in report.warnings[:12]:
            p = doc.add_paragraph(style="List Bullet")
            _add_formatted_runs(p, f"[{w.severity.upper()}] {w.message}")

    doc.add_page_break()


def _add_sources_appendix(doc: Document, sections: Iterable[GeneratedSection]) -> None:
    doc.add_page_break()
    doc.add_heading("Annexe — Traçabilité des sources documentaires", level=1)
    p_intro = doc.add_paragraph(
        "Tableau récapitulatif des documents d'entreprise cités dans le présent Mémoire Technique :"
    )
    p_intro.paragraph_format.space_after = Pt(6)

    rows: list[list[str]] = []
    seen: set[tuple[str, str, str]] = set()
    for sec in sections:
        cited_set = set(sec.cited_source_ids)
        for src in sec.available_sources:
            if src.citation_id not in cited_set:
                continue
            key = (sec.section_key, src.citation_id, src.chunk_uid)
            if key in seen:
                continue
            seen.add(key)
            pages = f"p.{src.page_start}" if src.page_start == src.page_end else f"pp.{src.page_start}-{src.page_end}"
            rows.append(
                [
                    sec.title,
                    f"[{src.citation_id}]",
                    f"{src.document_name} ({src.doc_type}, {pages})",
                    src.excerpt[:130],
                ]
            )

    if rows:
        _add_styled_table(doc, ["Section", "Citation", "Document source", "Extrait"], rows)
    else:
        doc.add_paragraph("Aucune source entreprise citée dans cette version.")


def build_proposal_docx(
    *,
    analysis: NormalizedDCEAnalysis,
    sections: dict[ProposalSectionKey, GeneratedSection],
    output_path: Path | str,
    company_name: str,
    version_number: int = 1,
    version_label: str | None = None,
    verification_report: VerificationReport | None = None,
    include_verification_summary: bool = True,
    generated_at: datetime | None = None,
) -> DocxExportResult:
    """Génère le fichier `.docx` complet sur disque et retourne `DocxExportResult`."""
    ts = generated_at or datetime.now(timezone.utc)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()
    _configure_styles_and_layout(doc)
    _enable_update_fields_on_open(doc)
    _configure_headers_and_footers(
        doc,
        reference=analysis.context.reference or "N/A",
        company_name=company_name,
    )

    # 1. Page de garde
    _add_cover_page(
        doc,
        analysis=analysis,
        company_name=company_name,
        version_number=version_number,
        version_label=version_label,
        generated_at=ts,
    )

    # Ordre officiel des sections présentes
    ordered_sections: list[tuple[ProposalSectionKey, str]] = [
        (key, sections[key].title if key in sections else title)
        for key, title in PROPOSAL_SECTIONS
        if key in sections
    ]

    # 2. Sommaire automatique
    _add_table_of_contents(doc, ordered_sections)

    # 3. Synthèse de conformité C.6 (optionnelle)
    if include_verification_summary and verification_report is not None:
        _add_verification_summary_section(doc, verification_report)

    # 4. Contenu des sections du Mémoire Technique
    total_missing = 0
    ordered_gen_sections: list[GeneratedSection] = []
    for idx, (key, title) in enumerate(ordered_sections, start=1):
        sec = sections[key]
        ordered_gen_sections.append(sec)
        total_missing += len(sec.missing_info)

        doc.add_heading(f"{idx}. {_clean(title)}", level=1)
        if sec.content_markdown.strip():
            _render_markdown_into_doc(doc, sec.content_markdown)
        else:
            p_empty = doc.add_paragraph(
                "[INFORMATION MANQUANTE : Cette section n'a pas encore été rédigée.]"
            )
            _set_paragraph_shading_and_border(p_empty, _HEX_WARN_BG, _HEX_WARN_BORDER)

    # 5. Annexe traçabilité des sources
    _add_sources_appendix(doc, ordered_gen_sections)

    doc.save(str(out))

    data = out.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()

    return DocxExportResult(
        file_path=str(out),
        filename=out.name,
        size_bytes=len(data),
        sha256=sha256,
        version_number=version_number,
        sections_included=len(ordered_gen_sections),
        missing_info_count=total_missing,
        generated_at=ts,
    )
