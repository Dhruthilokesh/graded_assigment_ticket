"""MagicMock tests: the repository / auth dependencies are REPLACED through
FastAPI dependency overrides so each endpoint is tested in isolation.
The whole application is NOT mocked."""
import logging
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from auth import get_current_user
from cache import ticket_cache
from crud import get_ticket_repo
from database import get_db
from main import app
from tests.conftest import new_client

CREATED = datetime(2026, 12, 16, 10, 30)


def make_ticket(ticket_id=1, user_id=1, **overrides):
    t = MagicMock()
    t.id = ticket_id
    t.title = overrides.get("title", "Unable to access email")
    t.description = overrides.get("description", "The email application displays an access error.")
    t.category = overrides.get("category", "Technical")
    t.priority = overrides.get("priority", "Medium")
    t.status = overrides.get("status", "Open")
    t.user_id = user_id
    t.created_at = CREATED
    t.updated_at = CREATED
    return t


@pytest.fixture()
def mock_user():
    u = MagicMock()
    u.id, u.name, u.role = 1, "Asha Rao", "user"
    return u


@pytest.fixture()
def mock_repo(mock_user):
    repo = MagicMock(name="TicketRepository")
    app.dependency_overrides[get_ticket_repo] = lambda: repo      # replace the real DB layer
    app.dependency_overrides[get_current_user] = lambda: mock_user  # replace session auth
    return repo


# ---- Test 1: Mock GET - successful response
def test_mock_get_ticket_success(mock_repo):
    mock_repo.get.return_value = make_ticket()
    r = new_client().get("/tickets/1")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == 1 and body["title"] == "Unable to access email"
    assert body["status"] == "Open" and body["user_id"] == 1
    assert body["created_at"] == "2026-12-16T10:30:00"
    mock_repo.get.assert_called_once_with(1)


# ---- Test 2: Mock GET - ticket not found
def test_mock_get_ticket_not_found(mock_repo):
    mock_repo.get.return_value = None
    r = new_client().get("/tickets/42")
    assert r.status_code == 404
    assert r.json() == {"detail": "Ticket not found"}
    mock_repo.get.assert_called_once_with(42)


# ---- Test 3: Mock POST - ticket creation
def test_mock_post_create_ticket(mock_repo, ticket_payload):
    mock_repo.create.return_value = make_ticket(ticket_id=7)
    r = new_client().post("/tickets", json=ticket_payload)
    assert r.status_code == 201
    assert r.json()["id"] == 7 and r.json()["title"] == ticket_payload["title"]
    mock_repo.create.assert_called_once()
    user_id_arg, data_arg = mock_repo.create.call_args.args
    assert user_id_arg == 1                         # taken from the (mocked) session user
    assert data_arg == ticket_payload


# ---- Test 4: Mocked exception handled and logged
def test_mock_dependency_raises_exception(mock_repo, caplog):
    mock_repo.get.side_effect = SQLAlchemyError("simulated DB crash: secret-internal-detail")
    with caplog.at_level(logging.ERROR, logger="support_ticket"):
        r = new_client().get("/tickets/1")
    assert r.status_code == 500
    assert r.json() == {"detail": "An unexpected error occurred"}
    assert "secret-internal-detail" not in r.text and "Traceback" not in r.text   # nothing leaked
    errors = [rec for rec in caplog.records if rec.levelname == "ERROR"]
    assert errors and "Database operation failed" in errors[0].getMessage()


# ---- Additional controlled-failure tests (E01-E06)
@pytest.mark.parametrize("method,path,body,repo_method,exc,log_part", [
    ("post", "/tickets", "ticket", "create", SQLAlchemyError("db down"), "Database operation failed during ticket creation"),
    ("get", "/tickets", None, "list_for_user", SQLAlchemyError("db down"), "Database operation failed during ticket retrieval"),
    ("put", "/tickets/1", "ticket", "update", RuntimeError("boom"), "Unexpected application exception during ticket update"),
    ("delete", "/tickets/1", None, "delete", RuntimeError("boom"), "Unexpected application exception during ticket deletion"),
])
def test_mock_failures_return_safe_500_and_log_error(mock_repo, caplog, ticket_payload,
                                                     method, path, body, repo_method, exc, log_part):
    mock_repo.get.return_value = make_ticket()
    getattr(mock_repo, repo_method).side_effect = exc
    kwargs = {"json": ticket_payload} if body else {}
    with caplog.at_level(logging.ERROR, logger="support_ticket"):
        r = getattr(new_client(), method)(path, **kwargs)
    assert r.status_code == 500 and r.json() == {"detail": "An unexpected error occurred"}
    assert any(rec.levelname == "ERROR" and log_part in rec.getMessage() for rec in caplog.records)


def test_database_session_failure_is_handled_without_leaking_details(caplog):
    def broken_db():
        raise RuntimeError("cannot open database file /secret/path.db")
        yield  # pragma: no cover

    app.dependency_overrides[get_db] = broken_db
    with caplog.at_level(logging.ERROR, logger="support_ticket"):
        r = new_client().get("/tickets")
    assert r.status_code == 500 and r.json() == {"detail": "An unexpected error occurred"}
    assert "secret" not in r.text
    assert any(rec.levelname == "ERROR" and "Unexpected application exception" in rec.getMessage()
               for rec in caplog.records)


# ---- Mocked ownership + cache behaviour
def test_mock_other_users_ticket_is_forbidden(mock_repo):
    mock_repo.get.return_value = make_ticket(user_id=2)   # belongs to someone else
    r = new_client().get("/tickets/1")
    assert r.status_code == 403


def test_mock_cache_avoids_database_and_is_invalidated(mock_repo, ticket_payload):
    ticket_cache.clear()
    mock_repo.list_for_user.return_value = [make_ticket()]
    c = new_client()
    first = c.get("/tickets").json()
    second = c.get("/tickets").json()
    assert first == second and len(first) == 1
    mock_repo.list_for_user.assert_called_once_with(1)       # 2nd call served from cache
    mock_repo.create.return_value = make_ticket(ticket_id=2)
    c.post("/tickets", json=ticket_payload)                   # invalidates the user's cache
    c.get("/tickets")
    assert mock_repo.list_for_user.call_count == 2
