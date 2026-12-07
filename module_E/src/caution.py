"""E.4 — Contrôle croisé de la caution : montant du document bancaire vs montant du DCE."""
from __future__ import annotations

import re
from typing import Optional

from referentiel import normaliser
from schemas import ControleCaution, Justificatif

# nombre avec séparateurs (espaces, points, virgules) suivi d'une devise
_MONTANT = re.compile(
    #r"(\d{1,3}(?:[   .,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*(?:dh|mad|dirhams?)\b",
    r"(\d{1,3}(?:[\s\u00A0\u202F.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*(?:dh|mad|dirhams?)\b",
    re.IGNORECASE)
_MOTS_CAUTION = ("caution", "garantie", "somme de", "montant", "cautionnement")


def normaliser_montant(brut: str) -> Optional[float]:
    """« 227.800,00 » / « 227 800,00 » / « 227,800.00 » / « 227800 » -> 227800.0"""
    #s = re.sub(r"[   ]", "", brut.strip())
    s = re.sub(r"[\s\u00A0\u202F]", "", brut.strip())
    
    if not s:
        return None
    pt, vi = s.rfind("."), s.rfind(",")
    if pt != -1 and vi != -1:                       # les deux : le dernier est la décimale
        dec = max(pt, vi)
        entier, decimale = s[:dec], s[dec + 1:]
        entier = re.sub(r"[.,]", "", entier)
    elif pt != -1 or vi != -1:                      # un seul type de séparateur
        sep = max(pt, vi)
        if s.count(s[sep]) > 1 or len(s) - sep - 1 == 3:   # 227.800 ou 1.250.000 : milliers
            entier, decimale = re.sub(r"[.,]", "", s), ""
        else:                                              # 15,5 ou 227800,00 : décimale
            entier, decimale = s[:sep], s[sep + 1:]
    else:
        entier, decimale = s, ""
    try:
        return float(entier + ("." + decimale if decimale else ""))
    except ValueError:
        return None


def extraire_montants(texte: str) -> list[tuple[float, int]]:
    """[(montant, position)] pour tous les montants suivis de DH / MAD / dirhams."""
    res = []
    for m in _MONTANT.finditer(texte):
        v = normaliser_montant(m.group(1))
        if v is not None and v > 0:
            res.append((v, m.start()))
    return res


def extraire_montant_caution(texte: str) -> Optional[float]:
    """Montant le plus proche d'un mot-clé (caution, garantie, somme de...) ; sinon le plus grand."""
    montants = extraire_montants(texte)
    if not montants:
        return None
    bas = normaliser(texte)
    candidats = []
    for v, pos in montants:
        fenetre = normaliser(texte[max(0, pos - 120): pos])
        if any(mot in fenetre for mot in _MOTS_CAUTION):
            candidats.append(v)
    return max(candidats) if candidats else max(v for v, _ in montants)


def controler_caution(justificatif: Justificatif, montant_dce: Optional[float],
                      reference_ao: Optional[str], tolerance_mad: float = 0.01) -> ControleCaution:
    motifs: list[str] = []
    montant_banque = justificatif.montant_mad
    if montant_banque is None and justificatif.texte:
        montant_banque = extraire_montant_caution(justificatif.texte)

    if montant_dce is None:
        return ControleCaution(statut="a_verifier", montant_banque_mad=montant_banque,
                               motifs=["Montant de la caution absent de la sortie du module B"])
    if montant_banque is None:
        return ControleCaution(statut="a_verifier", montant_dce_mad=montant_dce,
                               motifs=["Montant non lu sur le document bancaire : vérifier à la main"])

    statut = "conforme"
    if montant_banque < montant_dce - tolerance_mad:
        statut = "a_corriger"
        motifs.append(f"Montant bancaire {montant_banque:,.2f} MAD inférieur au DCE {montant_dce:,.2f} MAD")
    elif montant_banque > montant_dce + tolerance_mad:
        statut = "a_verifier"
        motifs.append(f"Montant bancaire {montant_banque:,.2f} MAD supérieur au DCE {montant_dce:,.2f} MAD")
    else:
        motifs.append("Montant identique au DCE")

    ref_ok = None
    if reference_ao and justificatif.texte:
        ref_ok = normaliser(reference_ao) in normaliser(justificatif.texte)
        if not ref_ok:
            motifs.append(f"Référence de l'appel d'offres « {reference_ao} » introuvable sur le document")
            if statut == "conforme":
                statut = "a_verifier"
    return ControleCaution(statut=statut, montant_dce_mad=montant_dce,
                           montant_banque_mad=montant_banque, reference_trouvee=ref_ok, motifs=motifs)
