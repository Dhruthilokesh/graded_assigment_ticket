"""Normal API tests (real app + isolated in-memory DB) via FastAPI TestClient."""
import logging

import pytest

from tests.conftest import ADMIN_EMAIL, TICKET, new_client, register_and_login


# ------------------------------------------------------------ registration
def test_user_registration(ticket_payload):
    c = new_client()
    r = c.post("/register", json={"name": "Asha Rao", "email": "asha@example.com", "password": "Support@123"})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "asha@example.com" and body["role"] == "user" and body["is_active"] is True
    assert "password" not in body and "id" in body


def test_registration_invalid_email():
    r = new_client().post("/register", json={"name": "A", "email": "asha.example.com", "password": "Support@123"})
    assert r.status_code == 422


def test_registration_missing_name_and_password_not_echoed():
    r = new_client().post("/register", json={"email": "asha@example.com", "password": "Support@123"})
    assert r.status_code == 422
    assert "Support@123" not in r.text  # validation errors never echo the password


def test_registration_duplicate_email():
    c = new_client()
    body = {"name": "Asha", "email": "dup@example.com", "password": "Support@123"}
    assert c.post("/register", json=body).status_code == 201
    r = c.post("/register", json=body)
    assert r.status_code == 409 and r.json()["detail"] == "Email already registered"


def test_registration_cannot_assign_admin_role():
    c = new_client()
    r = c.post("/register", json={"name": "Evil", "email": "evil@example.com", "password": "Support@123", "role": "admin"})
    assert r.status_code == 201 and r.json()["role"] == "user"
    c.post("/login", json={"email": "evil@example.com", "password": "Support@123"})
    assert c.get("/admin/dashboard").status_code == 403


def test_password_is_hashed_in_database(db_session_factory):
    register_and_login(new_client(), "hash@example.com")
    from models import User
    db = db_session_factory()
    stored = db.query(User).filter_by(email="hash@example.com").one().password
    db.close()
    assert stored != "Support@123" and stored.startswith("$2")


# ------------------------------------------------------------------- login
def test_successful_login_sets_session_cookie():
    c = new_client()
    c.post("/register", json={"name": "A", "email": "a@example.com", "password": "Support@123"})
    r = c.post("/login", json={"email": "a@example.com", "password": "Support@123"})
    assert r.status_code == 200 and r.json()["message"] == "Login successful"
    assert "session" in c.cookies


@pytest.mark.parametrize("email,password", [("a@example.com", "WrongPassword"), ("unknown@example.com", "Support@123")])
def test_failed_login(email, password):
    c = new_client()
    c.post("/register", json={"name": "A", "email": "a@example.com", "password": "Support@123"})
    r = c.post("/login", json={"email": email, "password": password})
    assert r.status_code == 401 and r.json()["detail"] == "Invalid email or password"


def test_inactive_account_cannot_login(db_session_factory):
    c = new_client()
    register_and_login(c, "inactive@example.com")
    from models import User
    db = db_session_factory()
    db.query(User).filter_by(email="inactive@example.com").one().is_active = False
    db.commit(); db.close()
    assert new_client().post("/login", json={"email": "inactive@example.com", "password": "Support@123"}).status_code == 403
    assert c.get("/tickets").status_code == 401  # existing session of a deactivated user is rejected


# ----------------------------------------------------------------- tickets
def test_ticket_creation(client, ticket_payload):
    r = client.post("/tickets", json=ticket_payload)
    assert r.status_code == 201
    t = r.json()
    assert t["status"] == "Open" and t["title"] == ticket_payload["title"] and t["user_id"] >= 1
    assert t["created_at"] and t["updated_at"]


def test_user_id_in_body_is_ignored(client, ticket_payload):
    me = client.get("/dashboard").json()["user_id"]
    r = client.post("/tickets", json={**ticket_payload, "user_id": 999})
    assert r.status_code == 201 and r.json()["user_id"] == me


def test_retrieve_only_own_tickets(client, other_client, ticket_payload):
    client.post("/tickets", json=ticket_payload)
    client.post("/tickets", json={**ticket_payload, "title": "Second"})
    other_client.post("/tickets", json={**ticket_payload, "title": "Not yours"})
    mine = client.get("/tickets").json()
    assert [t["title"] for t in mine] == ["Unable to access email", "Second"]
    assert [t["title"] for t in other_client.get("/tickets").json()] == ["Not yours"]


def test_retrieve_individual_ticket(client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    r = client.get(f"/tickets/{tid}")
    assert r.status_code == 200 and r.json()["id"] == tid


def test_put_updates_ticket(client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    new = {**ticket_payload, "description": "The issue still occurs after restarting.", "priority": "High"}
    r = client.put(f"/tickets/{tid}", json=new)
    assert r.status_code == 200
    assert r.json()["description"] == new["description"] and r.json()["priority"] == "High"


def test_patch_updates_only_given_fields(client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    r = client.patch(f"/tickets/{tid}", json={"priority": "High"})
    assert r.status_code == 200
    body = r.json()
    assert body["priority"] == "High"
    assert body["title"] == ticket_payload["title"]
    assert body["description"] == ticket_payload["description"]
    assert body["category"] == ticket_payload["category"]
    assert body["status"] == "Open"


@pytest.mark.parametrize("payload", [{}, {"priority": None}, {"priority": "Urgent"}, {"title": "  "}])
def test_patch_validation(client, ticket_payload, payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    assert client.patch(f"/tickets/{tid}", json=payload).status_code == 422


def test_user_cannot_change_status_via_patch(client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    assert client.patch(f"/tickets/{tid}", json={"status": "Closed"}).status_code == 422
    assert client.get(f"/tickets/{tid}").json()["status"] == "Open"


def test_delete_ticket(client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    assert client.delete(f"/tickets/{tid}").status_code == 200
    assert client.get(f"/tickets/{tid}").status_code == 404


@pytest.mark.parametrize("bad,code", [
    ({k: v for k, v in TICKET.items() if k != "title"}, 422),
    ({**TICKET, "description": ""}, 422),
    ({**TICKET, "priority": "Urgent"}, 422),
    ({**TICKET, "category": "Accounts"}, 422),
])
def test_ticket_validation_errors(client, bad, code):
    assert client.post("/tickets", json=bad).status_code == code


def test_missing_ticket_returns_404(client, ticket_payload):
    assert client.get("/tickets/9999").status_code == 404
    assert client.put("/tickets/9999", json=ticket_payload).status_code == 404
    assert client.patch("/tickets/9999", json={"priority": "Low"}).status_code == 404
    assert client.delete("/tickets/9999").status_code == 404


def test_put_invalid_category(client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    assert client.put(f"/tickets/{tid}", json={**ticket_payload, "category": "Accounts"}).status_code == 422


# ----------------------------------------------------- authentication / roles
@pytest.mark.parametrize("method,path", [
    ("get", "/dashboard"), ("get", "/tickets"), ("get", "/tickets/1"), ("get", "/admin/dashboard"),
])
def test_protected_endpoint_without_authentication(method, path):
    r = getattr(new_client(), method)(path)
    assert r.status_code == 401 and r.json()["detail"] == "Authentication required"


def test_cross_user_access_policy_is_403(client, other_client, ticket_payload):
    """Documented policy: existing ticket of another user -> 403; non-existing -> 404."""
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    assert other_client.get(f"/tickets/{tid}").status_code == 403
    assert other_client.put(f"/tickets/{tid}", json=ticket_payload).status_code == 403
    assert other_client.patch(f"/tickets/{tid}", json={"priority": "Low"}).status_code == 403
    assert other_client.delete(f"/tickets/{tid}").status_code == 403
    assert client.get(f"/tickets/{tid}").status_code == 200  # still intact


def test_normal_user_blocked_from_admin_endpoints(client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    for path in ("/admin/dashboard", "/admin/users", "/admin/tickets"):
        assert client.get(path).status_code == 403
    assert client.patch(f"/admin/tickets/{tid}", json={"status": "Closed"}).status_code == 403


def test_admin_accesses_admin_endpoints(admin_client, client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    d = admin_client.get("/admin/dashboard")
    assert d.status_code == 200
    assert d.json() == {"total_users": 2, "total_tickets": 1, "open_tickets": 1,
                        "in_progress_tickets": 0, "resolved_tickets": 0, "closed_tickets": 0}
    users = admin_client.get("/admin/users")
    assert users.status_code == 200 and len(users.json()) == 2
    assert all("password" not in u for u in users.json())
    tickets = admin_client.get("/admin/tickets").json()
    assert tickets[0]["id"] == tid and tickets[0]["user"]["email"] == "asha@example.com"
    assert "password" not in tickets[0]["user"]


def test_admin_updates_status_and_priority(admin_client, client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    r = admin_client.patch(f"/admin/tickets/{tid}", json={"status": "In Progress", "priority": "High"})
    assert r.status_code == 200 and r.json()["status"] == "In Progress" and r.json()["priority"] == "High"
    r = admin_client.patch(f"/admin/tickets/{tid}", json={"status": "Resolved"})
    assert r.json()["status"] == "Resolved" and r.json()["priority"] == "High"
    assert admin_client.patch(f"/admin/tickets/{tid}", json={"status": "Done"}).status_code == 422
    assert admin_client.patch(f"/admin/tickets/9999", json={"status": "Closed"}).status_code == 404


def test_admin_can_view_and_delete_any_ticket(admin_client, client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    assert admin_client.get(f"/tickets/{tid}").status_code == 200
    assert admin_client.delete(f"/tickets/{tid}").status_code == 200
    assert client.get("/tickets").json() == []


def test_admin_cannot_create_ticket_or_use_user_dashboard(admin_client, ticket_payload):
    assert admin_client.post("/tickets", json=ticket_payload).status_code == 403
    assert admin_client.get("/dashboard").status_code == 403


def test_user_dashboard(client, other_client, ticket_payload):
    client.post("/tickets", json=ticket_payload)
    client.post("/tickets", json=ticket_payload)
    other_client.post("/tickets", json=ticket_payload)
    d = client.get("/dashboard").json()
    assert d["user_name"] == "Asha Rao" and d["total_tickets"] == 2 and d["open_tickets"] == 2
    assert "Asha Rao" in d["message"] and len(d["recent_tickets"]) == 2
    assert all(t["user_id"] == d["user_id"] for t in d["recent_tickets"])


# ------------------------------------------------------------------ logout
def test_logout_then_protected_endpoint_fails(client):
    assert client.get("/dashboard").status_code == 200
    r = client.post("/logout")
    assert r.status_code == 200 and r.json()["message"] == "Logout successful"
    assert client.get("/dashboard").status_code == 401
    assert client.get("/tickets").status_code == 401


def test_admin_and_user_sessions_are_independent(admin_client, client):
    assert admin_client.get("/admin/users").status_code == 200
    assert client.get("/admin/users").status_code == 403


# ------------------------------------------------------------------- cache
def test_cache_is_per_user_and_invalidated(client, other_client, ticket_payload):
    client.post("/tickets", json=ticket_payload)
    assert len(client.get("/tickets").json()) == 1        # populates cache for user A
    assert other_client.get("/tickets").json() == []      # B must not see A's cache
    client.post("/tickets", json=ticket_payload)          # invalidates A
    assert len(client.get("/tickets").json()) == 2
    tid = client.get("/tickets").json()[0]["id"]
    client.patch(f"/tickets/{tid}", json={"priority": "High"})
    assert client.get("/tickets").json()[0]["priority"] == "High"
    client.delete(f"/tickets/{tid}")
    assert len(client.get("/tickets").json()) == 1


def test_admin_update_invalidates_owner_cache(admin_client, client, ticket_payload):
    tid = client.post("/tickets", json=ticket_payload).json()["id"]
    assert client.get("/tickets").json()[0]["status"] == "Open"
    admin_client.patch(f"/admin/tickets/{tid}", json={"status": "Closed"})
    assert client.get("/tickets").json()[0]["status"] == "Closed"


# -------------------------------------------------------------------- logs
def test_log_levels_and_no_secrets(client, caplog, ticket_payload):
    with caplog.at_level(logging.INFO, logger="support_ticket"):
        new_client().post("/login", json={"email": "asha@example.com", "password": "TotallyWrong1"})
        client.get("/tickets/9999")
        new_client().get("/dashboard")
        client.post("/tickets", json={**ticket_payload, "priority": "Urgent"})
    levels = {(r.levelname, r.getMessage().split(":")[0]) for r in caplog.records}
    assert ("WARNING", "Unauthorized access attempt") in levels
    assert ("WARNING", "Resource not found") in levels or any("Ticket not found" in r.getMessage() for r in caplog.records)
    assert any(r.levelname == "WARNING" and "Invalid login credentials" in r.getMessage() for r in caplog.records)
    assert any(r.levelname == "WARNING" and "Invalid request data" in r.getMessage() for r in caplog.records)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "TotallyWrong1" not in text and "Support@123" not in text and "$2b$" not in text
