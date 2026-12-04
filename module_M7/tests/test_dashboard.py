from datetime import datetime, timedelta, timezone


def test_empty_dashboard(client, auth):
    body = client.get("/dashboard/stats", headers=auth).json()
    assert body["tenders_count"] == 0 and body["companies_count"] == 0
    assert body["average_relevance"] is None
    assert float(body["pipeline_budget"]) == 0
    assert [x["label"] for x in body["by_follow_up"]] == ["a_etudier", "en_preparation", "depose", "cloture"]
    assert body["upcoming_deadlines"] == [] and body["recent_tenders"] == []


def test_stats_are_computed_per_user(client, auth, other_auth):
    future = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    past = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    client.post("/companies", json={"name": "Ma société"}, headers=auth)
    specs = [
        ("T1", "BTP", "travaux", 1000, 80, "a_etudier", future),
        ("T2", "BTP", "travaux", 2000, 40, "en_preparation", past),
        ("T3", "Informatique", "services", 500, 60, "cloture", future),
    ]
    for ref, domain, typ, budget, score, follow, deadline in specs:
        client.post("/tenders", json={"reference": ref, "title": f"Marché {ref}", "domain": domain, "type": typ,
                                       "estimated_budget": budget, "relevance_score": score,
                                       "follow_up": follow, "deadline": deadline}, headers=auth)
    client.post("/tenders", json={"reference": "B1", "title": "Marché de Bob", "estimated_budget": 99999}, headers=other_auth)

    body = client.get("/dashboard/stats", headers=auth).json()
    assert body["companies_count"] == 1
    assert body["tenders_count"] == 3
    assert body["active_tenders_count"] == 2
    assert body["average_relevance"] == 60.0
    assert float(body["pipeline_budget"]) == 3000  # T3 clôturé exclu, Bob exclu
    assert {x["label"]: x["count"] for x in body["by_follow_up"]} == {
        "a_etudier": 1, "en_preparation": 1, "depose": 0, "cloture": 1}
    assert body["by_domain"][0] == {"label": "BTP", "count": 2}
    assert [t["reference"] for t in body["upcoming_deadlines"]] == ["T1"]  # futur, non clôturé
    assert len(body["recent_tenders"]) == 3
