"""Tests unitaires des parseurs BPU et Détail Estimatif (CSV, XLSX, PDF, JSON)."""

from pathlib import Path
import json
import pytest

from module_D.parsers import parse_bpu_file, parse_number


SAMPLES_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"


def test_parse_number_formats() -> None:
    assert parse_number("1 250,50 MAD") == 1250.50
    assert parse_number("2,500.75 €") == 2500.75
    assert parse_number("14.5") == 14.5
    assert parse_number("-") is None
    assert parse_number(None) is None


def test_parse_csv_sample() -> None:
    content = (SAMPLES_DIR / "bpu_exemple.csv").read_bytes()
    doc = parse_bpu_file("bpu_exemple.csv", content)
    assert doc.source_format == "csv"
    assert len(doc.lignes) == 7
    assert doc.lignes[0].numero_prix == "1.1"
    assert doc.lignes[0].quantite == 120.0
    assert doc.lignes[0].prix_unitaire_ht == 82.0


def test_parse_xlsx_bpu_and_dqe_samples() -> None:
    bpu_doc = parse_bpu_file("bpu_exemple.xlsx", (SAMPLES_DIR / "bpu_exemple.xlsx").read_bytes())
    assert bpu_doc.source_format == "xlsx"
    assert len(bpu_doc.lignes) == 7

    dqe_doc = parse_bpu_file(
        "detail_estimatif_exemple.xlsx",
        (SAMPLES_DIR / "detail_estimatif_exemple.xlsx").read_bytes(),
    )
    assert len(dqe_doc.lignes) == 7
    assert dqe_doc.lignes[0].montant_ht_declare == 9840.0


def test_parse_pdf_sample() -> None:
    content = (SAMPLES_DIR / "bpu_exemple.pdf").read_bytes()
    doc = parse_bpu_file("bpu_exemple.pdf", content)
    assert doc.source_format == "pdf"
    assert len(doc.lignes) == 7
    assert doc.lignes[1].quantite == 45.0
    assert doc.lignes[1].prix_unitaire_ht == 1280.0


def test_parse_json_list_and_unsupported_format() -> None:
    payload = json.dumps(
        [
            {
                "numero_prix": "A1",
                "designation": "Prestation test",
                "unite": "U",
                "quantite": 3,
                "prix_unitaire_ht": 100.0,
            }
        ]
    ).encode("utf-8")
    doc = parse_bpu_file("test.json", payload)
    assert len(doc.lignes) == 1
    assert doc.lignes[0].numero_prix == "A1"

    with pytest.raises(ValueError):
        parse_bpu_file("archive.zip", b"dummy")
