"""Tests d'intégration API M7 de bout en bout : pont Module B, RAG, C.6, export DOCX et versions."""

from __future__ import annotations

import io
import json
from pathlib import Path

import fitz
from docx import Document

from app.services import module_c_service
from module_C.generation import FakeLLMClient
from module_C.indexing import HashEmbeddingProvider

REPO_ROOT = Path(__file__).resolve().parents[2]
AGORA_RESULT_JSON = REPO_ROOT / "module_B" / "exemples" / "agora_rabat" / "result.json"


def _make_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((40, 60), text, fontsize=11)
    return doc.tobytes()


def _patch_ai_engines(monkeypatch):
    emb = HashEmbeddingProvider(dimension=1024)

    def _faithful_llm(system: str, user: str) -> str:
        cit = "[S1]" if "[S1]" in user else ""
        return (
            f"### Synthèse opérationnelle\n"
            f"Les moyens matériels mobilisés incluent 3 pompes d'épreuve hydraulique 40 bars "
            f"et 2 postes de soudure PEHD {cit}.\n"
            f"[INFORMATION MANQUANTE : Joindre le certificat d'étalonnage 2026 — exigé par REQ-009]\n"
        )

    llm = FakeLLMClient(_faithful_llm, model_name="fake-m7-test")
    monkeypatch.setenv("MODULE_C_RETRIEVAL_MIN_COSINE", "0.05")
    monkeypatch.setattr(module_c_service, "get_embedding_provider", lambda settings=None: emb)
    monkeypatch.setattr(module_c_service, "get_llm_client", lambda settings=None: llm)
    return emb, llm


def test_dce_analysis_import_and_pipeline_sync(client, auth, other_auth):
    tender = client.post(
        "/tenders",
        json={"reference": "008/2026", "title": "Centre Agora Rabat - Lot Fluides"},
        headers=auth,
    ).json()
    tender_id = tender["id"]

    # Avant import -> 404
    assert client.get(f"/tenders/{tender_id}/dce-analysis", headers=auth).status_code == 404

    # Payload invalide -> 422
    bad = client.post(
        f"/tenders/{tender_id}/dce-analysis/import",
        json={"estimation_mad": "pas-un-objet-sourced"},
        headers=auth,
    )
    assert bad.status_code == 422

    # Import réel du `result.json` produit par Module B
    real_data = json.loads(AGORA_RESULT_JSON.read_text(encoding="utf-8"))
    imp = client.post(
        f"/tenders/{tender_id}/dce-analysis/import",
        json=real_data,
        headers=auth,
    )
    assert imp.status_code == 201, imp.text
    snap = imp.json()
    assert snap["source"] == "module_b_json"
    assert snap["context"]["reference"] == "008/2026"
    assert len(snap["requirements"]) == 22
    assert len(snap["administrative_checklist"]) == 10

    # Isolation
    assert client.get(f"/tenders/{tender_id}/dce-analysis", headers=other_auth).status_code == 404

    # Sync par exécution réelle du pipeline Module B (--no-llm) sur un PDF DCE téléversé dans M7
    dce_pdf = _make_pdf(
        "REGLEMENT DE LA CONSULTATION\n"
        "Objet : Travaux de climatisation et plomberie.\n"
        "Estimation : 1 200 000,00 DH TTC.\n"
        "Cautionnement provisoire : 20 000,00 DH.\n"
        "Delai d'execution : 6 mois.\n"
        "Date limite de remise des plis : 15/06/2027 a 10h00.\n"
    )
    up_dce = client.post(
        f"/tenders/{tender_id}/documents",
        data={"kind": "RC"},
        files={"file": ("RC_Test.pdf", dce_pdf, "application/pdf")},
        headers=auth,
    )
    assert up_dce.status_code == 201

    sync_res = client.post(
        f"/tenders/{tender_id}/dce-analysis/sync",
        json={"mode": "pipeline", "no_llm": True},
        headers=auth,
    )
    assert sync_res.status_code == 201, sync_res.text
    synced = sync_res.json()
    assert synced["source"] == "module_b_pipeline"
    assert synced["context"]["execution_delay_days"] == 180


def test_full_proposal_lifecycle_generate_edit_verify_export_restore(client, auth, other_auth, monkeypatch):
    _patch_ai_engines(monkeypatch)

    # 1. Créer entreprise + appel d'offres + importer snapshot Module B
    company_id = client.post(
        "/companies",
        json={"name": "Atlas Fluides SARL", "description": "Génie climatique"},
        headers=auth,
    ).json()["id"]
    tender_id = client.post(
        "/tenders",
        json={"reference": "008/2026", "title": "Agora Rabat Lot Fluides", "company_id": company_id},
        headers=auth,
    ).json()["id"]

    real_data = json.loads(AGORA_RESULT_JSON.read_text(encoding="utf-8"))
    assert (
        client.post(
            f"/tenders/{tender_id}/dce-analysis/import", json=real_data, headers=auth
        ).status_code
        == 201
    )

    # 2. Téléverser et indexer un document entreprise
    mat_pdf = _make_pdf(
        "PARC MATERIEL ET EQUIPEMENTS TECHNIQUES\n"
        "3 pompes d'epreuve hydraulique 40 bars et 2 postes de soudure PEHD electrofusion.\n"
    )
    up = client.post(
        "/company-documents",
        data={"company_id": str(company_id), "doc_type": "materiel"},
        files={"file": ("Materiel.pdf", mat_pdf, "application/pdf")},
        headers=auth,
    )
    assert up.status_code == 201
    assert (
        client.post(
            "/company-documents/index",
            json={"company_id": company_id, "async_mode": False},
            headers=auth,
        ).status_code
        == 202
    )

    # 3. Créer un mémoire technique -> 9 sections initialisées
    created = client.post(
        "/proposals",
        json={"tender_id": tender_id, "company_id": company_id},
        headers=auth,
    )
    assert created.status_code == 201, created.text
    prop = created.json()
    prop_id = prop["id"]
    assert len(prop["sections"]) == 9
    assert all(s["status"] == "empty" for s in prop["sections"])

    # Isolation
    assert client.get(f"/proposals/{prop_id}", headers=other_auth).status_code == 404

    # 4. Génération d'une section (`moyens_materiels`)
    gen_sec = client.post(
        f"/proposals/{prop_id}/sections/moyens_materiels/generate",
        json={"top_k": 3},
        headers=auth,
    )
    assert gen_sec.status_code == 200, gen_sec.text
    sec_data = gen_sec.json()
    assert sec_data["status"] == "generated"
    assert "3 pompes" in sec_data["content_markdown"]
    assert len(sec_data["sources_json"]) >= 1
    assert len(sec_data["missing_info"]) == 1

    # 5. Édition manuelle -> protège contre écrasement accidentel (409 sans force_overwrite)
    edited = client.patch(
        f"/proposals/{prop_id}/sections/moyens_materiels",
        json={"content_markdown": "### Matériel validé V1\n3 pompes d'épreuve hydraulique 40 bars [S1]."},
        headers=auth,
    )
    assert edited.status_code == 200
    assert edited.json()["is_edited"] is True
    assert edited.json()["status"] == "edited"

    conflict = client.post(
        f"/proposals/{prop_id}/sections/moyens_materiels/generate",
        json={"force_overwrite": False},
        headers=auth,
    )
    assert conflict.status_code == 409

    # Génération globale sur les autres sections vides (force_overwrite=False préserve la section éditée!)
    gen_all = client.post(
        f"/proposals/{prop_id}/generate-all",
        json={"async_mode": False, "force_overwrite": False},
        headers=auth,
    )
    assert gen_all.status_code == 202
    detail = client.get(f"/proposals/{prop_id}", headers=auth).json()
    mat_sec = next(s for s in detail["sections"] if s["section_key"] == "moyens_materiels")
    assert "Matériel validé V1" in mat_sec["content_markdown"]

    # 6. Contrôle qualité C.6
    ver = client.post(f"/proposals/{prop_id}/verify", json={"use_llm": False}, headers=auth)
    assert ver.status_code == 200, ver.text
    ver_body = ver.json()
    assert 0.0 <= ver_body["coverage_score"] <= 100.0
    assert 0.0 <= ver_body["faithfulness_score"] <= 100.0
    assert len(client.get(f"/proposals/{prop_id}/verifications", headers=auth).json()) == 1

    # 7. Export DOCX v1 + téléchargement binaire vérifié via python-docx
    exp1 = client.post(
        f"/proposals/{prop_id}/export/docx",
        json={"label": "Version initiale"},
        headers=auth,
    )
    assert exp1.status_code == 201, exp1.text
    v1 = exp1.json()
    assert v1["version_number"] == 1
    assert v1["docx_size_bytes"] > 10_000

    dl1 = client.get(f"/proposals/{prop_id}/versions/1/download", headers=auth)
    assert dl1.status_code == 200
    assert dl1.content.startswith(b"PK\x03\x04")
    word_doc = Document(io.BytesIO(dl1.content))
    word_text = "\n".join(p.text for p in word_doc.paragraphs)
    assert "MÉMOIRE TECHNIQUE" in word_text
    assert "Matériel validé V1" in word_text

    # 8. Édition V2 + export v2 + restauration v1
    client.patch(
        f"/proposals/{prop_id}/sections/moyens_materiels",
        json={"content_markdown": "### Matériel V2 modifié\nTexte V2 [S1]."},
        headers=auth,
    )
    exp2 = client.post(
        f"/proposals/{prop_id}/export/docx",
        json={"label": "Version 2"},
        headers=auth,
    )
    assert exp2.status_code == 201
    assert len(client.get(f"/proposals/{prop_id}/versions", headers=auth).json()) == 2

    restored = client.post(f"/proposals/{prop_id}/versions/1/restore", headers=auth)
    assert restored.status_code == 200
    restored_mat = next(
        s for s in restored.json()["sections"] if s["section_key"] == "moyens_materiels"
    )
    assert "Matériel validé V1" in restored_mat["content_markdown"]

    # 9. Suppression propre + vérification OpenAPI
    assert client.delete(f"/proposals/{prop_id}", headers=auth).status_code == 204
    assert client.get(f"/proposals/{prop_id}", headers=auth).status_code == 404

    openapi = client.get("/openapi.json").json()
    assert "/company-documents" in openapi["paths"]
    assert "/proposals/{proposal_id}/export/docx" in openapi["paths"]
