from unittest.mock import Mock

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.routes import auth as auth_routes
from app.core.security import digest
from app.models.auth import AuthSession, PasswordResetToken, User

ACCOUNT = {"email": "student@example.com", "name": "Asha Sharma", "password": "learning-together-42"}


def authorization(response):
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_cookie_rotation_and_logout(client, database):
    assert client.get("/health").json() == {"status": "ok"}
    signup = client.post("/api/auth/register", json=ACCOUNT)
    assert signup.status_code == 201
    assert signup.json()["user"]["role"] == "student"
    assert signup.headers["cache-control"] == "no-store"
    cookie = signup.cookies["tutor_refresh"]
    assert "HttpOnly" in signup.headers["set-cookie"]
    assert "SameSite=lax" in signup.headers["set-cookie"]
    assert "Path=/api/auth" in signup.headers["set-cookie"]
    with Session(database) as db:
        assert db.scalar(select(User.password_hash)).startswith("$argon2id$")
        assert db.scalar(select(AuthSession.token_hash)) == digest(cookie)
    renewed = client.post("/api/auth/refresh")
    assert renewed.status_code == 200
    assert renewed.cookies["tutor_refresh"] != cookie
    replay = client.post("/api/auth/refresh", headers={"Cookie": f"tutor_refresh={cookie}"})
    assert replay.status_code == 401
    assert client.get("/api/auth/me", headers=authorization(renewed)).status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me", headers=authorization(renewed)).status_code == 401
    assert client.post("/api/auth/refresh").status_code == 401


def test_profile_role_and_origin(client, database):
    signup = client.post("/api/auth/register", json={**ACCOUNT, "role": "admin"})
    headers = authorization(signup)
    assert client.get("/api/admin/access").status_code == 401
    assert client.get("/api/admin/access", headers=headers).status_code == 403
    profile = client.patch("/api/auth/me", json={"name": "Asha", "language": "hi", "role": "admin"}, headers=headers)
    assert profile.json()["language"] == "hi"
    assert profile.json()["role"] == "student"
    assert client.post("/api/auth/refresh", headers={"Origin": "https://foreign.example"}).status_code == 403
    with Session(database) as db:
        db.execute(update(User).values(role="admin"))
        db.commit()
    assert client.get("/api/admin/access", headers=headers).json() == {"role": "admin"}


def test_login_and_validation(client):
    duplicate = client.post("/api/auth/register", json=ACCOUNT)
    assert duplicate.status_code == 201
    assert client.post("/api/auth/register", json={**ACCOUNT, "email": "STUDENT@example.com"}).status_code == 409
    short = client.post("/api/auth/register", json={**ACCOUNT, "password": "tiny-secret"})
    assert short.status_code == 422
    assert "tiny-secret" not in short.text
    assert short.json()["error"]["fields"][0]["field"] == "body.password"
    assert client.post("/api/auth/login", json={**ACCOUNT, "password": "incorrect"}).status_code == 401
    assert client.post("/api/auth/login", json=ACCOUNT).status_code == 200


def test_reset_is_single_use_and_revokes_sessions(client, database, monkeypatch):
    delivery = Mock()
    monkeypatch.setattr(auth_routes, "send_password_reset", delivery)
    signup = client.post("/api/auth/register", json=ACCOUNT)
    known = client.post("/api/auth/forgot-password", json={"email": ACCOUNT["email"]})
    unknown = client.post("/api/auth/forgot-password", json={"email": "unknown@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    delivery.assert_called_once()
    _, token = delivery.call_args.args
    with Session(database) as db:
        assert db.scalar(select(PasswordResetToken.token_hash)) == digest(token)
    reset = {"token": token, "password": "a-brand-new-password"}
    assert client.post("/api/auth/reset-password", json=reset).status_code == 204
    assert client.post("/api/auth/reset-password", json=reset).status_code == 400
    assert client.get("/api/auth/me", headers=authorization(signup)).status_code == 401
    assert client.post("/api/auth/login", json=ACCOUNT).status_code == 401
    assert client.post("/api/auth/login", json={**ACCOUNT, "password": reset["password"]}).status_code == 200


def test_auth_rate_limit(client):
    for _ in range(8):
        assert client.post("/api/auth/forgot-password", json={"email": "unknown@example.com"}).status_code == 202
    assert client.post("/api/auth/forgot-password", json={"email": "unknown@example.com"}).status_code == 429
