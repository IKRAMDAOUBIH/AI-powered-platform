"""F.7 - API du module F : uvicorn api:app --app-dir src

POST /predict               probabilité de gagner, explication, confiance, scénarios de concurrence
GET  /stats/acheteur/{nom}  statistiques observées et prix gagnants d'un acheteur (aussi /buyers/{nom}/stats)
GET  /concurrents           concurrents récurrents, par catégorie
GET  /sante                 état du service
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

import acheteurs
import prediction
from typing import Literal

from schemas import Concurrents, ContexteAcheteur, DemandePrediction, ReponsePrediction, Sante, StatsAcheteur


@asynccontextmanager
async def demarrage(app: FastAPI):
    prediction.charger()  # un fichier manquant se voit au démarrage, pas à la première requête
    acheteurs.charger()
    yield


app = FastAPI(title="Module F - Intelligence stratégique", version="1.0.0", lifespan=demarrage,
              description="Aide à comparer des prix et des scénarios de concurrence. Ne désigne pas le gagnant d'un marché.")


def contexte(nom: str) -> ContexteAcheteur:
    table, _ = acheteurs.charger()
    cles = acheteurs.chercher(nom, table)
    t = table[table.acheteur_unifie.isin(cles)]
    if len(cles) == 1:
        return ContexteAcheteur(trouve=True, nom=t.acheteur.iloc[0], nb_appels_offres=int(t.nb_ao.iloc[0]))
    return ContexteAcheteur(trouve=False, noms_proches=t.acheteur.head(10).tolist())


@app.post("/predict", response_model=ReponsePrediction, summary="Probabilité de gagner un appel d'offres")
def predict(d: DemandePrediction):
    r = prediction.predire(
        d.categorie, d.prix_propose, procedure=d.procedure, medical=d.medical, nb_lots=d.nb_lots, groupement=d.groupement,
        estimation=d.estimation, nb_offres=d.nb_offres_suppose, ao_connus=d.entreprise.ao_participes,
        ao_gagnes=d.entreprise.ao_gagnes)
    return r | {"acheteur": contexte(d.acheteur) if d.acheteur else None}


INTROUVABLE = {404: {"description": "Acheteur absent des données, ou plusieurs noms possibles (noms_proches)"}}


# Même réponse sous le nom prévu par la fiche technique (GET /buyers/{id}/stats) ; l'identifiant est le nom.
@app.get("/buyers/{nom:path}/stats", response_model=StatsAcheteur, summary="Statistiques d'un acheteur (nom de la fiche technique)",
         responses=INTROUVABLE)
@app.get("/stats/acheteur/{nom:path}", response_model=StatsAcheteur, summary="Statistiques d'un acheteur public",
         responses=INTROUVABLE)
def stats_acheteur(nom: str):
    table, jeu = acheteurs.charger()
    cles = acheteurs.chercher(nom, table)
    if len(cles) != 1:
        raise HTTPException(404, {"message": "Plusieurs acheteurs possibles, précisez le nom." if cles else
                                  "Acheteur absent des données collectées.", "noms_proches": contexte(nom).noms_proches})
    return acheteurs.statistiques(cles[0], table, jeu)


@app.get("/concurrents", response_model=Concurrents, summary="Concurrents récurrents")
def concurrents(categorie: Literal["fournitures", "services", "travaux"] | None = None):
    _, jeu = acheteurs.charger()
    t = jeu if categorie is None else jeu[jeu.categorie == categorie]
    return {"categorie": categorie, "appels_offres": t.id_ao.nunique(), "concurrents": acheteurs.recurrents(t),
            "limites": ["La plupart des entreprises n'apparaissent qu'une fois dans les données collectées.",
                        "Catégorie seulement : les PV ne donnent pas de code de prestation."]}


@app.get("/sante", response_model=Sante, summary="État du service")
def sante():
    fiche = prediction.charger()
    return {"statut": "ok", "version_modele": str(fiche["version"]), "ao_apprentissage": fiche["prix"]["ao"],
            "acheteurs": len(acheteurs.charger()[0])}
