def _create(client, headers, **overrides):
    payload = {"name": "Atlas Travaux", "email": "contact@atlas.ma", "description": "BTP"}
    payload.update(overrides)
    return client.post("/companies", json=payload, headers=headers)


def test_crud_cycle(client, auth):
    created = _create(client, auth)
    assert created.status_code == 201
    company = created.json()
    assert company["name"] == "Atlas Travaux" and company["id"]

    assert client.get(f"/companies/{company['id']}", headers=auth).json()["email"] == "contact@atlas.ma"

    patched = client.patch(
        f"/companies/{company['id']}", json={"description": "Génie civil"}, headers=auth
    )
    assert patched.status_code == 200
    assert patched.json()["description"] == "Génie civil"
    assert patched.json()["name"] == "Atlas Travaux"  # champ non fourni : inchangé

    cleared = client.patch(f"/companies/{company['id']}", json={"email": None}, headers=auth)
    assert cleared.json()["email"] is None

    assert client.delete(f"/companies/{company['id']}", headers=auth).status_code == 204
    assert client.get(f"/companies/{company['id']}", headers=auth).status_code == 404


def test_validation(client, auth):
    assert _create(client, auth, name="A").status_code == 422
    assert _create(client, auth, email="pas-un-email").status_code == 422
    assert client.patch("/companies/1", json={"name": None}, headers=auth).status_code in (404, 422)


def test_empty_optional_fields_become_null(client, auth):
    res = _create(client, auth, email="  ", description="")
    assert res.status_code == 201
    assert res.json()["email"] is None and res.json()["description"] is None


def test_unique_name_per_owner_case_insensitive(client, auth, other_auth):
    assert _create(client, auth).status_code == 201
    assert _create(client, auth, name="ATLAS travaux").status_code == 409
    # un autre utilisateur peut utiliser le même nom
    assert _create(client, other_auth).status_code == 201


def test_isolation_between_users(client, auth, other_auth):
    company = _create(client, auth).json()
    assert client.get(f"/companies/{company['id']}", headers=other_auth).status_code == 404
    assert client.patch(f"/companies/{company['id']}", json={"name": "Piraté"}, headers=other_auth).status_code == 404
    assert client.delete(f"/companies/{company['id']}", headers=other_auth).status_code == 404
    assert client.get("/companies", headers=other_auth).json()["total"] == 0
    assert client.get(f"/companies/{company['id']}", headers=auth).json()["name"] == "Atlas Travaux"


def test_search_sort_pagination(client, auth):
    for i in range(1, 8):
        _create(client, auth, name=f"Société {i:02d}", email=f"s{i}@ex.ma", description="Informatique" if i % 2 else "BTP")
    _create(client, auth, name="100% Pur_Test", description="caractères spéciaux")

    page1 = client.get("/companies?page_size=3&sort=name&order=asc", headers=auth).json()
    assert page1["total"] == 8 and page1["pages"] == 3 and len(page1["items"]) == 3
    assert page1["items"][0]["name"] == "100% Pur_Test"
    last = client.get("/companies?page_size=3&page=3&sort=name&order=asc", headers=auth).json()
    assert len(last["items"]) == 2

    assert client.get("/companies?q=informatique", headers=auth).json()["total"] == 4
    # % et _ sont traités littéralement (pas de joker SQL)
    assert client.get("/companies?q=100%25", headers=auth).json()["total"] == 1
    assert client.get("/companies?q=Pur_Test", headers=auth).json()["total"] == 1
    assert client.get("/companies?q=%25", headers=auth).json()["total"] == 1

    assert client.get("/companies?page_size=500", headers=auth).status_code == 422
    assert client.get("/companies?page=0", headers=auth).status_code == 422


def test_deleting_company_keeps_tenders(client, auth):
    company = _create(client, auth).json()
    tender = client.post(
        "/tenders", json={"title": "Marché test", "company_id": company["id"]}, headers=auth
    ).json()
    assert tender["company_id"] == company["id"]
    client.delete(f"/companies/{company['id']}", headers=auth)
    assert client.get(f"/tenders/{tender['id']}", headers=auth).json()["company_id"] is None
