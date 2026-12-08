"""Routeur d'intégration Module F (Intelligence stratégique & Prédiction) dans le Backend M7.

Charge `module_F/src/` et le modèle entraîné `module_F/models/modele_F.joblib` de façon
isolée (sans modifier `module_F/` ni créer de collision avec `module_E/src/schemas.py`),
et expose les endpoints sous `/prediction`, protégés par l'authentification JWT M7.
"""

from __future__ import annotations

import importlib
import sys
import threading
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, status

from app.deps import get_current_user

_REPO_ROOT = Path(__file__).resolve().parents[4]
_MODULE_F_SRC = _REPO_ROOT / "module_F" / "src"

_F_MOD_NAMES = (
    "schemas",
    "regle",
    "variables",
    "acheteurs",
    "prediction",
)

_LOADER_LOCK = threading.Lock()
_F_LOADED: dict[str, Any] | None = None


def _load_module_f() -> dict[str, Any]:
    """Charge les modules internes de `module_F/src` sans polluer durablement `sys.modules`."""
    global _F_LOADED
    if _F_LOADED is not None:
        return _F_LOADED
    with _LOADER_LOCK:
        if _F_LOADED is not None:
            return _F_LOADED
        saved_modules: dict[str, Any] = {}
        for name in _F_MOD_NAMES:
            if name in sys.modules:
                saved_modules[name] = sys.modules.pop(name)
        src_str = str(_MODULE_F_SRC)
        added_path = src_str not in sys.path
        if added_path:
            sys.path.insert(0, src_str)
        try:
            loaded = {name: importlib.import_module(name) for name in _F_MOD_NAMES}
            loaded["prediction"].charger()
            loaded["acheteurs"].charger()
            _F_LOADED = loaded
            return _F_LOADED
        finally:
            if added_path and src_str in sys.path:
                sys.path.remove(src_str)
            for name in _F_MOD_NAMES:
                sys.modules.pop(name, None)
            for name, mod in saved_modules.items():
                sys.modules[name] = mod


def _buyer_context(mods: dict[str, Any], nom: str) -> dict[str, Any]:
    acheteurs = mods["acheteurs"]
    table, _ = acheteurs.charger()
    cles = acheteurs.chercher(nom, table)
    t = table[table.acheteur_unifie.isin(cles)]
    if len(cles) == 1:
        return {"trouve": True, "nom": str(t.acheteur.iloc[0]), "nb_appels_offres": int(t.nb_ao.iloc[0]), "noms_proches": []}
    return {"trouve": False, "nom": None, "nb_appels_offres": None, "noms_proches": t.acheteur.head(10).tolist()}


router = APIRouter(
    prefix="/prediction",
    tags=["Module F - Intelligence stratégique et Prédiction"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/health", summary="État du Module F et du modèle ML")
def prediction_health() -> dict[str, Any]:
    mods = _load_module_f()
    fiche = mods["prediction"].charger()
    return {
        "statut": "ok",
        "module": "F",
        "version_modele": str(fiche["version"]),
        "ao_apprentissage": fiche["prix"]["ao"],
        "acheteurs": len(mods["acheteurs"].charger()[0]),
    }


@router.post("/predict", summary="Estimer la probabilité de gagner un appel d'offres")
def predict_win_probability(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    mods = _load_module_f()
    try:
        req = mods["schemas"].DemandePrediction.model_validate(payload)
    except Exception as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Paramètres de prédiction invalides : {exc}") from exc

    result = mods["prediction"].predire(
        req.categorie,
        req.prix_propose,
        procedure=req.procedure,
        medical=req.medical,
        nb_lots=req.nb_lots,
        groupement=req.groupement,
        estimation=req.estimation,
        nb_offres=req.nb_offres_suppose,
        ao_connus=req.entreprise.ao_participes,
        ao_gagnes=req.entreprise.ao_gagnes,
    )
    result["acheteur"] = _buyer_context(mods, req.acheteur) if req.acheteur else None
    validated = mods["schemas"].ReponsePrediction.model_validate(result)
    return validated.model_dump(mode="json")


@router.get("/buyers/{nom:path}/stats", summary="Statistiques historiques d'un acheteur public")
def buyer_stats(nom: str) -> dict[str, Any]:
    mods = _load_module_f()
    acheteurs = mods["acheteurs"]
    table, jeu = acheteurs.charger()
    cles = acheteurs.chercher(nom, table)
    if len(cles) != 1:
        ctx = _buyer_context(mods, nom)
        msg = "Plusieurs acheteurs possibles, précisez le nom." if cles else "Acheteur absent des données collectées."
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"message": msg, "noms_proches": ctx["noms_proches"]})
    return acheteurs.statistiques(cles[0], table, jeu)


@router.get("/concurrents", summary="Concurrents récurrents observés dans les PV")
def list_competitors(categorie: Literal["fournitures", "services", "travaux"] | None = None) -> dict[str, Any]:
    mods = _load_module_f()
    acheteurs = mods["acheteurs"]
    _, jeu = acheteurs.charger()
    t = jeu if categorie is None else jeu[jeu.categorie == categorie]
    return {
        "categorie": categorie,
        "appels_offres": int(t.id_ao.nunique()),
        "concurrents": acheteurs.recurrents(t),
        "limites": [
            "La plupart des entreprises n'apparaissent qu'une fois dans les données collectées.",
            "Catégorie seulement : les PV ne donnent pas de code de prestation.",
        ],
    }
