"""Routeur d'intégration Module D (Chiffrage et Devis) dans le Backend M7.

Monte directement le service réel `module_D.service.ChiffrageService` et l'adaptateur
`module_D.integration_b` sous `/chiffrage`, protégés par l'authentification JWT M7.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

# Assure l'import de `module_D` depuis la racine du dépôt sans modifier `module_D/`
_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from module_D.integration_b import from_module_b_result  # noqa: E402
from module_D.schemas import (  # noqa: E402
    AnalyseCompleteRequest,
    AnalyseCompleteResponse,
    DocumentBPU,
    PrixReference,
    ResultatChiffrage,
    ResultatComparaisonReference,
    ResultatSimulation,
    ResultatVerificationSeuils,
    SeuilReglementaire,
    SimulationRequest,
)
from module_D.service import ChiffrageService  # noqa: E402

from app.deps import get_current_user, get_db  # noqa: E402
from app.models import User  # noqa: E402
from app.services.module_c_service import get_latest_snapshot, get_owned_tender  # noqa: E402

router = APIRouter(
    prefix="/chiffrage",
    tags=["Module D - Chiffrage et Devis"],
    dependencies=[Depends(get_current_user)],
)

_service = ChiffrageService()


def get_chiffrage_service() -> ChiffrageService:
    return _service


@router.get("/health", summary="État du Module D")
def chiffrage_health() -> dict[str, str]:
    return {"module": "D", "nom": "Chiffrage et devis intelligent", "status": "ok"}


@router.post("/importer", response_model=DocumentBPU)
async def importer_bpu(
    fichier: UploadFile = File(...),
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> DocumentBPU:
    content = await fichier.read()
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Le fichier importé est vide.")
    try:
        return service.importer_fichier(filename=fichier.filename or "bpu.xlsx", content=content)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Impossible de lire le fichier BPU/DQE : {exc}",
        ) from exc


@router.post("/importer-et-analyser", response_model=AnalyseCompleteResponse)
async def importer_et_analyser_bpu(
    fichier: UploadFile = File(...),
    remise_globale_pct: float = Query(default=0.0, ge=0.0, le=100.0),
    tva_taux_defaut: float = Query(default=20.0, ge=0.0, le=100.0),
    estimation_acheteur_ht: Optional[float] = Query(default=None, ge=0.0),
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> AnalyseCompleteResponse:
    content = await fichier.read()
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Le fichier importé est vide.")
    try:
        doc = service.importer_fichier(filename=fichier.filename or "bpu.xlsx", content=content)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Erreur lors de l'extraction du fichier : {exc}",
        ) from exc
    doc.remise_globale_pct = remise_globale_pct
    doc.tva_taux_defaut = tva_taux_defaut
    return service.analyser_complet(document=doc, estimation_acheteur_ht=estimation_acheteur_ht)


@router.post("/from-tender/{tender_id}", response_model=AnalyseCompleteResponse)
def analyser_depuis_appel_offres(
    tender_id: int,
    remise_globale_pct: float = Query(default=0.0, ge=0.0, le=100.0),
    tva_taux_defaut: float = Query(default=20.0, ge=0.0, le=100.0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> AnalyseCompleteResponse:
    """Pont B -> D : exécute le chiffrage complet à partir du snapshot Module B d'un appel d'offres M7."""
    tender = get_owned_tender(db, user, tender_id)
    snap = get_latest_snapshot(db, tender.id, user.id)
    if snap is None or not snap.raw_extraction:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Aucune analyse Module B enregistrée pour cet appel d'offres. Importez d'abord result.json.",
        )
    doc, estimation_ht = from_module_b_result(
        snap.raw_extraction,
        titre_defaut=tender.title,
        tva_taux_defaut=tva_taux_defaut,
    )
    if not doc.lignes:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Le snapshot Module B ne contient aucune ligne BPU ou Détail Estimatif exploitable.",
        )
    doc.remise_globale_pct = remise_globale_pct
    return service.analyser_complet(document=doc, estimation_acheteur_ht=estimation_ht)


@router.post("/calculer", response_model=ResultatChiffrage)
def calculer_devis(
    document: DocumentBPU,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> ResultatChiffrage:
    return service.calculer(document)


@router.post("/comparer-references", response_model=ResultatComparaisonReference)
def comparer_references(
    document: DocumentBPU,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> ResultatComparaisonReference:
    return service.comparer_references(document)


@router.post("/simuler", response_model=ResultatSimulation)
def simuler_scenarios(
    requete: SimulationRequest,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> ResultatSimulation:
    return service.simuler(
        document=requete.document,
        scenarios=requete.scenarios,
        estimation_acheteur_ht=requete.estimation_acheteur_ht,
    )


@router.post("/verifier-seuils", response_model=ResultatVerificationSeuils)
def verifier_seuils(
    document: DocumentBPU,
    estimation_acheteur_ht: Optional[float] = Query(default=None, ge=0.0),
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> ResultatVerificationSeuils:
    return service.verifier_seuils(document=document, estimation_acheteur_ht=estimation_acheteur_ht)


@router.post("/analyser", response_model=AnalyseCompleteResponse)
def analyser_complet(
    requete: AnalyseCompleteRequest,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> AnalyseCompleteResponse:
    return service.analyser_complet(
        document=requete.document,
        estimation_acheteur_ht=requete.estimation_acheteur_ht,
        scenarios=requete.scenarios,
    )


@router.get("/references", response_model=list[PrixReference])
def lister_references(
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> list[PrixReference]:
    return service.lister_prix_reference()


@router.post("/references", response_model=PrixReference, status_code=status.HTTP_201_CREATED)
def ajouter_reference(
    item: PrixReference,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> PrixReference:
    return service.ajouter_prix_reference(item)


@router.get("/seuils", response_model=list[SeuilReglementaire])
def lister_seuils(
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> list[SeuilReglementaire]:
    return service.lister_seuils()
