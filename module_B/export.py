"""Sorties : result.json, synthese.md/.docx, bpu.csv, detail_estimatif.csv (UTF-8 avec BOM pour Excel)."""
from __future__ import annotations
import csv
import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)
BPU_COLS = ["numero", "designation", "unite", "prix_unitaire", "file", "page"]
DE_COLS = ["numero", "designation", "unite", "quantite", "prix_unitaire", "montant_ht", "file", "page"]


def open_safe(path: Path, **kw):
    """Ouvre en écriture. Si le fichier est verrouillé (ouvert dans Excel, Word...), écrit à côté sous « nom_1.ext », « nom_2.ext »...
    et le signale : une analyse de plusieurs minutes ne doit pas être perdue pour un fichier ouvert."""
    path = Path(path)
    for i in range(0, 20):
        target = path if i == 0 else path.with_name(f"{path.stem}_{i}{path.suffix}")
        try:
            f = open(target, "w", **kw)
            if i:
                log.warning("%s est ouvert dans un autre programme (Excel ?) : écrit sous %s. Fermez-le pour que le prochain "
                            "lancement le remplace.", path.name, target.name)
            return f, target
        except PermissionError:
            continue
    raise PermissionError(f"Impossible d'écrire {path} : fermez le fichier dans Excel/Word puis relancez.")


def write_text(path: Path, text: str) -> Path:
    f, target = open_safe(path, encoding="utf-8")
    with f:
        f.write(text)
    return target


def write_csv(lines: list[dict], path: Path, cols: list[str], sep: str = ";", decimal: str = ",") -> Path:
    """sep=';' et decimal=',' s'ouvrent directement dans Excel en version française. Renvoie le chemin réellement écrit."""
    def fmt(v):
        if isinstance(v, float):
            return f"{v:.2f}".replace(".", decimal)
        return "" if v is None else v
    f, target = open_safe(path, newline="", encoding="utf-8-sig")
    with f:
        w = csv.writer(f, delimiter=sep)
        w.writerow(cols)
        for l in lines:
            w.writerow([fmt(l.get(c)) for c in cols])
    return target


def write_all(result, out_dir: Path, sep: str = ";", decimal: str = ",", docx: bool = True) -> dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {"json": write_text(out_dir / "result.json", result.model_dump_json(indent=2)),
             "synthese": write_text(out_dir / "synthese.md", result.synthese or "")}
    paths["bpu_csv"] = write_csv([l.model_dump() for l in result.bpu], out_dir / "bpu.csv", BPU_COLS, sep, decimal)
    paths["de_csv"] = write_csv([l.model_dump() for l in result.detail_estimatif], out_dir / "detail_estimatif.csv", DE_COLS, sep, decimal)
    write_text(out_dir / "bpu.json", json.dumps([l.model_dump() for l in result.bpu], ensure_ascii=False, indent=2))
    write_text(out_dir / "detail_estimatif.json", json.dumps(
        {"lignes": [l.model_dump() for l in result.detail_estimatif],
         "totaux": result.totaux_detail_estimatif.model_dump() if result.totaux_detail_estimatif else None}, ensure_ascii=False, indent=2))
    if docx and result.synthese:
        try:
            from synthese import md_to_docx
            target = out_dir / "synthese.docx"
            try:
                md_to_docx(result.synthese, target)
            except PermissionError:
                target = out_dir / "synthese_1.docx"
                md_to_docx(result.synthese, target)
                log.warning("synthese.docx est ouvert dans Word : écrit sous %s.", target.name)
            paths["synthese_docx"] = target
        except Exception as e:  # noqa: BLE001 - python-docx absent ou texte inexploitable : le .md et le JSON existent déjà
            log.warning("synthese.docx non créé (%s) ; utiliser synthese.md", str(e)[:120])
    return paths
