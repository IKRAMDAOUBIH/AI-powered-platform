"""Routeur d'intégration Module E (Conformité anti-rejet) dans le Backend M7.

Charge `module_E/src/` de façon isolée (sans modifier `module_E/` ni créer de collision
de noms avec `module_F/src/schemas.py` ou `app/schemas.py`) et expose les endpoints sous
`/compliance`, protégés par l'authentification JWT M7.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import threading
import uuid
from datetime import date
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models import User
from app.services.module_c_service import get_latest_snapshot, get_owned_tender

_REPO_ROOT = Path(__file__).resolve().parents[4]
_MODULE_E_SRC = _REPO_ROOT / "module_E" / "src"

_E_MOD_NAMES = (
    "schemas",
    "dates",
    "referentiel",
    "ocr",
    "justificatifs",
    "pieces_exigees",
    "validite",
    "caution",
    "pipeline",
    "feuille_route",
    "rapport",
)

_LOADER_LOCK = threading.Lock()
_E_LOADED: dict[str, Any] | None = None
_RAPPORTS: dict[str, tuple[int, Any, Any]] = {}  # rid -> (owner_id, rapport, etapes)


def _configure_tesseract_windows() -> None:
    """Configure le chemin Tesseract par défaut sous Windows si absent du PATH."""
    default_exe = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if default_exe.exists():
        try:
            import pytesseract

            pytesseract.pytesseract.tesseract_cmd = str(default_exe)
        except Exception:
            pass
        tess_dir = str(default_exe.parent)
        if tess_dir not in os.environ.get("PATH", ""):
            os.environ["PATH"] = f"{tess_dir}{os.pathsep}{os.environ.get('PATH', '')}"


def _load_module_e() -> dict[str, Any]:
    """Charge les modules internes de `module_E/src` sans polluer durablement `sys.modules`."""
    global _E_LOADED
    if _E_LOADED is not None:
        return _E_LOADED
    with _LOADER_LOCK:
        if _E_LOADED is not None:
            return _E_LOADED
        _configure_tesseract_windows()
        saved_modules: dict[str, Any] = {}
        for name in _E_MOD_NAMES:
            if name in sys.modules:
                saved_modules[name] = sys.modules.pop(name)
        src_str = str(_MODULE_E_SRC)
        added_path = src_str not in sys.path
        if added_path:
            sys.path.insert(0, src_str)
        try:
            loaded = {name: importlib.import_module(name) for name in _E_MOD_NAMES}
            ref = loaded["referentiel"].Referentiel.charger()
            _E_LOADED = {"mods": loaded, "ref": ref}
            return _E_LOADED
        finally:
            if added_path and src_str in sys.path:
                sys.path.remove(src_str)
            for name in _E_MOD_NAMES:
                sys.modules.pop(name, None)
            for name, mod in saved_modules.items():
                sys.modules[name] = mod


def _store_report(owner_id: int, rapport: Any, aujourd_hui: Optional[date], non_reconnus: list[str]) -> dict[str, Any]:
    env = _load_module_e()
    etapes = env["mods"]["feuille_route"].generer_feuille_route(rapport, env["ref"], aujourd_hui)
    rid = uuid.uuid4().hex[:12]
    _RAPPORTS[rid] = (owner_id, rapport, etapes)
    return {
        "id": rid,
        "rapport": rapport.model_dump(mode="json"),
        "feuille_route": [e.model_dump(mode="json") for e in etapes],
        "fichiers_non_reconnus": non_reconnus,
    }


def _get_owned_report(rid: str, owner_id: int):
    entry = _RAPPORTS.get(rid)
    if entry is None or entry[0] != owner_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rapport de conformité introuvable.")
    return entry[1], entry[2]


router = APIRouter(
    prefix="/compliance",
    tags=["Module E - Conformité documentaire"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/health", summary="État du Module E")
def compliance_health() -> dict[str, Any]:
    env = _load_module_e()
    return {"statut": "ok", "module": "E", "version_referentiel": env["ref"].version}


@router.post("/pieces", summary="Lister les pièces exigées par le DCE (E.1)")
def compliance_pieces(dce_payload: dict[str, Any] = Body(...)) -> list[dict[str, Any]]:
    env = _load_module_e()
    try:
        dce = env["mods"]["schemas"].DCEEntree.model_validate(dce_payload)
    except Exception as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"JSON Module B invalide : {exc}") from exc
    items = env["mods"]["pieces_exigees"].lister_pieces_exigees(dce, env["ref"])
    return [p.model_dump(mode="json") for p in items]


@router.post("/check", summary="Contrôle de conformité à partir d'un JSON DCE + justificatifs")
def compliance_check(
    payload: dict[str, Any] = Body(...),
    aujourd_hui: Optional[date] = None,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    env = _load_module_e()
    schemas = env["mods"]["schemas"]
    try:
        dce = schemas.DCEEntree.model_validate(payload.get("dce"))
        justifs = [schemas.Justificatif.model_validate(j) for j in (payload.get("justificatifs") or [])]
    except Exception as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Données invalides : {exc}") from exc
    rapport = env["mods"]["pipeline"].construire_checklist(dce, justifs, env["ref"])
    return _store_report(user.id, rapport, aujourd_hui, [])


@router.post("/upload", summary="Contrôle complet : result.json Module B + justificatifs PDF/images")
async def compliance_upload(
    dce_json: UploadFile = File(...),
    justificatifs: list[UploadFile] = File(default=[]),
    aujourd_hui: Optional[date] = None,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    env = _load_module_e()
    try:
        dce = env["mods"]["schemas"].DCEEntree.model_validate(json.loads(await dce_json.read()))
    except Exception as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"JSON du module B invalide : {exc}") from exc
    return await _run_compliance_with_files(env, dce, justificatifs, aujourd_hui, user.id)


@router.post("/from-tender/{tender_id}", summary="Pont B -> E : contrôle à partir du snapshot Module B d'un AO M7")
async def compliance_from_tender(
    tender_id: int,
    justificatifs: list[UploadFile] = File(default=[]),
    aujourd_hui: Optional[date] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    tender = get_owned_tender(db, user, tender_id)
    snap = get_latest_snapshot(db, tender.id, user.id)
    if snap is None or not snap.raw_extraction:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Aucune analyse Module B enregistrée pour cet appel d'offres. Importez d'abord result.json.",
        )
    env = _load_module_e()
    try:
        dce = env["mods"]["schemas"].DCEEntree.model_validate(snap.raw_extraction)
    except Exception as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Snapshot Module B incompatible avec Module E : {exc}",
        ) from exc
    return await _run_compliance_with_files(env, dce, justificatifs, aujourd_hui, user.id)


async def _run_compliance_with_files(
    env: dict[str, Any],
    dce: Any,
    justificatifs: list[UploadFile],
    aujourd_hui: Optional[date],
    owner_id: int,
) -> dict[str, Any]:
    limite = env["mods"]["dates"].parser_date_limite(dce.date_limite_remise.value)
    justifs, non_reconnus = [], []
    for f in justificatifs:
        raw_bytes = await f.read()
        if not raw_bytes:
            continue
        try:
            j, _ = env["mods"]["justificatifs"].analyser_fichier(raw_bytes, f.filename or "", env["ref"], limite)
        except Exception as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"Lecture impossible de {f.filename} : {exc}",
            ) from exc
        if j:
            justifs.append(j)
        else:
            non_reconnus.append(f.filename or "fichier_inconnu")
    rapport = env["mods"]["pipeline"].construire_checklist(dce, justifs, env["ref"])
    return _store_report(owner_id, rapport, aujourd_hui, non_reconnus)


@router.get("/{rid}", summary="Relire un rapport de conformité")
def compliance_get(rid: str, user: User = Depends(get_current_user)) -> dict[str, Any]:
    rapport, etapes = _get_owned_report(rid, user.id)
    return {
        "id": rid,
        "rapport": rapport.model_dump(mode="json"),
        "feuille_route": [e.model_dump(mode="json") for e in etapes],
        "fichiers_non_reconnus": [],
    }


@router.get("/{rid}/rapport.docx", summary="Télécharger le rapport de conformité (.docx)")
def compliance_docx(rid: str, user: User = Depends(get_current_user)) -> Response:
    env = _load_module_e()
    rapport, etapes = _get_owned_report(rid, user.id)
    data = env["mods"]["rapport"].generer_docx(rapport, etapes)
    return Response(
        data,
        headers={"Content-Disposition": f'attachment; filename="conformite_{rid}.docx"'},
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.get("/{rid}/rapport.pdf", summary="Télécharger le rapport de conformité (.pdf)")
def compliance_pdf(rid: str, user: User = Depends(get_current_user)) -> Response:
    env = _load_module_e()
    rapport, etapes = _get_owned_report(rid, user.id)
    data = env["mods"]["rapport"].generer_pdf(rapport, etapes)
    return Response(
        data,
        headers={"Content-Disposition": f'attachment; filename="conformite_{rid}.pdf"'},
        media_type="application/pdf",
    )
