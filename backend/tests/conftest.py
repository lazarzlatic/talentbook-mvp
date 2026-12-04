"""Tests run against a real PostgreSQL database (range_agg, arrays, pg_trgm are Postgres features).

TEST_DATABASE_URL (default postgresql+psycopg://postgres:postgres@localhost:5432/talent_test) is
dropped and recreated for every test session. With Docker:  docker compose up -d db
"""

import os
from datetime import date

import psycopg
import pytest

TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/talent_test")
os.environ["DATABASE_URL"] = TEST_URL
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-0123456789")

PASSWORD = "test-password-1"


def _recreate_db(url: str) -> None:
    from sqlalchemy.engine import make_url

    u = make_url(url)
    admin = psycopg.connect(
        host=u.host, port=u.port or 5432, user=u.username, password=u.password, dbname="postgres", autocommit=True
    )
    with admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{u.database}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{u.database}"')


_recreate_db(TEST_URL)

from fastapi.testclient import TestClient  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.catalogs import ensure_default_areas, reassign_areas  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.importers.mkb10 import import_files  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AppUser, Organization  # noqa: E402
from app.seed import SAMPLE_MKB, migrate  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def database():
    migrate()
    with SessionLocal() as db:
        import_files(db, [SAMPLE_MKB])
        ensure_default_areas(db)
        reassign_areas(db)
        a = Organization(name="CRO A")
        b = Organization(name="CRO B")
        db.add_all([a, b])
        db.flush()
        h = hash_password(PASSWORD)
        db.add_all([
            AppUser(email="admin@test.local", full_name="Admin", role="APP_ADMIN", password_hash=h),
            AppUser(email="a1@test.local", full_name="A one", role="CRO_ADMIN", organization_id=a.id, password_hash=h),
            AppUser(email="a2@test.local", full_name="A two", role="CRO_ADMIN", organization_id=a.id, password_hash=h),
            AppUser(email="b1@test.local", full_name="B one", role="CRO_ADMIN", organization_id=b.id, password_hash=h),
        ])
        db.commit()
    yield


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


_tokens: dict[str, str] = {}


def auth(client, email: str) -> dict[str, str]:
    if email not in _tokens:
        r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        _tokens[email] = r.json()["access_token"]
    return {"Authorization": f"Bearer {_tokens[email]}"}


@pytest.fixture(scope="session")
def A(client):
    return auth(client, "a1@test.local")


@pytest.fixture(scope="session")
def A2(client):
    return auth(client, "a2@test.local")


@pytest.fixture(scope="session")
def B(client):
    return auth(client, "b1@test.local")


@pytest.fixture(scope="session")
def ADMIN(client):
    return auth(client, "admin@test.local")


@pytest.fixture(scope="session")
def org_ids(client, ADMIN):
    orgs = client.get("/api/organizations", headers=ADMIN).json()
    return {o["name"]: o["id"] for o in orgs}


def make_person(client, headers, **kw):
    body = {"first_name": kw.pop("first_name", "Test"), "last_name": kw.pop("last_name", "Osoba"), **kw}
    r = client.post("/api/people", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def make_site(client, headers, **kw):
    body = {"employer_name": kw.pop("employer_name", "Test bolnica"), "name": kw.pop("name", "Klinika"), "city": "Beograd", **kw}
    r = client.post("/api/sites", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


TODAY = date.today()
