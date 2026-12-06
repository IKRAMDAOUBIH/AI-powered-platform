"""Lecteurs de BPU et Détail Estimatif (CSV, Excel XLSX, PDF, JSON)."""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable, Optional

import pdfplumber
from openpyxl import load_workbook

from module_D.schemas import DocumentBPU, LigneBPU


HEADER_ALIASES: dict[str, set[str]] = {
    "numero_prix": {
        "n prix", "no prix", "num prix", "numero prix", "numero", "num", "code", "article", "ref", "n°", "n° prix"
    },
    "designation": {
        "designation", "libelle", "description", "prestation", "ouvrage", "intitule", "article libelle"
    },
    "unite": {"unite", "u", "unit", "mesure"},
    "quantite": {"quantite", "qte", "qty", "quantites"},
    "prix_unitaire_ht": {
        "prix unitaire ht", "pu ht", "pu", "prix unitaire", "prix u ht", "prix ht", "tarif unitaire"
    },
    "montant_ht_declare": {
        "montant ht", "total ht", "montant total ht", "montant", "prix total ht", "montant estime"
    },
    "lot": {"lot", "nom lot", "section", "chapitre"},
    "categorie": {"categorie", "famille", "domaine", "secteur"},
    "cout_revient_unitaire": {"cout revient", "cout de revient", "cout unitaire", "debourse sec"},
    "tva_taux": {"tva", "taux tva", "tva %"},
}


def normalize_text(text: Any) -> str:
    """Normalise une chaîne (sans accents, minuscules, espaces nettoyés) pour le matching."""
    if text is None:
        return ""
    raw = str(text).strip().lower()
    decomposed = unicodedata.normalize("NFKD", raw)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", ascii_only)
    return re.sub(r"\s+", " ", cleaned).strip()


def parse_number(value: Any) -> Optional[float]:
    """Convertit un nombre texte (format FR/EN, espaces, devises) en float."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text or text in {"-", "—", "N/A", "na", "null", "None"}:
        return None

    # Retirer devises, pourcentages et espaces insécables
    text = re.sub(r"(?i)\b(mad|dh|eur|usd)\b", "", text)
    text = text.replace("€", "").replace("%", "").replace("\u00a0", "").replace(" ", "")

    # Gérer séparateur décimal virgule vs point
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")

    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return None
    return float(match.group(0))


def _map_headers(raw_headers: Iterable[Any]) -> dict[int, str]:
    """Associe chaque index de colonne d'un tableau à un champ standardisé."""
    mapping: dict[int, str] = {}
    used_fields: set[str] = set()

    for idx, header in enumerate(raw_headers):
        norm = normalize_text(header)
        if not norm:
            continue
        for field, aliases in HEADER_ALIASES.items():
            if field in used_fields:
                continue
            if norm in aliases or any(alias == norm for alias in aliases):
                mapping[idx] = field
                used_fields.add(field)
                break
        if idx not in mapping:
            # Correspondance partielle contrôlée en second passage
            for field, aliases in HEADER_ALIASES.items():
                if field in used_fields:
                    continue
                if any(len(alias) >= 4 and alias in norm for alias in aliases):
                    mapping[idx] = field
                    used_fields.add(field)
                    break

    return mapping


def _rows_to_lines(rows: list[list[Any]]) -> tuple[list[LigneBPU], list[str]]:
    """Transforme une matrice de lignes brutes en LigneBPU validées."""
    warnings: list[str] = []
    if not rows:
        return [], ["Le fichier ne contient aucune ligne exploitable."]

    # Chercher la première ligne ressemblant à un en-tête (au moins 2 colonnes reconnues)
    header_idx = -1
    col_map: dict[int, str] = {}
    for i, row in enumerate(rows[:15]):
        candidate = _map_headers(row)
        if "designation" in candidate.values() and len(candidate) >= 2:
            header_idx = i
            col_map = candidate
            break

    if header_idx == -1:
        return [], ["En-tête BPU/DQE introuvable (colonne 'Désignation' requise)."]

    lignes: list[LigneBPU] = []
    auto_idx = 1

    for row_num, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        if not row or all(cell is None or str(cell).strip() == "" for cell in row):
            continue

        record: dict[str, Any] = {}
        for idx, field in col_map.items():
            if idx < len(row):
                record[field] = row[idx]

        designation = str(record.get("designation") or "").strip()
        if not designation:
            continue

        # Ignorer les lignes de totaux récapitulatifs déjà présentes en bas de tableau
        norm_desig = normalize_text(designation)
        if norm_desig.startswith(("total", "sous total", "s total", "montant total", "tva")):
            continue

        quantite = parse_number(record.get("quantite"))
        if quantite is None:
            warnings.append(f"Ligne {row_num} ({designation[:30]}): quantité manquante, fixée à 0.")
            quantite = 0.0

        pu = parse_number(record.get("prix_unitaire_ht"))
        montant_declare = parse_number(record.get("montant_ht_declare"))
        cout_revient = parse_number(record.get("cout_revient_unitaire"))
        tva_taux = parse_number(record.get("tva_taux"))

        # Si le PU est manquant mais que montant déclaré & quantité existent, on déduit le PU
        if pu is None and montant_declare is not None and quantite > 0:
            pu = round(montant_declare / quantite, 4)

        num_prix = str(record.get("numero_prix") or "").strip() or f"L-{auto_idx:03d}"
        unite = str(record.get("unite") or "").strip() or "U"
        lot = str(record.get("lot") or "").strip() or "Lot principal"
        categorie = str(record.get("categorie") or "").strip() or "Général"

        lignes.append(
            LigneBPU(
                numero_prix=num_prix,
                designation=designation,
                unite=unite,
                quantite=max(0.0, quantite),
                prix_unitaire_ht=max(0.0, pu) if pu is not None else None,
                montant_ht_declare=max(0.0, montant_declare) if montant_declare is not None else None,
                lot=lot,
                categorie=categorie,
                cout_revient_unitaire=max(0.0, cout_revient) if cout_revient is not None else None,
                tva_taux=tva_taux,
            )
        )
        auto_idx += 1

    return lignes, warnings


def parse_csv_bytes(content: bytes, titre: str = "BPU CSV") -> DocumentBPU:
    """Lit un BPU/DQE au format CSV (détection automatique du séparateur `;`, `,`, `\t`)."""
    decoded = content.decode("utf-8-sig", errors="replace")
    sample = decoded[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ";" if sample.count(";") >= sample.count(",") else ","

    reader = csv.reader(io.StringIO(decoded), delimiter=delimiter)
    rows = [row for row in reader]
    lignes, warnings = _rows_to_lines(rows)
    return DocumentBPU(
        titre=titre,
        lignes=lignes,
        source_format="csv",
        avertissements_lecture=warnings,
    )


def parse_xlsx_bytes(content: bytes, titre: str = "BPU Excel") -> DocumentBPU:
    """Lit un BPU/DQE au format Excel (.xlsx) en parcourant les onglets."""
    wb = load_workbook(io.BytesIO(content), data_only=True)
    all_lines: list[LigneBPU] = []
    all_warnings: list[str] = []

    for sheet in wb.worksheets:
        rows = [list(r) for r in sheet.iter_rows(values_only=True)]
        lignes, warnings = _rows_to_lines(rows)
        if lignes:
            all_lines.extend(lignes)
            all_warnings.extend(warnings)

    if not all_lines and not all_warnings:
        all_warnings.append("Aucune ligne BPU valide trouvée dans le classeur Excel.")

    return DocumentBPU(
        titre=titre,
        lignes=all_lines,
        source_format="xlsx",
        avertissements_lecture=all_warnings,
    )


def parse_pdf_bytes(content: bytes, titre: str = "BPU PDF") -> DocumentBPU:
    """Extrait les tableaux BPU/DQE depuis un fichier PDF avec pdfplumber."""
    rows: list[list[Any]] = []
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables() or []
            for table in tables:
                for row in table:
                    if row:
                        rows.append([cell.replace("\n", " ").strip() if cell else "" for cell in row])

    lignes, warnings = _rows_to_lines(rows)
    return DocumentBPU(
        titre=titre,
        lignes=lignes,
        source_format="pdf",
        avertissements_lecture=warnings,
    )


def parse_json_bytes(content: bytes, titre: str = "BPU JSON") -> DocumentBPU:
    """Lit un BPU structuré au format JSON (DocumentBPU, liste de lignes, ou result.json Module B)."""
    payload = json.loads(content.decode("utf-8-sig"))
    if isinstance(payload, list):
        lignes = [LigneBPU(**item) for item in payload]
        return DocumentBPU(titre=titre, lignes=lignes, source_format="json")
    if isinstance(payload, dict) and ("detail_estimatif" in payload or "bpu" in payload):
        from module_D.integration_b import from_module_b_result

        doc, _ = from_module_b_result(payload, titre_defaut=titre)
        return doc
    doc = DocumentBPU(**payload)
    doc.source_format = "json"
    return doc


def parse_bpu_file(filename: str, content: bytes) -> DocumentBPU:
    """Détecte le format du fichier BPU/DQE et le convertit en DocumentBPU."""
    suffix = Path(filename).suffix.lower()
    stem = Path(filename).stem or "Devis importé"

    if suffix == ".csv":
        return parse_csv_bytes(content, titre=stem)
    if suffix in {".xlsx", ".xlsm"}:
        return parse_xlsx_bytes(content, titre=stem)
    if suffix == ".pdf":
        return parse_pdf_bytes(content, titre=stem)
    if suffix == ".json":
        return parse_json_bytes(content, titre=stem)

    raise ValueError(f"Format de fichier non supporté : '{suffix}'. Formats acceptés : .csv, .xlsx, .pdf, .json")
