"""Tests d'intégration API M7 + PostgreSQL/pgvector pour les documents entreprise (C.1, C.2, C.3)."""

from __future__ import annotations

import io

import fitz
from docx import Document

from app.services import module_c_service
from module_C.indexing import HashEmbeddingProvider


def _make_cv_docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("Curriculum Vitae", level=1)
    doc.add_paragraph("Nom et prénom : Karim Benali")
    doc.add_paragraph("Poste : Chef de projet Génie Climatique et Fluides (12 ans d'expérience)")
    doc.add_paragraph("CIN : AB452819")
    doc.add_paragraph("Téléphone : +212 6 61 23 45 67")
    doc.add_paragraph("Email : karim.benali@exemple-fictif.ma")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_materiel_pdf_bytes() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (50, 60),
        "PARC MATERIEL ET EQUIPEMENTS TECHNIQUES (2025)\n"
        "3 pompes d'epreuve hydraulique 40 bars avec manometre etalonne.\n"
        "2 postes de soudure PEHD par electrofusion.\n"
        "Controle qualite ISO 9001:2015.\n",
        fontsize=11,
    )
    return doc.tobytes()


def _patch_embedder(monkeypatch):
    emb = HashEmbeddingProvider(dimension=1024)
    monkeypatch.setattr(module_c_service, "get_embedding_provider", lambda settings=None: emb)
    return emb


def test_company_documents_auth_validation_and_isolation(client, auth, other_auth):
    # Sans JWT -> 401
    assert client.get("/company-documents").status_code == 401

    company_id = client.post(
        "/companies", json={"name": "Atlas Fluides"}, headers=auth
    ).json()["id"]

    # Rejet format non supporté (.txt) et faux PDF
    bad_ext = client.post(
        "/company-documents",
        data={"company_id": str(company_id)},
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=auth,
    )
    assert bad_ext.status_code == 400

    spoofed = client.post(
        "/company-documents",
        data={"company_id": str(company_id)},
        files={"file": ("faux.pdf", b"not a pdf", "application/pdf")},
        headers=auth,
    )
    assert spoofed.status_code == 400

    # Upload CV DOCX valide -> classification auto 'cv' + anonymisation PII
    cv_bytes = _make_cv_docx_bytes()
    up = client.post(
        "/company-documents",
        data={"company_id": str(company_id)},
        files={
            "file": (
                "CV_Chef_Projet.docx",
                cv_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=auth,
    )
    assert up.status_code == 201, up.text
    doc = up.json()
    assert doc["doc_type"] == "cv"
    assert doc["anonymized"] is True
    assert doc["anonymization_stats"]["total_masked"] >= 3
    assert doc["index_status"] == "pending"

    # Isolation multi-utilisateur (404 partout pour other_auth)
    assert client.get(f"/company-documents/{doc['id']}", headers=other_auth).status_code == 404
    assert client.patch(
        f"/company-documents/{doc['id']}", json={"doc_type": "rh"}, headers=other_auth
    ).status_code == 404
    assert client.delete(f"/company-documents/{doc['id']}", headers=other_auth).status_code == 404
    assert client.post(
        "/company-documents/index",
        json={"company_id": company_id, "async_mode": False},
        headers=other_auth,
    ).status_code == 404
    assert client.post(
        "/company-documents/retrieve",
        json={"company_id": company_id, "query": "pompes PEHD"},
        headers=other_auth,
    ).status_code == 404


def test_company_documents_upload_index_pgvector_retrieve_patch_delete(client, auth, monkeypatch):
    _patch_embedder(monkeypatch)
    company_id = client.post(
        "/companies", json={"name": "Atlas Fluides"}, headers=auth
    ).json()["id"]

    # 1. Upload CV + PDF matériel
    r1 = client.post(
        "/company-documents",
        data={"company_id": str(company_id)},
        files={
            "file": (
                "CV_Karim.docx",
                _make_cv_docx_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=auth,
    )
    assert r1.status_code == 201
    cv_id = r1.json()["id"]

    r2 = client.post(
        "/company-documents",
        data={"company_id": str(company_id)},
        files={"file": ("Parc_Materiel.pdf", _make_materiel_pdf_bytes(), "application/pdf")},
        headers=auth,
    )
    assert r2.status_code == 201
    mat_id = r2.json()["id"]
    assert r2.json()["doc_type"] == "materiel"

    # Liste paginée + filtres
    listing = client.get(f"/company-documents?company_id={company_id}&doc_type=materiel", headers=auth).json()
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == mat_id

    # 2. Indexation réelle dans PostgreSQL + pgvector
    idx_res = client.post(
        "/company-documents/index",
        json={"company_id": company_id, "async_mode": False},
        headers=auth,
    )
    assert idx_res.status_code == 202, idx_res.text
    body = idx_res.json()
    assert body["status"] == "completed"
    assert body["documents_targeted"] == 2
    assert body["indexed_count"] == 2
    assert body["error_count"] == 0

    mat_after = client.get(f"/company-documents/{mat_id}", headers=auth).json()
    assert mat_after["index_status"] == "indexed"
    assert mat_after["chunk_count"] >= 1

    # 3. Recherche hybride PostgreSQL (pgvector + FTS français)
    ret = client.post(
        "/company-documents/retrieve",
        json={
            "company_id": company_id,
            "query": "pompes epreuve hydraulique soudure PEHD",
            "doc_types": ["materiel"],
            "min_score": 0.10,
            "top_k": 5,
        },
        headers=auth,
    )
    assert ret.status_code == 200, ret.text
    ret_body = ret.json()
    assert len(ret_body["evidences"]) >= 1
    assert ret_body["evidences"][0]["document_id"] == mat_id
    assert ret_body["evidences"][0]["citation_id"] == "S1"

    # Requête hors domaine -> 0 extrait retourné
    ood = client.post(
        "/company-documents/retrieve",
        json={
            "company_id": company_id,
            "query": "tracteurs agricoles semences ble irrigation",
            "min_score": 0.45,
        },
        headers=auth,
    )
    assert ood.status_code == 200
    assert ood.json()["evidences"] == []

    # 4. PATCH réinitialise l'indexation et purge les chunks obsolètes
    patched = client.patch(
        f"/company-documents/{cv_id}",
        json={"doc_type": "rh"},
        headers=auth,
    )
    assert patched.status_code == 200
    assert patched.json()["doc_type"] == "rh"
    assert patched.json()["index_status"] == "pending"
    assert patched.json()["chunk_count"] == 0

    # 5. Suppression
    assert client.delete(f"/company-documents/{mat_id}", headers=auth).status_code == 204
    assert client.get(f"/company-documents/{mat_id}", headers=auth).status_code == 404
