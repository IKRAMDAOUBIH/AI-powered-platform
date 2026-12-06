"""Tests de compatibilité avec les formats réels produits par le Module B."""

import json
from pathlib import Path

from module_D.integration_b import from_module_b_result
from module_D.parsers import parse_bpu_file
from module_D.service import ChiffrageService


def test_parse_module_b_bpu_and_detail_estimatif_json() -> None:
    # Format exact de module_B/exemples/agora_rabat/bpu.json
    bpu_json = json.dumps(
        [
            {
                "numero": "3.1.1",
                "designation": "Equipement compteur général",
                "unite": "Ens",
                "quantite": None,
                "prix_unitaire": None,
                "montant_ht": None,
                "page": 103,
                "file": "DCE\\2-CPS-LOT-FLUIDES-SEPT-2026.pdf",
            }
        ]
    ).encode("utf-8")

    doc_bpu = parse_bpu_file("bpu.json", bpu_json)
    assert len(doc_bpu.lignes) == 1
    assert doc_bpu.lignes[0].numero_prix == "3.1.1"
    assert doc_bpu.lignes[0].quantite == 0.0
    assert doc_bpu.lignes[0].page == 103

    # Format exact de module_B/exemples/agora_rabat/detail_estimatif.json
    de_json = json.dumps(
        {
            "lignes": [
                {
                    "numero": "3.1.1",
                    "designation": "Equipement compteur général",
                    "unite": "Ens",
                    "quantite": 1.0,
                    "prix_unitaire": 4500.0,
                    "montant_ht": 4500.0,
                    "page": 103,
                    "file": "DCE\\2-CPS-LOT-FLUIDES-SEPT-2026.pdf",
                }
            ]
        }
    ).encode("utf-8")

    doc_de = parse_bpu_file("detail_estimatif.json", de_json)
    assert len(doc_de.lignes) == 1
    assert doc_de.lignes[0].quantite == 1.0
    assert doc_de.lignes[0].prix_unitaire_ht == 4500.0


def test_parse_module_b_result_json_and_run_pipeline() -> None:
    result_payload = {
        "reference": {"value": "AO-01/2026"},
        "objet": {"value": "Travaux de réhabilitation"},
        "estimation_mad": {
            "value": 120000.0,
            "excerpt": "Montant estimé à 120 000,00 DH TTC",
        },
        "bpu": [
            {
                "numero": "1.1",
                "designation": "Terrassement en déblais terrain ordinaire",
                "unite": "m3",
                "quantite": None,
                "prix_unitaire": 85.0,
                "montant_ht": None,
            }
        ],
        "detail_estimatif": [
            {
                "numero": "1.1",
                "designation": "Terrassement en déblais terrain ordinaire",
                "unite": "m3",
                "quantite": 100.0,
                "prix_unitaire": None,
                "montant_ht": None,
            }
        ],
    }

    doc, estimation_ht = from_module_b_result(result_payload)
    assert doc.titre == "Travaux de réhabilitation"
    assert estimation_ht == 100000.0
    assert doc.lignes[0].quantite == 100.0
    assert doc.lignes[0].prix_unitaire_ht == 85.0

    service = ChiffrageService()
    analyse = service.analyser_complet(doc, estimation_acheteur_ht=estimation_ht)
    assert analyse.chiffrage.total_ht_net == 8500.0
    assert analyse.comparaison_reference.nb_conformes == 1


def test_real_module_b_agora_rabat_files() -> None:
    agora_dir = Path(__file__).resolve().parents[2] / "module_B" / "exemples" / "agora_rabat"
    if not agora_dir.exists():
        return

    csv_doc = parse_bpu_file("detail_estimatif.csv", (agora_dir / "detail_estimatif.csv").read_bytes())
    assert len(csv_doc.lignes) == 214

    json_doc = parse_bpu_file("detail_estimatif.json", (agora_dir / "detail_estimatif.json").read_bytes())
    assert len(json_doc.lignes) == 214

    result_payload = json.loads((agora_dir / "result.json").read_text(encoding="utf-8"))
    res_doc, est_ht = from_module_b_result(result_payload)
    assert len(res_doc.lignes) == 214
    assert est_ht is not None and est_ht > 0

