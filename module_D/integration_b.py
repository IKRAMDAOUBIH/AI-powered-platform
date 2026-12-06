"""Adaptateur d'intégration directe avec les sorties du Module B (Analyse DCE)."""

from __future__ import annotations

from typing import Any, Optional

from module_D.schemas import DocumentBPU, LigneBPU


def _unwrap_sourced(field: Any) -> tuple[Any, str]:
    """Extrait la valeur et l'éventuel extrait d'un champ Sourced[T] de Module B."""
    if isinstance(field, dict) and "value" in field:
        return field.get("value"), str(field.get("excerpt") or "")
    return field, ""


def extract_estimation_ht_from_module_b(payload: dict[str, Any], tva_taux: float = 20.0) -> Optional[float]:
    """Récupère l'estimation acheteur HT depuis `estimation_mad` de Module B."""
    val, excerpt = _unwrap_sourced(payload.get("estimation_mad"))
    if val is None:
        return None
    montant = float(val)
    if "ttc" in excerpt.lower():
        return round(montant / (1.0 + tva_taux / 100.0), 2)
    return round(montant, 2)


def from_module_b_result(
    payload: dict[str, Any],
    titre_defaut: str = "Devis DCE (Module B)",
    tva_taux_defaut: float = 20.0,
) -> tuple[DocumentBPU, Optional[float]]:
    """Convertit un `result.json` de Module B en `DocumentBPU` + estimation HT."""
    objet_val, _ = _unwrap_sourced(payload.get("objet"))
    ref_val, _ = _unwrap_sourced(payload.get("reference"))
    titre = str(objet_val or ref_val or titre_defaut).strip()

    bpu_rows = payload.get("bpu") or []
    de_raw = payload.get("detail_estimatif")
    de_rows = de_raw.get("lignes", []) if isinstance(de_raw, dict) else (de_raw or [])

    # Indexer le BPU par numéro pour compléter d'éventuels prix manquants dans le détail estimatif
    bpu_by_num: dict[str, dict[str, Any]] = {}
    for row in bpu_rows:
        num = str(row.get("numero") or row.get("numero_prix") or "").strip()
        if num:
            bpu_by_num[num] = row

    source_rows = de_rows if de_rows else bpu_rows
    lignes: list[LigneBPU] = []

    for idx, row in enumerate(source_rows, start=1):
        num = str(row.get("numero") or row.get("numero_prix") or f"L-{idx:03d}").strip()
        designation = str(row.get("designation") or "").strip()
        if not designation:
            continue

        bpu_match = bpu_by_num.get(num, {})
        quantite = row.get("quantite")
        if quantite is None:
            quantite = bpu_match.get("quantite")

        prix_unitaire = row.get("prix_unitaire", row.get("prix_unitaire_ht"))
        if prix_unitaire is None:
            prix_unitaire = bpu_match.get("prix_unitaire", bpu_match.get("prix_unitaire_ht"))

        montant_ht = row.get("montant_ht", row.get("montant_ht_declare"))
        if montant_ht is None:
            montant_ht = bpu_match.get("montant_ht", bpu_match.get("montant_ht_declare"))

        lignes.append(
            LigneBPU(
                numero_prix=num,
                designation=designation,
                unite=row.get("unite") or bpu_match.get("unite") or "U",
                quantite=quantite if quantite is not None else 0.0,
                prix_unitaire_ht=prix_unitaire,
                montant_ht_declare=montant_ht,
                lot=row.get("lot") or "Lot principal",
                categorie=row.get("categorie") or "Général",
                page=row.get("page") or bpu_match.get("page"),
                file=row.get("file") or bpu_match.get("file"),
            )
        )

    estimation_ht = extract_estimation_ht_from_module_b(payload, tva_taux=tva_taux_defaut)
    doc = DocumentBPU(
        titre=titre,
        devise="MAD",
        tva_taux_defaut=tva_taux_defaut,
        lignes=lignes,
        source_format="module_b_json",
    )
    return doc, estimation_ht
