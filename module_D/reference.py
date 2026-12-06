"""Comparaison des prix du devis avec le référentiel des prix."""

from __future__ import annotations

import json
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

from module_D.config import ModuleDConfig, default_config
from module_D.parsers import normalize_text
from module_D.schemas import (
    ComparaisonLigneReference,
    LigneCalculee,
    PrixReference,
    ResultatComparaisonReference,
    StatutPrixReference,
)


class ReferencePriceRepository:
    """Accès au catalogue des prix de référence (JSON par défaut, substituable par PostgreSQL)."""

    def __init__(
        self,
        items: Optional[list[PrixReference]] = None,
        json_path: Optional[Path] = None,
        min_score: float = 0.55,
    ) -> None:
        self.min_score = min_score
        if items is not None:
            self._items = list(items)
        else:
            path = json_path or default_config.fichier_prix_reference
            self._items = self._load_from_json(path)

    @staticmethod
    def _load_from_json(path: Path) -> list[PrixReference]:
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return [PrixReference(**item) for item in data]

    def list_all(self) -> list[PrixReference]:
        """Retourne l'ensemble des prix de référence disponibles."""
        return list(self._items)

    def add_or_update(self, item: PrixReference) -> PrixReference:
        """Ajoute ou met à jour un prix de référence en mémoire."""
        for idx, existing in enumerate(self._items):
            if existing.code == item.code:
                self._items[idx] = item
                return item
        self._items.append(item)
        return item

    def find_best_match(self, designation: str, unite: str = "") -> tuple[Optional[PrixReference], float]:
        """Trouve le prix de référence le plus proche selon la désignation et l'unité."""
        norm_target = normalize_text(designation)
        norm_unit = normalize_text(unite)
        if not norm_target:
            return None, 0.0

        target_tokens = set(norm_target.split())
        best_item: Optional[PrixReference] = None
        best_score = 0.0

        for item in self._items:
            norm_ref = normalize_text(item.designation)
            ref_tokens = set(norm_ref.split())

            seq_score = SequenceMatcher(None, norm_target, norm_ref).ratio()
            union_size = len(target_tokens | ref_tokens) or 1
            jaccard = len(target_tokens & ref_tokens) / union_size

            score = 0.55 * seq_score + 0.45 * jaccard
            if norm_unit and normalize_text(item.unite) == norm_unit:
                score = min(1.0, score + 0.08)
            elif norm_unit and normalize_text(item.unite) != norm_unit:
                score *= 0.85

            if score > best_score:
                best_score = score
                best_item = item

        if best_item is None or best_score < self.min_score:
            return None, round(best_score, 4)
        return best_item, round(best_score, 4)


def _classify_price(
    pu: float,
    ref: PrixReference,
    ecart_pct: float,
    config: ModuleDConfig,
) -> StatutPrixReference:
    """Classe une ligne par rapport au prix de référence et aux bornes réglementaires."""
    if ecart_pct < config.seuil_offre_anormalement_basse_pct:
        return StatutPrixReference.PRIX_ANORMALEMENT_BAS
    if ecart_pct > config.seuil_offre_excessive_pct:
        return StatutPrixReference.PRIX_EXCESSIF

    min_ok = ref.prix_min_ht if ref.prix_min_ht is not None else ref.prix_reference_ht * 0.90
    max_ok = ref.prix_max_ht if ref.prix_max_ht is not None else ref.prix_reference_ht * 1.10

    if pu < min_ok:
        return StatutPrixReference.SOUS_EVALUE
    if pu > max_ok:
        return StatutPrixReference.SUR_EVALUE
    return StatutPrixReference.CONFORME


def compare_with_references(
    lignes: list[LigneCalculee],
    repo: ReferencePriceRepository,
    config: ModuleDConfig = default_config,
) -> ResultatComparaisonReference:
    """Compare chaque ligne chiffrée au référentiel et agrège les écarts."""
    comparaisons: list[ComparaisonLigneReference] = []
    total_devis_compare = 0.0
    total_ref_compare = 0.0
    total_devis_global = 0.0

    counts = {s: 0 for s in StatutPrixReference}

    for ligne in lignes:
        total_devis_global += ligne.montant_ht
        ref, score = repo.find_best_match(ligne.designation, ligne.unite)

        if ref is None or ref.prix_reference_ht <= 0:
            statut = StatutPrixReference.NON_REFERENCE
            counts[statut] += 1
            comparaisons.append(
                ComparaisonLigneReference(
                    numero_prix=ligne.numero_prix,
                    designation=ligne.designation,
                    unite=ligne.unite,
                    quantite=ligne.quantite,
                    prix_unitaire_ht=ligne.prix_unitaire_ht,
                    reference_trouvee=False,
                    score_correspondance=score,
                    statut=statut,
                )
            )
            continue

        ecart_unitaire = round(ligne.prix_unitaire_ht - ref.prix_reference_ht, 4)
        ecart_pct = round((ecart_unitaire / ref.prix_reference_ht) * 100.0, 2)
        ecart_total = round(ecart_unitaire * ligne.quantite, 2)
        statut = _classify_price(ligne.prix_unitaire_ht, ref, ecart_pct, config)
        counts[statut] += 1

        total_devis_compare += ligne.montant_ht
        total_ref_compare += round(ref.prix_reference_ht * ligne.quantite, 2)

        comparaisons.append(
            ComparaisonLigneReference(
                numero_prix=ligne.numero_prix,
                designation=ligne.designation,
                unite=ligne.unite,
                quantite=ligne.quantite,
                prix_unitaire_ht=ligne.prix_unitaire_ht,
                prix_reference_ht=ref.prix_reference_ht,
                code_reference=ref.code,
                designation_reference=ref.designation,
                reference_trouvee=True,
                score_correspondance=score,
                ecart_unitaire_ht=ecart_unitaire,
                ecart_pourcentage=ecart_pct,
                ecart_total_ht=ecart_total,
                statut=statut,
            )
        )

    ecart_global_ht = round(total_devis_compare - total_ref_compare, 2)
    ecart_global_pct: Optional[float] = None
    if total_ref_compare > 0:
        ecart_global_pct = round((ecart_global_ht / total_ref_compare) * 100.0, 2)

    return ResultatComparaisonReference(
        lignes=comparaisons,
        total_devis_ht=round(total_devis_global, 2),
        total_reference_compare_ht=round(total_ref_compare, 2),
        ecart_global_ht=ecart_global_ht,
        ecart_global_pct=ecart_global_pct,
        nb_conformes=counts[StatutPrixReference.CONFORME],
        nb_sous_evalues=counts[StatutPrixReference.SOUS_EVALUE],
        nb_sur_evalues=counts[StatutPrixReference.SUR_EVALUE],
        nb_anormalement_bas=counts[StatutPrixReference.PRIX_ANORMALEMENT_BAS],
        nb_excessifs=counts[StatutPrixReference.PRIX_EXCESSIF],
        nb_non_references=counts[StatutPrixReference.NON_REFERENCE],
    )
