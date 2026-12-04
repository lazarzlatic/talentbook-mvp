"""FR-13: login, JWT, roles, organizations and users."""

from datetime import UTC, datetime, timedelta

import jwt

from app.db import settings
from tests.conftest import PASSWORD


def test_login_ok_returns_user_and_org(client):
    r = client.post("/api/auth/login", json={"email": "A1@test.local", "password": PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["role"] == "CRO_ADMIN"
    assert body["user"]["organization"]["name"] == "CRO A"
    claims = jwt.decode(body["access_token"], settings.jwt_secret, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 8 * 3600  # JWT expires after 8 hours


def test_login_wrong_password(client):
    assert client.post("/api/auth/login", json={"email": "a1@test.local", "password": "nope"}).status_code == 401


def test_password_is_bcrypt_hash():
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import AppUser

    with SessionLocal() as db:
        h = db.scalar(select(AppUser.password_hash).where(AppUser.email == "a1@test.local"))
    assert h.startswith("$2b$") and PASSWORD not in h


def test_endpoints_need_token(client):
    for path in ("/api/people", "/api/sites", "/api/indications", "/api/employers", "/api/auth/me"):
        assert client.get(path).status_code == 401, path


def test_expired_token_rejected(client):
    token = jwt.encode(
        {"sub": "1", "iat": datetime.now(UTC) - timedelta(hours=9), "exp": datetime.now(UTC) - timedelta(hours=1)},
        settings.jwt_secret,
        algorithm="HS256",
    )
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_me(client, A):
    me = client.get("/api/auth/me", headers=A).json()
    assert me["email"] == "a1@test.local" and me["organization"]["name"] == "CRO A"


def test_admin_endpoints_only_for_app_admin(client, A):
    assert client.get("/api/organizations", headers=A).status_code == 403
    assert client.get("/api/users", headers=A).status_code == 403
    assert client.post("/api/organizations", json={"name": "X"}, headers=A).status_code == 403


def test_admin_manages_orgs_and_users(client, ADMIN):
    r = client.post("/api/organizations", json={"name": "CRO C", "country": "Srbija"}, headers=ADMIN)
    assert r.status_code == 201
    org_id = r.json()["id"]
    assert client.put(f"/api/organizations/{org_id}", json={"name": "CRO C d.o.o."}, headers=ADMIN).json()["name"] == "CRO C d.o.o."

    # CRO_ADMIN must have an organization, APP_ADMIN must not
    bad = {"email": "x@test.local", "full_name": "X", "role": "CRO_ADMIN", "password": "longpassword"}
    assert client.post("/api/users", json=bad, headers=ADMIN).status_code == 422
    bad2 = {**bad, "role": "APP_ADMIN", "organization_id": org_id}
    assert client.post("/api/users", json=bad2, headers=ADMIN).status_code == 422

    ok = {**bad, "organization_id": org_id}
    r = client.post("/api/users", json=ok, headers=ADMIN)
    assert r.status_code == 201
    assert client.post("/api/users", json=ok, headers=ADMIN).status_code == 409  # unique email
    assert client.post("/api/auth/login", json={"email": "x@test.local", "password": "longpassword"}).status_code == 200

    # deactivated user cannot log in
    upd = {**ok, "is_active": False}
    upd.pop("password")
    assert client.put(f"/api/users/{r.json()['id']}", json=upd, headers=ADMIN).status_code == 200
    assert client.post("/api/auth/login", json={"email": "x@test.local", "password": "longpassword"}).status_code == 401
