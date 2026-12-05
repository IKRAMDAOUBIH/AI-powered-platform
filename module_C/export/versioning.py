"""Gestionnaire autonome d'historique des versions d'un Mémoire Technique (C.7).

Utilisé par `module_C/` en mode autonome (tests / CLI) et sert de modèle de contrat
pour la table PostgreSQL `proposal_versions` de M7 (Phase 10).
"""

from __future__ import annotations

import json
from pathlib import Path

from module_C.export.docx_builder import build_proposal_docx
from module_C.schemas import (
    GeneratedSection,
    NormalizedDCEAnalysis,
    ProposalSectionKey,
    ProposalVersionSnapshot,
    VerificationReport,
)


class LocalVersionManager:
    """Persiste chaque version (`vN.json` + `vN.docx`) dans un dossier dédié."""

    def __init__(self, base_dir: Path | str) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _version_json_path(self, version_number: int) -> Path:
        return self.base_dir / f"v{version_number}.json"

    def _version_docx_path(self, version_number: int, filename_prefix: str = "memoire_technique") -> Path:
        return self.base_dir / f"{filename_prefix}_v{version_number}.docx"

    def list_versions(self) -> list[ProposalVersionSnapshot]:
        snapshots: list[ProposalVersionSnapshot] = []
        for path in sorted(self.base_dir.glob("v*.json")):
            snapshots.append(
                ProposalVersionSnapshot.model_validate_json(path.read_text(encoding="utf-8"))
            )
        snapshots.sort(key=lambda s: s.version_number)
        return snapshots

    def next_version_number(self) -> int:
        versions = self.list_versions()
        return (versions[-1].version_number + 1) if versions else 1

    def get_version(self, version_number: int) -> ProposalVersionSnapshot:
        path = self._version_json_path(version_number)
        if not path.is_file():
            raise FileNotFoundError(f"Version v{version_number} introuvable dans {self.base_dir}.")
        return ProposalVersionSnapshot.model_validate_json(path.read_text(encoding="utf-8"))

    def create_version(
        self,
        *,
        analysis: NormalizedDCEAnalysis,
        sections: dict[ProposalSectionKey, GeneratedSection],
        company_name: str,
        label: str | None = None,
        verification_report: VerificationReport | None = None,
        created_by: str | None = None,
        export_docx: bool = True,
        filename_prefix: str = "memoire_technique",
    ) -> ProposalVersionSnapshot:
        """Fige une nouvelle version et génère son fichier DOCX associé."""
        ver_num = self.next_version_number()
        docx_res = None
        if export_docx:
            docx_path = self._version_docx_path(ver_num, filename_prefix=filename_prefix)
            docx_res = build_proposal_docx(
                analysis=analysis,
                sections=sections,
                output_path=docx_path,
                company_name=company_name,
                version_number=ver_num,
                version_label=label,
                verification_report=verification_report,
            )

        snapshot = ProposalVersionSnapshot(
            version_number=ver_num,
            label=label,
            sections=dict(sections),
            verification=verification_report,
            docx_export=docx_res,
            created_by=created_by,
        )
        self._version_json_path(ver_num).write_text(
            json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return snapshot

    def restore_sections(self, version_number: int) -> dict[ProposalSectionKey, GeneratedSection]:
        """Restaure une copie profonde des sections d'une version antérieure sans altérer l'historique."""
        snap = self.get_version(version_number)
        return {k: v.model_copy(deep=True) for k, v in snap.sections.items()}
