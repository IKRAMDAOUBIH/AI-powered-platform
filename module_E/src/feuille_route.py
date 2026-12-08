"""E.6 — Feuille de route ordonnée pour préparer les enveloppes électroniques.

Règles :
  1. pièces manquantes, la plus longue à obtenir en premier ;
  2. pièces à corriger ;
  3. pièces à vérifier à la main ;
  4. assemblage par enveloppe : administratif, technique, additif, offre technique, offre financière ;
  5. signature électronique, dépôt sur le portail avec une marge avant la date limite.
Chaque étape a une échéance (J-n avant la date limite) et un indicateur de faisabilité.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from pydantic import BaseModel

from referentiel import Referentiel
from schemas import LigneChecklist, RapportConformite

ORDRE_ENVELOPPES = ["administratif", "technique", "additif", "offre_technique", "offre_financiere"]
NOMS_ENVELOPPES = {
    "administratif": "Dossier administratif", "technique": "Dossier technique", "additif": "Dossier additif",
    "offre_technique": "Offre technique", "offre_financiere": "Offre financière",
}


class Etape(BaseModel):
    ordre: int
    titre: str
    detail: str = ""
    echeance: Optional[date] = None
    jours_avant_limite: Optional[int] = None
    faisable: Optional[bool] = None
    urgence: str = "normale"       # critique | haute | normale


def _delai(ref: Referentiel, id_ref: Optional[str]) -> int:
    d = ref.parametres.get("delais_obtention_jours", {})
    return d.get(id_ref, d.get("defaut", 3))


def generer_feuille_route(rapport: RapportConformite, ref: Referentiel,
                          aujourd_hui: Optional[date] = None) -> list[Etape]:
    aujourd_hui = aujourd_hui or date.today()
    limite = rapport.date_limite_remise
    marge = ref.parametres.get("marge_depot_jours", 2)
    echeance_finale = limite - timedelta(days=marge) if limite else None
    etapes: list[Etape] = []

    def ajouter(titre, detail="", echeance=None, urgence="normale", faisable=None):
        jours = (limite - echeance).days if (limite and echeance) else None
        etapes.append(Etape(ordre=len(etapes) + 1, titre=titre, detail=detail, echeance=echeance,
                            jours_avant_limite=jours, faisable=faisable, urgence=urgence))

    def par_statut(statut):
        return [l for l in rapport.lignes_depot if l.statut == statut]

    # 1. Pièces manquantes, la plus longue à obtenir d'abord
    manquantes = sorted(par_statut("manquante"),
                        key=lambda l: _delai(ref, l.piece.id_referentiel), reverse=True)
    for l in manquantes:
        d = _delai(ref, l.piece.id_referentiel)
        faisable = None if echeance_finale is None else aujourd_hui + timedelta(days=d) <= echeance_finale
        ajouter(f"Obtenir : {l.piece.intitule_dce[:90]}",
                f"Délai d'obtention estimé : {d} jours. Enveloppe : {NOMS_ENVELOPPES.get(l.piece.dossier, l.piece.dossier)}.",
                echeance=(aujourd_hui + timedelta(days=d)),
                urgence="critique" if faisable is False else "haute", faisable=faisable)

    # 2. Pièces à corriger
    for l in par_statut("a_corriger"):
        d = _delai(ref, l.piece.id_referentiel)
        faisable = None if echeance_finale is None else aujourd_hui + timedelta(days=d) <= echeance_finale
        ajouter(f"Corriger / renouveler : {l.piece.intitule_dce[:90]}", l.motif,
                echeance=aujourd_hui + timedelta(days=d),
                urgence="critique" if faisable is False else "haute", faisable=faisable)

    # 3. À vérifier à la main
    for l in par_statut("a_verifier"):
        ajouter(f"Vérifier à la main : {l.piece.intitule_dce[:90]}", l.motif, urgence="normale")

    # 4. Assemblage par enveloppe
    for env in ORDRE_ENVELOPPES:
        lignes = [l for l in rapport.lignes_depot if l.piece.dossier == env]
        if lignes:
            ajouter(f"Assembler : {NOMS_ENVELOPPES[env]}", f"{len(lignes)} pièce(s) à joindre.",
                    echeance=echeance_finale)

    # 5. Signature et dépôt
    ajouter("Signer électroniquement les enveloppes",
            "Certificat de signature électronique valide requis.", echeance=echeance_finale)
    ajouter("Déposer sur le portail des marchés publics",
            f"Avant le {limite.isoformat() if limite else '?'} (marge de {marge} jours conseillée).",
            echeance=echeance_finale, urgence="haute")
    return etapes
