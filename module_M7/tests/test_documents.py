from pathlib import Path

PDF = b"%PDF-1.4\n% faux pdf de test\n" + b"0" * 100


def _tender(client, headers):
    return client.post("/tenders", json={"reference": "D-1", "title": "Marché avec DCE"}, headers=headers).json()


def _upload(client, headers, tender_id, name="CPS.pdf", content=PDF, kind="CPS"):
    return client.post(
        f"/tenders/{tender_id}/documents",
        files={"file": (name, content, "application/pdf")},
        data={"kind": kind},
        headers=headers,
    )


def test_upload_list_download_delete(client, auth):
    tender = _tender(client, auth)
    res = _upload(client, auth, tender["id"])
    assert res.status_code == 201, res.text
    doc = res.json()
    assert doc["original_name"] == "CPS.pdf" and doc["kind"] == "CPS" and doc["size_bytes"] == len(PDF)
    assert len(doc["sha256"]) == 64

    assert client.get(f"/tenders/{tender['id']}", headers=auth).json()["documents_count"] == 1
    assert [d["id"] for d in client.get(f"/tenders/{tender['id']}/documents", headers=auth).json()] == [doc["id"]]

    download = client.get(f"/documents/{doc['id']}/download", headers=auth)
    assert download.status_code == 200
    assert download.content == PDF
    assert "CPS.pdf" in download.headers["content-disposition"]
    assert download.headers["x-content-type-options"] == "nosniff"

    assert client.delete(f"/documents/{doc['id']}", headers=auth).status_code == 204
    assert client.get(f"/documents/{doc['id']}/download", headers=auth).status_code == 404
    assert client.get(f"/tenders/{tender['id']}", headers=auth).json()["documents_count"] == 0


def test_upload_rejections(client, auth):
    tender = _tender(client, auth)
    tid = tender["id"]
    assert _upload(client, auth, tid, name="virus.exe", content=b"MZ....").status_code == 400
    assert _upload(client, auth, tid, name="faux.pdf", content=b"pas un pdf").status_code == 400
    assert _upload(client, auth, tid, name="vide.pdf", content=b"").status_code == 400
    assert _upload(client, auth, tid, kind="INCONNU").status_code == 422
    big = b"%PDF-" + b"0" * (1024 * 1024 + 10)  # limite de test = 1 Mo
    assert _upload(client, auth, tid, name="gros.pdf", content=big).status_code == 413
    assert _upload(client, auth, 9999).status_code == 404


def test_filename_is_sanitized_and_no_path_traversal(client, auth, tmp_path):
    tender = _tender(client, auth)
    res = _upload(client, auth, tender["id"], name="../../etc/passwd.pdf")
    assert res.status_code == 201
    assert res.json()["original_name"] == "passwd.pdf"
    from app.config import UPLOAD_DIR

    stored = list(Path(UPLOAD_DIR).rglob("*.pdf"))
    assert len(stored) == 1 and Path(UPLOAD_DIR) in stored[0].parents


def test_isolation_and_auth(client, auth, other_auth):
    tender = _tender(client, auth)
    doc = _upload(client, auth, tender["id"]).json()
    assert client.get(f"/documents/{doc['id']}/download", headers=other_auth).status_code == 404
    assert client.delete(f"/documents/{doc['id']}", headers=other_auth).status_code == 404
    assert client.get(f"/tenders/{tender['id']}/documents", headers=other_auth).status_code == 404
    assert _upload(client, other_auth, tender["id"]).status_code == 404
    assert client.get(f"/documents/{doc['id']}/download").status_code == 401


def test_deleting_tender_removes_files(client, auth):
    from app.config import UPLOAD_DIR

    tender = _tender(client, auth)
    _upload(client, auth, tender["id"])
    assert list(Path(UPLOAD_DIR).rglob("*.pdf"))
    client.delete(f"/tenders/{tender['id']}", headers=auth)
    assert not list(Path(UPLOAD_DIR).rglob("*.pdf"))
