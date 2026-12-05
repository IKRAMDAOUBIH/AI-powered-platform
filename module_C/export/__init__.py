"""Sous-module C.7 : génération Word (.docx) professionnelle et historique des versions."""

from module_C.export.docx_builder import build_proposal_docx
from module_C.export.versioning import LocalVersionManager

__all__ = ["LocalVersionManager", "build_proposal_docx"]
