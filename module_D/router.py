"""Routeur FastAPI du Module D (prêt à être monté dans le backend global du Membre 7)."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from module_D.schemas import (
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
from module_D.service import ChiffrageService


router = APIRouter(prefix="/api/v1/chiffrage", tags=["Module D - Chiffrage et Devis"])

_default_service = ChiffrageService()


def get_chiffrage_service() -> ChiffrageService:
    """Fournit l'instance du service de chiffrage (surchargeable dans les tests)."""
    return _default_service


@router.get("/health", summary="Vérifier l'état du Module D")
def health_check() -> dict[str, str]:
    """Endpoint de santé du Module D."""
    return {"module": "D", "nom": "Chiffrage et devis intelligent", "status": "ok"}


@router.post(
    "/importer",
    response_model=DocumentBPU,
    summary="Importer et parser un BPU / Détail estimatif (CSV, XLSX, PDF, JSON)",
)
async def importer_bpu(
    fichier: UploadFile = File(...),
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> DocumentBPU:
    """Lit un fichier BPU ou Détail Estimatif et le convertit en structure JSON normalisée."""
    content = await fichier.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le fichier importé est vide.",
        )
    try:
        return service.importer_fichier(filename=fichier.filename or "bpu.xlsx", content=content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Impossible de lire le fichier BPU/DQE : {exc}",
        ) from exc


@router.post(
    "/importer-et-analyser",
    response_model=AnalyseCompleteResponse,
    summary="Importer un fichier BPU/DQE et exécuter toute l'analyse (calcul + référence + seuils + scénarios)",
)
async def importer_et_analyser_bpu(
    fichier: UploadFile = File(...),
    remise_globale_pct: float = Query(default=0.0, ge=0.0, le=100.0),
    tva_taux_defaut: float = Query(default=20.0, ge=0.0, le=100.0),
    estimation_acheteur_ht: Optional[float] = Query(default=None, ge=0.0),
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> AnalyseCompleteResponse:
    """Pipeline complet à partir d'un fichier uploadé."""
    content = await fichier.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Le fichier importé est vide.")
    try:
        doc = service.importer_fichier(filename=fichier.filename or "bpu.xlsx", content=content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Erreur lors de l'extraction du fichier : {exc}",
        ) from exc

    doc.remise_globale_pct = remise_globale_pct
    doc.tva_taux_defaut = tva_taux_defaut
    return service.analyser_complet(document=doc, estimation_acheteur_ht=estimation_acheteur_ht)


@router.post(
    "/calculer",
    response_model=ResultatChiffrage,
    summary="Calculer les prix unitaires, sous-totaux par lot et montants totaux",
)
def calculer_devis(
    document: DocumentBPU,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> ResultatChiffrage:
    """Calcule le devis et détecte d'éventuelles anomalies de cohérence BPU/DQE."""
    return service.calculer(document)


@router.post(
    "/comparer-references",
    response_model=ResultatComparaisonReference,
    summary="Comparer les prix du devis avec le référentiel des prix",
)
def comparer_references(
    document: DocumentBPU,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> ResultatComparaisonReference:
    """Compare chaque ligne avec le catalogue des prix de référence."""
    return service.comparer_references(document)


@router.post(
    "/simuler",
    response_model=ResultatSimulation,
    summary="Simuler différents scénarios de prix",
)
def simuler_scenarios(
    requete: SimulationRequest,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> ResultatSimulation:
    """Simule plusieurs scénarios tarifaires et recommande le plus adapté."""
    return service.simuler(
        document=requete.document,
        scenarios=requete.scenarios,
        estimation_acheteur_ht=requete.estimation_acheteur_ht,
    )


@router.post(
    "/verifier-seuils",
    response_model=ResultatVerificationSeuils,
    summary="Vérifier les seuils réglementaires configurés",
)
def verifier_seuils(
    document: DocumentBPU,
    estimation_acheteur_ht: Optional[float] = Query(default=None, ge=0.0),
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> ResultatVerificationSeuils:
    """Contrôle la conformité du montant et des écarts par rapport aux seuils réglementaires."""
    return service.verifier_seuils(document=document, estimation_acheteur_ht=estimation_acheteur_ht)


@router.post(
    "/analyser",
    response_model=AnalyseCompleteResponse,
    summary="Exécuter l'analyse complète (calcul + référence + seuils + scénarios)",
)
def analyser_complet(
    requete: AnalyseCompleteRequest,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> AnalyseCompleteResponse:
    """Exécute toutes les étapes du Module D sur un DocumentBPU JSON."""
    return service.analyser_complet(
        document=requete.document,
        estimation_acheteur_ht=requete.estimation_acheteur_ht,
        scenarios=requete.scenarios,
    )


@router.get(
    "/references",
    response_model=list[PrixReference],
    summary="Lister les prix de référence configurés",
)
def lister_references(
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> list[PrixReference]:
    """Retourne le catalogue actuel des prix de référence."""
    return service.lister_prix_reference()


@router.post(
    "/references",
    response_model=PrixReference,
    status_code=status.HTTP_201_CREATED,
    summary="Ajouter ou mettre à jour un prix de référence",
)
def ajouter_reference(
    item: PrixReference,
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> PrixReference:
    """Ajoute ou met à jour une référence tarifaire en mémoire."""
    return service.ajouter_prix_reference(item)


@router.get(
    "/seuils",
    response_model=list[SeuilReglementaire],
    summary="Lister les seuils réglementaires configurés",
)
def lister_seuils(
    service: ChiffrageService = Depends(get_chiffrage_service),
) -> list[SeuilReglementaire]:
    """Retourne la liste des seuils réglementaires configurés."""
    return service.lister_seuils()
