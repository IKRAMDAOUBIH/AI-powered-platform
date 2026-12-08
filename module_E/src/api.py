"""E.7 — API du module E.

Lancer :  uvicorn api:app --app-dir src --port 8005
Doc :     http://127.0.0.1:8005/docs
"""
from __future__ import annotations

import json
import uuid
from datetime import date
from typing import Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel

from dates import parser_date_limite
from feuille_route import Etape, generer_feuille_route
from justificatifs import analyser_fichier
from pieces_exigees import lister_pieces_exigees
from pipeline import construire_checklist
from rapport import generer_docx, generer_pdf
from referentiel import Referentiel
from schemas import DCEEntree, Justificatif, PieceExigee, RapportConformite

app = FastAPI(title="Module E — Conformité anti-rejet", version="0.2.0")
REF = Referentiel.charger()
RAPPORTS: dict[str, tuple[RapportConformite, list[Etape]]] = {}   # en mémoire : M7 le stockera en base


def _openapi_avec_fichiers() -> dict:
    """Swagger UI n'affiche pas de sélecteur pour une LISTE de fichiers décrite en OpenAPI 3.1
    (contentMediaType) : on la décrit en « format: binary », compris par toutes les versions."""
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, routes=app.routes)

    def corriger(n):
        if isinstance(n, dict):
            if n.get("contentMediaType") == "application/octet-stream":
                n.pop("contentMediaType")
                n["format"] = "binary"
            for v in n.values():
                corriger(v)
        elif isinstance(n, list):
            for v in n:
                corriger(v)

    corriger(schema)
    app.openapi_schema = schema
    return schema


app.openapi = _openapi_avec_fichiers




class DemandeControle(BaseModel):
    dce: DCEEntree                     # sortie du module B (le JSON complet est accepté)
    justificatifs: list[Justificatif] = []


class ResultatControle(BaseModel):
    id: str
    rapport: RapportConformite
    feuille_route: list[Etape]
    fichiers_non_reconnus: list[str] = []


def _enregistrer(rapport: RapportConformite, aujourd_hui: Optional[date] = None, non_reconnus=None) -> ResultatControle:
    etapes = generer_feuille_route(rapport, REF, aujourd_hui)
    rid = uuid.uuid4().hex[:12]
    RAPPORTS[rid] = (rapport, etapes)
    return ResultatControle(id=rid, rapport=rapport, feuille_route=etapes, fichiers_non_reconnus=non_reconnus or [])


@app.get("/health")
def health() -> dict:
    return {"statut": "ok", "module": "E", "version_referentiel": REF.version}


@app.post("/compliance/pieces", response_model=list[PieceExigee])
def pieces(dce: DCEEntree) -> list[PieceExigee]:
    """E.1 : pièces exigées par le DCE, rapprochées du référentiel."""
    return lister_pieces_exigees(dce, REF)


@app.post("/compliance/check", response_model=ResultatControle)
def check(demande: DemandeControle, aujourd_hui: Optional[date] = None) -> ResultatControle:
    """E.3 à E.6 sans fichier : justificatifs déjà décrits en JSON."""
    return _enregistrer(construire_checklist(demande.dce, demande.justificatifs, REF), aujourd_hui)


@app.post("/compliance/upload", response_model=ResultatControle)
async def upload(dce_json: UploadFile = File(..., description="result.json produit par le module B"),
                 justificatifs: list[UploadFile] = File(default=[], description="PDF / images des pièces"),
                 aujourd_hui: Optional[date] = None) -> ResultatControle:
    """Chaîne complète : OCR des fichiers -> E.3, E.4 -> checklist -> feuille de route.
    Nommer les fichiers « attestation_cnss.pdf », « caution_provisoire.pdf »... (sinon le type est deviné)."""
    try:
        dce = DCEEntree.model_validate(json.loads(await dce_json.read()))
    except Exception as e:
        raise HTTPException(422, f"JSON du module B invalide : {e}")
    limite = parser_date_limite(dce.date_limite_remise.value)
    justifs, non_reconnus = [], []
    for f in justificatifs:
        try:
            j, _ = analyser_fichier(await f.read(), f.filename or "", REF, limite)
        except Exception as e:
            raise HTTPException(422, f"Lecture impossible de {f.filename} : {e}")
        (justifs.append(j) if j else non_reconnus.append(f.filename))
    return _enregistrer(construire_checklist(dce, justifs, REF), aujourd_hui, non_reconnus)


def _recuperer(rid: str):
    if rid not in RAPPORTS:
        raise HTTPException(404, "Rapport inconnu (le service a-t-il redémarré ?)")
    return RAPPORTS[rid]


@app.get("/compliance/{rid}", response_model=ResultatControle)
def lire(rid: str) -> ResultatControle:
    r, e = _recuperer(rid)
    return ResultatControle(id=rid, rapport=r, feuille_route=e)


@app.get("/compliance/{rid}/rapport.docx")
def rapport_docx(rid: str) -> Response:
    r, e = _recuperer(rid)
    return Response(generer_docx(r, e), headers={"Content-Disposition": f'attachment; filename="conformite_{rid}.docx"'},
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@app.get("/compliance/{rid}/rapport.pdf")
def rapport_pdf(rid: str) -> Response:
    r, e = _recuperer(rid)
    return Response(generer_pdf(r, e), headers={"Content-Disposition": f'attachment; filename="conformite_{rid}.pdf"'},
                    media_type="application/pdf")
