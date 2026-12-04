import jwt
from conftest import make_user

from app.config import ALGORITHM, SECRET_KEY


def test_register_and_me(client):
    headers = make_user(client)
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == "alice@example.com"
    assert body["full_name"] == "Alice Martin"
    assert body["role"] == "user"
    assert "password" not in str(body)


def test_register_email_case_insensitive_and_unique(client):
    make_user(client, email="Case@Example.com")
    res = client.post(
        "/auth/register",
        json={"full_name": "Autre", "email": "case@example.com", "password": "motdepasse1"},
    )
    assert res.status_code == 400
    assert res.json()["detail"] == "Email déjà utilisé"


def test_login_is_case_insensitive(client):
    make_user(client, email="Mixed@Example.com")
    res = client.post(
        "/auth/login", json={"email": "MIXED@example.com", "password": "motdepasse1"}
    )
    assert res.status_code == 200
    assert res.json()["token_type"] == "bearer"


def test_login_wrong_password_and_unknown_user_same_message(client):
    make_user(client)
    bad_pw = client.post("/auth/login", json={"email": "alice@example.com", "password": "mauvais-mdp"})
    unknown = client.post("/auth/login", json={"email": "nobody@example.com", "password": "motdepasse1"})
    assert bad_pw.status_code == unknown.status_code == 401
    assert bad_pw.json() == unknown.json()


def test_password_longer_than_72_bytes_is_rejected_not_500(client):
    res = client.post(
        "/auth/register",
        json={"full_name": "Accent", "email": "acc@example.com", "password": "é" * 40},
    )
    assert res.status_code == 422


def test_password_validation(client):
    res = client.post(
        "/auth/register",
        json={"full_name": "A", "email": "pas-un-email", "password": "court"},
    )
    assert res.status_code == 422
    fields = {e["loc"][-1] for e in res.json()["detail"]}
    assert {"full_name", "email", "password"} <= fields


def test_login_rate_limit(client):
    make_user(client)
    for _ in range(5):
        assert client.post(
            "/auth/login", json={"email": "alice@example.com", "password": "faux-faux-1"}
        ).status_code == 401
    blocked = client.post(
        "/auth/login", json={"email": "alice@example.com", "password": "motdepasse1"}
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_protected_routes_require_token(client):
    for method, path in [
        ("get", "/auth/me"),
        ("get", "/companies"),
        ("get", "/tenders"),
        ("get", "/dashboard/stats"),
        ("get", "/documents/1/download"),
    ]:
        res = getattr(client, method)(path)
        assert res.status_code == 401, path
        assert res.headers["www-authenticate"] == "Bearer"


def test_invalid_and_tampered_tokens_rejected(client):
    make_user(client)
    assert client.get("/auth/me", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401
    forged = jwt.encode({"sub": "1", "exp": 9999999999}, "autre-cle-secrete-0123456789abcdef!", algorithm=ALGORITHM)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    none_alg = jwt.encode({"sub": "1", "exp": 9999999999}, None, algorithm="none")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {none_alg}"}).status_code == 401


def test_expired_token_rejected(client):
    make_user(client)
    expired = jwt.encode({"sub": "1", "exp": 1}, SECRET_KEY, algorithm=ALGORITHM)
    res = client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401
    assert "expir" in res.json()["detail"].lower()


def test_token_for_deleted_or_disabled_user_rejected(client, auth):
    from sqlalchemy import text

    from app.database import engine

    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET is_active = false"))
    assert client.get("/auth/me", headers=auth).status_code == 401
    login = client.post("/auth/login", json={"email": "alice@example.com", "password": "motdepasse1"})
    assert login.status_code == 401


def test_update_profile_and_change_password(client, auth):
    res = client.patch("/auth/me", json={"full_name": "  Alice Dupont "}, headers=auth)
    assert res.status_code == 200 and res.json()["full_name"] == "Alice Dupont"

    wrong = client.post(
        "/auth/change-password",
        json={"current_password": "pas-le-bon", "new_password": "nouveaumdp1"},
        headers=auth,
    )
    assert wrong.status_code == 400

    same = client.post(
        "/auth/change-password",
        json={"current_password": "motdepasse1", "new_password": "motdepasse1"},
        headers=auth,
    )
    assert same.status_code == 400

    ok = client.post(
        "/auth/change-password",
        json={"current_password": "motdepasse1", "new_password": "nouveaumdp1"},
        headers=auth,
    )
    assert ok.status_code == 204
    assert client.post("/auth/login", json={"email": "alice@example.com", "password": "motdepasse1"}).status_code == 401
    assert client.post("/auth/login", json={"email": "alice@example.com", "password": "nouveaumdp1"}).status_code == 200
