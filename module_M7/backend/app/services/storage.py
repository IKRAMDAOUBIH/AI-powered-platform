"""Stockage disque des documents DCE (téléversement sécurisé)."""

import hashlib
import os
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.config import MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, UPLOAD_DIR

# extension -> signatures acceptées (None = pas de contrôle de contenu, texte brut)
_SIGNATURES: dict[str, tuple[bytes, ...] | None] = {
    ".pdf": (b"%PDF-",),
    ".docx": (b"PK\x03\x04",),
    ".xlsx": (b"PK\x03\x04",),
    ".pptx": (b"PK\x03\x04",),
    ".zip": (b"PK\x03\x04", b"PK\x05\x06"),
    ".rar": (b"Rar!\x1a\x07",),
    ".doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    ".xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".txt": None,
    ".csv": None,
}

ALLOWED_EXTENSIONS = tuple(sorted(_SIGNATURES))
_CHUNK = 1024 * 1024


def clean_filename(name: str | None) -> str:
    base = os.path.basename((name or "").replace("\\", "/")).strip()
    base = re.sub(r"[\x00-\x1f\x7f]", "", base)
    base = base[:255]
    return base or "document"


def _bad_request(detail: str, code: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def tender_dir(owner_id: int, tender_id: int) -> Path:
    return UPLOAD_DIR / str(owner_id) / str(tender_id)


def resolve_stored_path(owner_id: int, tender_id: int, stored_name: str) -> Path:
    path = (tender_dir(owner_id, tender_id) / stored_name).resolve()
    if UPLOAD_DIR not in path.parents:
        raise _bad_request("Chemin de fichier invalide.")
    return path


async def save_upload(upload: UploadFile, owner_id: int, tender_id: int) -> dict:
    """Écrit le fichier par blocs (taille et signature contrôlées) et retourne ses métadonnées."""
    original = clean_filename(upload.filename)
    ext = Path(original).suffix.lower()
    if ext not in _SIGNATURES:
        raise _bad_request(
            f"Type de fichier non autorisé ({ext or 'sans extension'}). "
            f"Extensions acceptées : {', '.join(ALLOWED_EXTENSIONS)}."
        )

    directory = tender_dir(owner_id, tender_id)
    directory.mkdir(parents=True, exist_ok=True)

    stored_name = f"{uuid.uuid4().hex}{ext}"
    final_path = directory / stored_name
    tmp_path = directory / f".{stored_name}.part"

    digest = hashlib.sha256()
    size = 0
    first_chunk = True
    try:
        with open(tmp_path, "wb") as out:
            while chunk := await upload.read(_CHUNK):
                if first_chunk:
                    first_chunk = False
                    signatures = _SIGNATURES[ext]
                    if signatures and not chunk.startswith(signatures):
                        raise _bad_request(
                            f"Le contenu du fichier ne correspond pas à l'extension {ext}."
                        )
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise _bad_request(
                        f"Fichier trop volumineux (maximum {MAX_UPLOAD_MB} Mo).",
                        413,
                    )
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise _bad_request("Le fichier est vide.")
        os.replace(tmp_path, final_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    return {
        "original_name": original,
        "stored_name": stored_name,
        "size_bytes": size,
        "sha256": digest.hexdigest(),
        "content_type": upload.content_type,
    }


def delete_stored_file(owner_id: int, tender_id: int, stored_name: str) -> None:
    try:
        resolve_stored_path(owner_id, tender_id, stored_name).unlink(missing_ok=True)
    except HTTPException:
        pass


def delete_tender_files(owner_id: int, tender_id: int) -> None:
    directory = tender_dir(owner_id, tender_id)
    if not directory.exists():
        return
    for file in directory.iterdir():
        file.unlink(missing_ok=True)
    try:
        directory.rmdir()
    except OSError:
        pass
