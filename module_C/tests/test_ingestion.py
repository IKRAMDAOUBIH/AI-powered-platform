"""Tests unitaires et bout-en-bout du sous-module C.1 (collecte et prétraitement)."""

from __future__ import annotations

from pathlib import Path

import pytest

from module_C.ingestion import (
    DocumentValidationError,
    anonymize_text,
    classify_document,
    extract_document,
    preprocess_document,
    validate_document_file,
)


# ---------------------------------------------------------------------------
# Validation de fichiers
# ---------------------------------------------------------------------------


def test_validate_rejects_unsupported_extension(tmp_path: Path):
    f = tmp_path / "script.exe"
    f.write_bytes(b"MZ12345")
    with pytest.raises(DocumentValidationError, match="Format non supporté"):
        validate_document_file(f)


def test_validate_rejects_empty_file(tmp_path: Path):
    f = tmp_path / "vide.pdf"
    f.write_bytes(b"")
    with pytest.raises(DocumentValidationError, match="vide"):
        validate_document_file(f)


def test_validate_rejects_spoofed_magic_bytes(tmp_path: Path):
    f = tmp_path / "faux.pdf"
    f.write_text("Ceci n'est pas un PDF", encoding="utf-8")
    with pytest.raises(DocumentValidationError, match="ne correspond pas au format"):
        validate_document_file(f)


def test_validate_rejects_oversized_file(sample_materiel_pdf: Path):
    with pytest.raises(DocumentValidationError, match="trop volumineux"):
        validate_document_file(sample_materiel_pdf, max_file_bytes=100)


# ---------------------------------------------------------------------------
# Extraction PDF & DOCX
# ---------------------------------------------------------------------------


def test_extract_docx_preserves_headings_and_tables(sample_cv_docx: Path):
    out = extract_document(sample_cv_docx)
    assert out.extension == ".docx"
    assert len(out.sha256) == 64
    assert len(out.pages) == 1
    page = out.pages[0]
    assert page.page == 1
    assert page.method == "docx"
    assert "# Curriculum Vitae" in page.text
    assert "## Expériences professionnelles" in page.text
    assert len(page.tables) == 1
    assert "| Année | Projet | Contact |" in page.text


def test_extract_pdf_reads_native_text_and_metadata(sample_materiel_pdf: Path):
    out = extract_document(sample_materiel_pdf)
    assert out.extension == ".pdf"
    assert len(out.pages) == 1
    assert out.pages[0].method == "native"
    assert "PEHD" in out.pages[0].text
    assert out.doc_title_hint == "Parc Matériel et Équipements Techniques 2025"


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("filename", "text", "expected"),
    [
        ("CV_Ingenieur.pdf", "Curriculum Vitae. Formation académique. Expériences professionnelles.", "cv"),
        (
            "Attestation_MOA.pdf",
            "Attestation de bonne exécution délivrée par le maître d'ouvrage. Montant du marché : 4 000 000 MAD. Réception définitive.",
            "reference_projet",
        ),
        (
            "Liste_Materiel.docx",
            "Parc matériel et équipements techniques. Engins et véhicules utilitaires avec immatriculation.",
            "materiel",
        ),
        (
            "Organigramme_RH.pdf",
            "Organigramme et effectif global des ressources humaines. Déclaration CNSS.",
            "rh",
        ),
        (
            "PAQ_HSE.docx",
            "Plan d'assurance qualité (PAQ), mode opératoire et plan HSE de management des risques.",
            "methodologie",
        ),
        (
            "Certificat_ISO9001.pdf",
            "Certificat de qualification et classification. Entreprise certifiée ISO 9001. Agrément ministériel.",
            "certification",
        ),
        (
            "Memoire_Technique_Lot3.docx",
            "Mémoire technique. Compréhension du besoin, méthodologie d'exécution et planning prévisionnel.",
            "memoire_technique",
        ),
        (
            "Notes_diverses.docx",
            "Bonjour, voici quelques remarques générales sans catégorie précise.",
            "autre",
        ),
    ],
)
def test_classify_document_categories(filename: str, text: str, expected: str):
    res = classify_document(text, filename=filename)
    assert res.doc_type == expected
    assert res.overridden is False


def test_classify_document_manual_override():
    res = classify_document("Texte quelconque", filename="doc.pdf", override_doc_type="materiel")
    assert res.doc_type == "materiel"
    assert res.confidence == 1.0
    assert res.overridden is True


# ---------------------------------------------------------------------------
# Anonymisation PII marocaines
# ---------------------------------------------------------------------------


def test_anonymize_masks_moroccan_pii_and_keeps_name_by_default():
    sample = (
        "Nom et prénom : Karim Benali\n"
        "Diplôme : Ingénieur d'État (12 ans d'expérience)\n"
        "Date de naissance : 14/05/1989\n"
        "CIN : AB452819\n"
        "CNSS : 184562903\n"
        "Téléphone : +212 6 61 23 45 67 ou 0661234567\n"
        "Email : karim.benali@exemple.ma\n"
        "Adresse personnelle : 24 Rue des Orangers, Agdal, Rabat\n"
        "RIB : 230 810 0123456789012345 12\n"
        "IBAN : MA64 0115 1900 0001 2050 0053 4921\n"
    )
    cleaned, counts = anonymize_text(sample, mask_names=False)

    # PII masquées
    assert "karim.benali@exemple.ma" not in cleaned
    assert "AB452819" not in cleaned
    assert "184562903" not in cleaned
    assert "61 23 45 67" not in cleaned
    assert "0661234567" not in cleaned
    assert "14/05/1989" not in cleaned
    assert "Rue des Orangers" not in cleaned
    assert "0123456789012345" not in cleaned
    assert "MA64" not in cleaned

    # Jetons présents
    assert "[EMAIL]" in cleaned
    assert "[CIN]" in cleaned
    assert "[CNSS]" in cleaned
    assert "[TELEPHONE]" in cleaned
    assert "[DATE_NAISSANCE]" in cleaned
    assert "[ADRESSE]" in cleaned
    assert "[RIB]" in cleaned

    # Nom et qualifications préservés par défaut
    assert "Karim Benali" in cleaned
    assert "Ingénieur d'État" in cleaned
    assert counts["email"] == 1
    assert counts["cin"] == 1
    assert counts["telephone"] == 2


def test_anonymize_strict_mask_names():
    cleaned, counts = anonymize_text("Nom et prénom : Karim Benali\nPoste : Chef de projet", mask_names=True)
    assert "Karim Benali" not in cleaned
    assert "[NOM_INTERVENANT]" in cleaned
    assert "Chef de projet" in cleaned
    assert counts["nom"] == 1


# ---------------------------------------------------------------------------
# Pipeline complet C.1
# ---------------------------------------------------------------------------


def test_preprocess_cv_auto_anonymizes_text_and_tables(sample_cv_docx: Path):
    doc = preprocess_document(sample_cv_docx, company_id=7)

    assert doc.company_id == 7
    assert doc.classification.doc_type == "cv"
    assert doc.anonymization.enabled is True
    assert doc.anonymization.total_masked >= 6
    assert doc.metadata.file_extension == ".docx"
    assert doc.metadata.language == "fr"
    assert "ISO 9001" in doc.metadata.certifications_mentioned
    assert 2023 in doc.metadata.years_mentioned
    assert doc.metadata.table_count == 1

    # Vérifie que les tableaux ont aussi été anonymisés
    cell_contact = doc.pages[0].tables[0][1][2]
    assert "0661234567" not in cell_contact
    assert "karim.benali@" not in cell_contact
    assert "[TELEPHONE]" in cell_contact
    assert "[EMAIL]" in cell_contact
    # Nom et diplôme conservés
    assert "Karim Benali" in doc.full_text
    assert "Ingénieur d'État" in doc.full_text


def test_preprocess_materiel_pdf_keeps_non_cv_unmasked_by_default(sample_materiel_pdf: Path):
    doc = preprocess_document(sample_materiel_pdf, company_id=7)

    assert doc.classification.doc_type == "materiel"
    assert doc.anonymization.enabled is False
    assert doc.metadata.title == "Parc Matériel et Équipements Techniques 2025"
    assert "ISO 9001" in doc.metadata.certifications_mentioned
    assert "ISO 45001" in doc.metadata.certifications_mentioned
    assert 2025 in doc.metadata.years_mentioned


def test_preprocess_reference_docx(sample_reference_docx: Path):
    doc = preprocess_document(sample_reference_docx)
    assert doc.classification.doc_type == "reference_projet"
    assert doc.anonymization.enabled is False
    assert "ISO 9001:2015" in doc.metadata.certifications_mentioned
    assert 2024 in doc.metadata.years_mentioned


# ---------------------------------------------------------------------------
# Cas limites : multi-pages, PDF scanné, tableaux PDF, faux positifs PII, vrai DOCX du dépôt
# ---------------------------------------------------------------------------


def test_multipage_pdf_with_blank_scanned_page_warns(tmp_path: Path):
    """Vérifie la pagination PDF multi-pages et l'alerte sur page scannée/sans texte natif."""
    import fitz

    pdf_path = tmp_path / "Multipage_Methodologie.pdf"
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((50, 60), "MÉTHODOLOGIE D'EXÉCUTION\n" + ("Mode opératoire détaillé des travaux. " * 10))
    doc.new_page()  # page 2 vide (simule un scan sans couche texte)
    p3 = doc.new_page()
    p3.insert_text((50, 60), "Plan HSE et contrôle qualité sur chantier. " * 10)
    doc.save(str(pdf_path))
    doc.close()

    res = preprocess_document(pdf_path)
    assert res.metadata.page_count == 3
    assert [p.page for p in res.pages] == [1, 2, 3]
    assert res.pages[1].text == ""
    assert any("pages 2" in w and "scanné" in w for w in res.warnings)
    assert res.classification.doc_type == "methodologie"


def test_multipage_docx_logical_pagination(tmp_path: Path):
    """Vérifie qu'un DOCX long (> 3500 car.) est découpé en plusieurs pages logiques sans perte."""
    from docx import Document

    path = tmp_path / "Long_Memoire_Technique.docx"
    d = Document()
    d.add_heading("Mémoire technique complet", level=1)
    for i in range(1, 25):
        d.add_paragraph(
            f"Paragraphe {i} : Compréhension du besoin, méthodologie d'exécution et planning prévisionnel "
            f"pour le lot fluides avec contrôle qualité continu et suivi hebdomadaire du chantier."
        )
    d.save(str(path))

    res = preprocess_document(path)
    assert res.metadata.page_count >= 2
    assert [p.page for p in res.pages] == list(range(1, res.metadata.page_count + 1))
    assert "Paragraphe 1 :" in res.pages[0].text
    assert "Paragraphe 24 :" in res.pages[-1].text


def test_pdf_table_extraction_with_pdfplumber(tmp_path: Path):
    """Vérifie qu'un tableau tracé dans un PDF est extrait dans `page.tables`."""
    import fitz

    path = tmp_path / "Tableau_Materiel.pdf"
    doc = fitz.open()
    page = doc.new_page()
    # Dessine une grille 2x2 réelle lisible par pdfplumber
    xs = [50, 250, 450]
    ys = [50, 80, 110]
    for y in ys:
        page.draw_line((xs[0], y), (xs[-1], y))
    for x in xs:
        page.draw_line((x, ys[0]), (x, ys[-1]))
    page.insert_text((60, 70), "Equipement")
    page.insert_text((260, 70), "Quantite")
    page.insert_text((60, 100), "Pompe epreuve")
    page.insert_text((260, 100), "3")
    page.insert_text((50, 150), "Parc materiel et equipements techniques de l'entreprise.")
    doc.save(str(path))
    doc.close()

    res = preprocess_document(path)
    assert res.metadata.table_count >= 1
    flat = " ".join(" ".join(row) for tbl in res.pages[0].tables for row in tbl)
    assert "Pompe" in flat


def test_anonymize_no_false_positives_on_procurement_numbers():
    """S'assure que l'anonymisation ne casse aucun chiffre métier (budget, norme, référence, DN)."""
    business_text = (
        "Marché n° 008/2026 — Estimation TTC : 15 186 656,40 MAD. "
        "Caution provisoire : 227 800,00 DH. Délai : 480 jours. "
        "Tuyauterie PEHD PN 16 DN 75 à 90, certification ISO 9001:2015 et NM 05.6.046. "
        "Téléphone fixe standard : 05 37 77 12 34 et mobile : 07-00-11-22-33."
    )
    cleaned, counts = anonymize_text(business_text)

    # Tous les chiffres métier doivent rester intacts
    assert "008/2026" in cleaned
    assert "15 186 656,40 MAD" in cleaned
    assert "227 800,00 DH" in cleaned
    assert "480 jours" in cleaned
    assert "PEHD PN 16 DN 75" in cleaned
    assert "ISO 9001:2015" in cleaned
    assert "NM 05.6.046" in cleaned

    # Seuls les 2 numéros de téléphone (fixe 05 + mobile 07) doivent être masqués
    assert "05 37 77 12 34" not in cleaned
    assert "07-00-11-22-33" not in cleaned
    assert counts == {"telephone": 2}


def test_language_detection_arabic_and_mixed():
    from module_C.ingestion.metadata import detect_language

    ar_text = "دفتر الشروط الخاصة بمشروع بناء وتجهيز المركز الثقافي بمدينة الرباط مع الالتزام بكافة المعايير التقنية والجودة والسلامة المهنية " * 3
    fr_text = "Le présent marché concerne les travaux de plomberie et climatisation pour le projet technique de l'entreprise. " * 3
    assert detect_language(ar_text) == "ar"
    assert detect_language(fr_text) == "fr"
    assert detect_language(ar_text + "\n" + fr_text) == "mixed"
    assert detect_language("ok") == "unknown"


def test_preprocess_real_repo_docx_from_module_b():
    """Teste C.1 sur un vrai fichier DOCX existant dans le dépôt (`module_B/exemples/agora_rabat/synthese.docx`)."""
    from module_C.tests.conftest import REPO_ROOT

    real_docx = REPO_ROOT / "module_B" / "exemples" / "agora_rabat" / "synthese.docx"
    assert real_docx.is_file()

    res = preprocess_document(real_docx)
    assert res.metadata.page_count >= 1
    assert res.metadata.word_count > 100
    assert res.metadata.language == "fr"
    assert "008/2026" in res.full_text
    assert "Académie du Royaume du Maroc" in res.full_text


def test_scanned_image_only_pdf_with_real_tesseract_ocr(tmp_path: Path):
    """Crée un vrai PDF scanné (image pure, 0 texte natif) et vérifie l'extraction OCR Tesseract."""
    import fitz

    from module_C.config import ModuleCSettings
    from module_C.ingestion.extract import _find_tesseract_exe

    if not _find_tesseract_exe():
        pytest.skip("Tesseract non installé sur cette machine")

    # 1. Génère une image raster à partir d'un texte puis l'intègre comme seule image d'un PDF
    src_doc = fitz.open()
    src_page = src_doc.new_page(width=595, height=400)
    src_page.insert_text(
        (40, 80),
        "ATTESTATION DE BONNE EXECUTION\n"
        "Maitre ouvrage : Ministere de Equipement\n"
        "Montant du marche : 4 500 000 MAD\n"
        "Reception definitive sans reserve ISO 9001\n",
        fontsize=18,
    )
    img_bytes = src_page.get_pixmap(dpi=220).tobytes("png")
    src_doc.close()

    scanned_pdf = tmp_path / "Attestation_Scannee_2025.pdf"
    scan_doc = fitz.open()
    p = scan_doc.new_page(width=595, height=400)
    p.insert_image(p.rect, stream=img_bytes)
    scan_doc.save(str(scanned_pdf))
    scan_doc.close()

    # Vérifie d'abord qu'il n'y a bien AUCUN texte natif dans ce PDF
    with fitz.open(str(scanned_pdf)) as check_doc:
        assert check_doc[0].get_text("text").strip() == ""

    # 2. Exécute C.1 avec OCR activé
    res = preprocess_document(
        scanned_pdf,
        settings=ModuleCSettings(enable_ocr_fallback=True),
    )
    assert res.pages[0].method == "ocr"
    text_upper = res.full_text.upper()
    assert "ATTESTATION" in text_upper
    assert "ISO 9001" in text_upper or "ISO" in text_upper
    assert res.classification.doc_type == "reference_projet"


