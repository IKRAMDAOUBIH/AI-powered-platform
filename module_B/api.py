"""API REST du module B (FastAPI). Lancer : uvicorn api:app --reload

POST /tenders/{id}/documents   téléverse ZIP/PDF/DOCX/scan -> 202 + job_id (traitement asynchrone)
GET  /jobs/{job_id}            état : queued | running | done | error
GET  /tenders/{id}/analysis    result.json (synthèse, entités, Go/No-Go, BPU)
GET  /tenders/{id}/synthese    synthèse Markdown
GET  /tenders/{id}/bpu.csv  /  /tenders/{id}/detail_estimatif.csv
Variables d'environnement : MODULE_B_DATA_DIR, MODULE_B_MODEL, MODULE_B_BASE_URL, MODULE_B_API_KEY, MODULE_B_NO_LLM=1
"""
from __future__ import annotations
import json
import os
import re
import uuid
from pathlib import Path
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse

DATA = Path(os.getenv("MODULE_B_DATA_DIR", "data"))
app = FastAPI(title="Module B – Analyse intelligente du DCE")
JOBS: dict[str, dict] = {}   # en mémoire : à remplacer par la table tender_document / Celery + Redis (tâche G.1)


def _tender_dir(tender_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", tender_id):
        raise HTTPException(400, "identifiant d'avis invalide")
    return DATA / tender_id


def _run(job_id: str, tender_id: str, src: Path, profile: dict | None):
    from pipeline import analyze
    JOBS[job_id]["status"] = "running"
    try:
        llm = None
        if os.getenv("MODULE_B_NO_LLM") != "1":
            from extract import LLM
            llm = LLM(os.getenv("MODULE_B_MODEL", "llama3.1:8b"), os.getenv("MODULE_B_BASE_URL", "http://localhost:11434/v1"),
                      os.getenv("MODULE_B_API_KEY", "ollama"))
        res = analyze(src, llm, profile, _tender_dir(tender_id) / "out")
        JOBS[job_id].update(status="done", score=res.gonogo.score, decision=res.gonogo.decision, duree_s=res.stats.duree_s)
    except Exception as e:  # noqa: BLE001
        JOBS[job_id].update(status="error", error=str(e))


@app.post("/tenders/{tender_id}/documents", status_code=202)
async def upload(tender_id: str, background: BackgroundTasks, file: UploadFile = File(...),
                 profile: str | None = Form(None, description="profil entreprise (JSON)")):
    d = _tender_dir(tender_id)
    (d / "upload").mkdir(parents=True, exist_ok=True)
    src = d / "upload" / Path(file.filename or "dce.bin").name
    with open(src, "wb") as f:
        while chunk := await file.read(1 << 20):
            f.write(chunk)
    try:
        prof = json.loads(profile) if profile else None
    except json.JSONDecodeError:
        raise HTTPException(400, "profil : JSON invalide")
    job_id = uuid.uuid4().hex
    JOBS[job_id] = {"status": "queued", "tender_id": tender_id}
    background.add_task(_run, job_id, tender_id, src, prof)
    return {"job_id": job_id, "status": "queued"}


@app.get("/jobs/{job_id}")
def job(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "tâche inconnue")
    return JOBS[job_id]


def _out(tender_id: str, name: str) -> Path:
    p = _tender_dir(tender_id) / "out" / name
    if not p.exists():
        raise HTTPException(404, "résultat indisponible (analyse non terminée ?)")
    return p


@app.get("/tenders/{tender_id}/analysis")
def analysis(tender_id: str):
    return json.loads(_out(tender_id, "result.json").read_text(encoding="utf-8"))


@app.get("/tenders/{tender_id}/synthese", response_class=PlainTextResponse)
def synthese(tender_id: str):
    return _out(tender_id, "synthese.md").read_text(encoding="utf-8")


@app.get("/tenders/{tender_id}/bpu.csv")
def bpu_csv(tender_id: str):
    return FileResponse(_out(tender_id, "bpu.csv"), media_type="text/csv", filename="bpu.csv")


@app.get("/tenders/{tender_id}/detail_estimatif.csv")
def de_csv(tender_id: str):
    return FileResponse(_out(tender_id, "detail_estimatif.csv"), media_type="text/csv", filename="detail_estimatif.csv")
