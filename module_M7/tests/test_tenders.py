import json
from pathlib import Path

MODULE_A_DATA = Path(__file__).resolve().parents[2] / "module_A" / "data" / "processed"


def _tender(client, headers, **overrides):
    payload = {"reference": "AO-1", "title": "Travaux de voirie", "buyer": "Commune X", "type": "travaux",
               "domain": "BTP", "region": "Souss-Massa", "estimated_budget": "1500000.50",
               "deadline": "2027-03-01T10:00:00Z", "relevance_score": 62.5}
    payload.update(overrides)
    return client.post("/tenders", json=payload, headers=headers)


def test_crud_and_defaults(client, auth):
    res = _tender(client, auth)
    assert res.status_code == 201
    tender = res.json()
    assert tender["follow_up"] == "a_etudier"
    assert tender["documents_count"] == 0
    assert float(tender["estimated_budget"]) == 1500000.50

    patched = client.patch(
        f"/tenders/{tender['id']}", json={"follow_up": "en_preparation", "notes": "À voir"}, headers=auth
    )
    assert patched.status_code == 200
    assert patched.json()["follow_up"] == "en_preparation"
    assert patched.json()["title"] == "Travaux de voirie"

    assert client.delete(f"/tenders/{tender['id']}", headers=auth).status_code == 204
    assert client.get(f"/tenders/{tender['id']}", headers=auth).status_code == 404


def test_validation(client, auth):
    assert _tender(client, auth, title="ab").status_code == 422
    assert _tender(client, auth, type="inconnu").status_code == 422
    assert _tender(client, auth, estimated_budget="-5").status_code == 422
    assert _tender(client, auth, relevance_score=101).status_code == 422
    assert _tender(client, auth, follow_up="nimporte").status_code == 422
    assert _tender(client, auth, company_id=999).status_code == 422
    assert client.patch("/tenders/1", json={"title": None}, headers=auth).status_code in (404, 422)


def test_reference_unique_per_owner(client, auth, other_auth):
    assert _tender(client, auth).status_code == 201
    assert _tender(client, auth).status_code == 409
    assert _tender(client, other_auth).status_code == 201
    other = _tender(client, auth, reference="AO-2").json()
    assert client.patch(f"/tenders/{other['id']}", json={"reference": "AO-1"}, headers=auth).status_code == 409


def test_cannot_attach_foreign_company(client, auth, other_auth):
    company = client.post("/companies", json={"name": "Société de Bob"}, headers=other_auth).json()
    assert _tender(client, auth, reference="Z", company_id=company["id"]).status_code == 422


def test_isolation(client, auth, other_auth):
    tender = _tender(client, auth).json()
    assert client.get(f"/tenders/{tender['id']}", headers=other_auth).status_code == 404
    assert client.patch(f"/tenders/{tender['id']}", json={"notes": "x"}, headers=other_auth).status_code == 404
    assert client.delete(f"/tenders/{tender['id']}", headers=other_auth).status_code == 404
    assert client.get("/tenders", headers=other_auth).json()["total"] == 0
    assert client.get("/tenders/facets", headers=other_auth).json()["domains"] == []


def test_list_filters_sort_pagination(client, auth):
    rows = [
        ("A1", "Route nationale", "BTP", "travaux", "Souss-Massa", 80, "2027-01-10T00:00:00Z", "a_etudier"),
        ("A2", "Serveurs informatiques", "Informatique", "fournitures", "Rabat-Salé-Kénitra", 30, "2027-02-10T00:00:00Z", "depose"),
        ("A3", "Maintenance logicielle", "Informatique", "services", "Souss-Massa", 55, None, "a_etudier"),
        ("A4", "Pont", "BTP", "travaux", "Fès-Meknès", 10, "2027-01-05T00:00:00Z", "cloture"),
    ]
    for ref, title, domain, typ, region, score, deadline, follow in rows:
        assert _tender(client, auth, reference=ref, title=title, domain=domain, type=typ, region=region,
                       relevance_score=score, deadline=deadline, follow_up=follow).status_code == 201

    def total(qs):
        res = client.get(f"/tenders?{qs}", headers=auth)
        assert res.status_code == 200, res.text
        return res.json()["total"]

    assert total("") == 4
    assert total("q=informatique") == 2
    assert total("q=A3") == 1
    assert total("follow_up=a_etudier") == 2
    assert total("type=travaux") == 2
    assert total("domain=BTP") == 2
    assert total("region=souss") == 2
    assert total("min_score=50") == 2
    assert total("deadline_from=2027-01-08T00:00:00Z&deadline_to=2027-12-31T00:00:00Z") == 2

    by_score = client.get("/tenders?sort=relevance_score&order=desc", headers=auth).json()["items"]
    assert [t["reference"] for t in by_score] == ["A1", "A3", "A2", "A4"]

    by_deadline = client.get("/tenders?sort=deadline&order=asc", headers=auth).json()["items"]
    assert [t["reference"] for t in by_deadline] == ["A4", "A1", "A2", "A3"]  # sans échéance en dernier

    page = client.get("/tenders?page_size=3&page=2", headers=auth).json()
    assert page["total"] == 4 and page["pages"] == 2 and len(page["items"]) == 1

    assert client.get("/tenders?follow_up=bidon", headers=auth).status_code == 422
    assert client.get("/tenders?sort=password", headers=auth).status_code == 422

    client.post("/tenders", json={"reference": "A5", "title": "Multi-régions", "region": "Oriental, Tanger-Tétouan-Al Hoceïma"}, headers=auth)
    facets = client.get("/tenders/facets", headers=auth).json()
    assert "Oriental" in facets["regions"] and "Tanger-Tétouan-Al Hoceïma" in facets["regions"]
    assert not any("," in region for region in facets["regions"])
    assert facets["domains"] == ["BTP", "Informatique"]
    assert facets["types"] == ["fournitures", "services", "travaux"]


def test_import_module_a_formats(client, auth):
    payload = {
        "items": [
            {  # format « live » enrichi
                "reference": "01/2027", "id": "01/2027", "title": "Travaux d'extension des réseaux HTA/BT",
                "estimated_budget": 1386563.64, "buyer": "Collectivité de KARIAT", "deadline": "Jeu 07 Jan 2027 11:00",
                "execution_location": "KENITRA", "source": "marchespublics.gov.ma", "url": "https://exemple.ma/a",
                "dce_url": "https://exemple.ma/dce", "type": "travaux", "domain": "Électricité",
                "region": ["Rabat-Salé-Kénitra"], "relevance_score": 7.5, "status": "Not sufficiently relevant",
                "provisional_deposit": "20 000,00 MAD", "dce_size": "46,4 Mo",
            },
            {  # format « échantillon »
                "id": "AO-2026-001", "title": "Construction d'un établissement scolaire", "buyer": "Ministère",
                "region": "Souss-Massa", "type": "travaux", "estimated_budget": 2500000, "deadline": "2026-12-15",
                "source": "marchespublics.gov.ma",
            },
            {"reference": "X-3", "title": "Type inconnu", "type": "non déterminé", "deadline": "date illisible"},
            {"title": "Sans référence"},
            {"reference": "X-5"},
        ]
    }
    res = client.post("/tenders/import", json=payload, headers=auth)
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["created"], body["updated"], body["skipped"]) == (3, 0, 0)
    assert {e["index"] for e in body["errors"]} == {3, 4}
    assert any("Type" in w["message"] for w in body["warnings"])
    assert any("Date limite" in w["message"] for w in body["warnings"])

    items = client.get("/tenders?sort=title&order=asc&page_size=50", headers=auth).json()["items"]
    live = next(t for t in items if t["reference"] == "01/2027")
    assert live["deadline"].startswith("2027-01-07T11:00")
    assert live["region"] == "Rabat-Salé-Kénitra"
    assert live["relevance_label"] == "Not sufficiently relevant"
    assert live["extra"]["provisional_deposit"] == "20 000,00 MAD"
    sample = next(t for t in items if t["reference"] == "AO-2026-001")
    assert sample["deadline"].startswith("2026-12-15")


def test_import_is_idempotent_and_preserves_user_followup(client, auth):
    item = {"reference": "R-1", "title": "Titre initial", "type": "services"}
    assert client.post("/tenders/import", json={"items": [item]}, headers=auth).json()["created"] == 1
    tender = client.get("/tenders", headers=auth).json()["items"][0]
    client.patch(f"/tenders/{tender['id']}", json={"follow_up": "depose", "notes": "Mes notes"}, headers=auth)

    item["title"] = "Titre mis à jour"
    again = client.post("/tenders/import", json={"items": [item]}, headers=auth).json()
    assert (again["created"], again["updated"]) == (0, 1)
    refreshed = client.get(f"/tenders/{tender['id']}", headers=auth).json()
    assert refreshed["title"] == "Titre mis à jour"
    assert refreshed["follow_up"] == "depose" and refreshed["notes"] == "Mes notes"

    skipped = client.post("/tenders/import", json={"items": [item], "on_conflict": "skip"}, headers=auth).json()
    assert skipped["skipped"] == 1
    assert client.get("/tenders", headers=auth).json()["total"] == 1


def test_import_duplicates_in_same_payload_and_company_link(client, auth):
    company = client.post("/companies", json={"name": "Ma société"}, headers=auth).json()
    items = [{"reference": "D-1", "title": "Premier"}, {"reference": "D-1", "title": "Doublon dans le lot"}]
    body = client.post("/tenders/import", json={"items": items, "company_id": company["id"]}, headers=auth).json()
    assert (body["created"], body["updated"]) == (1, 1)
    assert client.get(f"/tenders?company_id={company['id']}", headers=auth).json()["total"] == 1
    bad = client.post("/tenders/import", json={"items": items, "company_id": 4242}, headers=auth)
    assert bad.status_code == 422


def test_import_limits(client, auth):
    assert client.post("/tenders/import", json={"items": []}, headers=auth).status_code == 422
    too_many = [{"reference": str(i), "title": "Titre"} for i in range(1001)]
    assert client.post("/tenders/import", json={"items": too_many}, headers=auth).status_code == 422


def test_import_real_module_a_files(client, auth):
    """Import des vrais fichiers JSON du module A (lecture seule), si présents."""
    files = [MODULE_A_DATA / "enriched_tenders.json", MODULE_A_DATA / "live_enriched_tenders.json"]
    available = [f for f in files if f.exists()]
    if not available:
        import pytest
        pytest.skip("Données du module A absentes")
    for file in available:
        data = json.loads(file.read_text(encoding="utf-8-sig"))
        res = client.post("/tenders/import", json={"items": data}, headers=auth)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["errors"] == [], body["errors"]
        assert body["created"] + body["updated"] == len(data)
