"""E.5 — Rapport de conformité en DOCX (python-docx) et PDF (ReportLab)."""
from __future__ import annotations

import io
from datetime import date

from docx import Document
from docx.shared import Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from feuille_route import Etape
from schemas import LigneChecklist, RapportConformite

LIBELLES = {"conforme": "Conforme", "a_corriger": "À corriger", "manquante": "Manquante", "a_verifier": "À vérifier"}
COULEURS = {"conforme": "2E7D32", "a_corriger": "E65100", "manquante": "C62828", "a_verifier": "616161"}
ENTETES = ["Pièce exigée", "Enveloppe", "Statut", "Motif", "Source DCE"]


def _source(l: LigneChecklist) -> str:
    p = l.piece
    return f"p. {p.source_page}" if p.source_page else "—"


def _lignes_tableau(lignes: list[LigneChecklist]) -> list[list[str]]:
    return [[l.piece.intitule_dce[:140], l.piece.dossier, LIBELLES[l.statut], l.motif, _source(l)] for l in lignes]


def _resume_txt(r: RapportConformite) -> str:
    return " · ".join(f"{LIBELLES[k]} : {v}" for k, v in sorted(r.resume.items()))


def generer_docx(r: RapportConformite, etapes: list[Etape]) -> bytes:
    doc = Document()
    doc.add_heading("Rapport de conformité du dossier de candidature", 0)
    doc.add_paragraph(f"Appel d'offres : {r.reference or '—'}")
    doc.add_paragraph(f"Date limite de remise : {r.date_limite_remise or 'inconnue'}")
    doc.add_paragraph(f"Édité le {date.today().isoformat()} — référentiel {r.version_referentiel}")
    doc.add_paragraph(f"Résumé (pièces à déposer) : {_resume_txt(r)}")

    def tableau(titre, lignes):
        doc.add_heading(titre, 1)
        if not lignes:
            doc.add_paragraph("Aucune pièce.")
            return
        t = doc.add_table(rows=1, cols=len(ENTETES))
        t.style = "Light Grid Accent 1"
        for i, h in enumerate(ENTETES):
            t.rows[0].cells[i].text = h
        for l, ligne in zip(lignes, _lignes_tableau(lignes)):
            cells = t.add_row().cells
            for i, val in enumerate(ligne):
                cells[i].text = val
            run = cells[2].paragraphs[0].runs[0]
            run.bold = True
            run.font.color.rgb = RGBColor.from_string(COULEURS[l.statut])
            for c in cells:
                for p in c.paragraphs:
                    for rn in p.runs:
                        rn.font.size = Pt(8)

    tableau("Pièces à déposer", r.lignes_depot)
    tableau("Pièces exigées de l'attributaire uniquement", r.lignes_attributaire)
    doc.add_heading("Feuille de route de dépôt", 1)
    for e in etapes:
        ech = f" — avant le {e.echeance}" if e.echeance else ""
        alerte = " ⚠ DÉLAI INSUFFISANT" if e.faisable is False else ""
        doc.add_paragraph(f"{e.ordre}. {e.titre}{ech}{alerte}", style="List Number")
        if e.detail:
            doc.add_paragraph(e.detail)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generer_pdf(r: RapportConformite, etapes: list[Etape]) -> bytes:
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    st = getSampleStyleSheet()
    petit = st["BodyText"].clone("petit", fontSize=7.5, leading=9)
    elems = [Paragraph("Rapport de conformité du dossier de candidature", st["Title"]),
             Paragraph(f"Appel d'offres : {r.reference or '—'} — date limite : {r.date_limite_remise or 'inconnue'}", st["BodyText"]),
             Paragraph(f"Résumé : {_resume_txt(r)}", st["BodyText"]), Spacer(1, 8)]

    def tableau(titre, lignes):
        elems.append(Paragraph(titre, st["Heading2"]))
        if not lignes:
            elems.append(Paragraph("Aucune pièce.", st["BodyText"]))
            return
        data = [ENTETES] + [[Paragraph(c, petit) for c in row] for row in _lignes_tableau(lignes)]
        t = Table(data, colWidths=[250, 80, 60, 330, 50], repeatRows=1)
        style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
                 ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, 0), 8),
                 ("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        for i, l in enumerate(lignes, start=1):
            style.append(("BACKGROUND", (2, i), (2, i), colors.HexColor("#" + COULEURS[l.statut])))
            style.append(("TEXTCOLOR", (2, i), (2, i), colors.white))
        t.setStyle(TableStyle(style))
        elems.extend([t, Spacer(1, 10)])

    tableau("Pièces à déposer", r.lignes_depot)
    tableau("Pièces exigées de l'attributaire uniquement", r.lignes_attributaire)
    elems.append(Paragraph("Feuille de route de dépôt", st["Heading2"]))
    for e in etapes:
        ech = f" — avant le {e.echeance}" if e.echeance else ""
        alerte = " <b>[DÉLAI INSUFFISANT]</b>" if e.faisable is False else ""
        elems.append(Paragraph(f"{e.ordre}. {e.titre}{ech}{alerte}", st["BodyText"]))
        if e.detail:
            elems.append(Paragraph(e.detail, petit))
    pdf.build(elems)
    return buf.getvalue()
