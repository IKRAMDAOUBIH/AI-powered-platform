def test_db_check(client):
    response = client.get("/db-check")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_tables_check_reports_migration(client):
    body = client.get("/tables-check").json()
    assert body["up_to_date"] is True
    assert body["missing"] == []
    assert body["migration"] == "0002_m7_domain"
    assert set(body["tables"]) == {"users", "companies", "tenders", "tender_documents"}
