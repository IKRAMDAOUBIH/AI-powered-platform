"""Fixtures communes pour les tests du Module C (fichiers DOCX et PDF réels générés à la volée)."""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF
import pytest
from docx import Document

REPO_ROOT = Path(__file__).resolve().parents[2]
AGORA_RESULT_JSON = REPO_ROOT / "module_B" / "exemples" / "agora_rabat" / "result.json"


@pytest.fixture()
def sample_cv_docx(tmp_path: Path) -> Path:
    """Crée un vrai fichier DOCX de CV marocain (données 100 % fictives)."""
    path = tmp_path / "CV_Chef_Projet_Fluides.docx"
    doc = Document()
    doc.core_properties.title = "Curriculum Vitae – Karim Benali"
    doc.add_heading("Curriculum Vitae", level=1)
    doc.add_paragraph("Nom et prénom : Karim Benali")
    doc.add_paragraph("Poste proposé : Chef de projet Génie Climatique et Fluides (12 ans d'expérience)")
    doc.add_paragraph("Diplôme : Ingénieur d'État en Génie Énergétique – EMI Rabat (2013)")
    doc.add_paragraph("Date de naissance : 14/05/1989")
    doc.add_paragraph("CIN : AB452819")
    doc.add_paragraph("CNSS : 184562903")
    doc.add_paragraph("Téléphone : +212 6 61 23 45 67")
    doc.add_paragraph("Email : karim.benali@exemple-fictif.ma")
    doc.add_paragraph("Adresse personnelle : 24 Rue des Orangers, Agdal, Rabat")
    doc.add_paragraph("RIB : 230 810 0123456789012345 12")
    doc.add_heading("Expériences professionnelles", level=2)
    tbl = doc.add_table(rows=2, cols=3)
    tbl.rows[0].cells[0].text = "Année"
    tbl.rows[0].cells[1].text = "Projet"
    tbl.rows[0].cells[2].text = "Contact"
    tbl.rows[1].cells[0].text = "2023"
    tbl.rows[1].cells[1].text = "Installation CVC et plomberie – Centre culturel (certification ISO 9001)"
    tbl.rows[1].cells[2].text = "0661234567 / karim.benali@exemple-fictif.ma"
    doc.save(str(path))
    return path


@pytest.fixture()
def sample_materiel_pdf(tmp_path: Path) -> Path:
    """Crée un vrai fichier PDF de liste de moyens matériels (données 100 % fictives)."""
    path = tmp_path / "Liste_Parc_Materiel_2025.pdf"
    doc = fitz.open()
    page = doc.new_page()
    content = (
        "PARC MATERIEL ET EQUIPEMENTS TECHNIQUES\n\n"
        "Entreprise : Atlas Fluides Ingenierie (FICTIF)\n"
        "Mise a jour : 2025\n\n"
        "Moyens materiels disponibles en propriete :\n"
        "- 2 postes de soudure PEHD par electrofusion (ref. GF-2022)\n"
        "- 3 pompes d'epreuve hydraulique 40 bars avec manometre etalonne\n"
        "- 2 vehicules utilitaires immatriculation 12345-A-1\n"
        "- Outillage electroportatif complet et analyseurs de combustion\n"
        "Conformite controle qualite ISO 9001 et ISO 45001.\n"
    )
    page.insert_text((50, 60), content, fontsize=11)
    doc.set_metadata({"title": "Parc Matériel et Équipements Techniques 2025"})
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture()
def sample_reference_docx(tmp_path: Path) -> Path:
    """Crée un vrai fichier DOCX d'attestation de référence projet (données 100 % fictives)."""
    path = tmp_path / "Attestation_Reference_CHU_2024.docx"
    doc = Document()
    doc.add_heading("Attestation de bonne exécution", level=1)
    doc.add_paragraph("Maître d'ouvrage : Centre Hospitalier Régional (FICTIF)")
    doc.add_paragraph("Objet : Travaux de plomberie sanitaire, climatisation et désenfumage (Lot Fluides)")
    doc.add_paragraph("Montant du marché TTC : 12 450 000,00 MAD")
    doc.add_paragraph("Réception provisoire prononcée le 15/11/2024 sans réserve.")
    doc.add_paragraph("Les prestations ont été exécutées conformément au CPS et aux normes ISO 9001:2015.")
    doc.save(str(path))
    return path
