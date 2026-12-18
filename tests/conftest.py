"""Test configuration: isolated in-memory SQLite DB, separate log file, fresh cache per test."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SESSION_SECRET_KEY", "test-secret-not-for-production")
os.environ["LOG_FILE"] = str(ROOT / "logs" / "test_application.log")  # keep real application.log clean

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from auth import hash_password
from cache import ticket_cache
from database import Base, get_db
from main import app
from models import User

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "Admin@12345"
TICKET = {
    "title": "Unable to access email",
    "description": "The email application displays an access error.",
    "category": "Technical",
    "priority": "Medium",
}


@pytest.fixture()
def db_session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    yield sessionmaker(bind=engine, autocommit=False, autoflush=False)
    engine.dispose()


@pytest.fixture(autouse=True)
def isolated_app(db_session_factory):
    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    ticket_cache.clear()
    yield
    app.dependency_overrides.clear()
    ticket_cache.clear()


def new_client() -> TestClient:
    # raise_server_exceptions=False lets us assert the safe HTTP 500 response
    return TestClient(app, raise_server_exceptions=False)


def register_and_login(client: TestClient, email: str, name: str = "Test User", password: str = "Support@123"):
    r = client.post("/register", json={"name": name, "email": email, "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def client():
    c = new_client()
    register_and_login(c, "asha@example.com", "Asha Rao")
    return c


@pytest.fixture()
def other_client():
    c = new_client()
    register_and_login(c, "ravi@example.com", "Ravi Kumar")
    return c


@pytest.fixture()
def admin_client(db_session_factory):
    db = db_session_factory()
    db.add(User(name="Admin", email=ADMIN_EMAIL, password=hash_password(ADMIN_PASSWORD), role="admin", is_active=True))
    db.commit()
    db.close()
    c = new_client()
    r = c.post("/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200 and r.json()["role"] == "admin"
    return c


@pytest.fixture()
def ticket_payload():
    return dict(TICKET)
