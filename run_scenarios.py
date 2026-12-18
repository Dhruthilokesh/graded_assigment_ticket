"""Executes every mandatory scenario (P01-P17, N01-N18, E01-E06) against the REAL application
code, writes the genuine logs/application.log, and builds the scenario-to-log traceability sheet.

Usage:
    python run_scenarios.py                    # all scenarios (fresh demo DB + fresh log)
    python run_scenarios.py --exceptions-only  # only E01-E06 (appends to existing log; use after Swagger run)

Positive/negative scenarios use a separate demo database (scenario_demo.db) so your real
application database is untouched. Exception scenarios use CONTROLLED failure simulation
(mock/patch) - the real database is never corrupted.
Swagger screenshots must still be captured by you (see SWAGGER_GUIDE.md).
"""
import argparse
import csv
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
parser = argparse.ArgumentParser()
parser.add_argument("--exceptions-only", action="store_true")
ARGS = parser.parse_args()

DEMO_DB = ROOT / "scenario_demo.db"
os.environ["DATABASE_URL"] = f"sqlite:///{DEMO_DB}"
os.environ.setdefault("SESSION_SECRET_KEY", "scenario-run-secret")
LOG_PATH = ROOT / "logs" / "application.log"
os.environ["LOG_FILE"] = str(LOG_PATH)

if not ARGS.exceptions_only:
    for f in (DEMO_DB, LOG_PATH):
        if f.exists():
            f.unlink()
if ARGS.exceptions_only and DEMO_DB.exists():
    DEMO_DB.unlink()

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

import models  # noqa: E402,F401
from auth import get_current_user, hash_password  # noqa: E402
from cache import ticket_cache  # noqa: E402
from crud import TicketRepository, UserRepository, get_ticket_repo  # noqa: E402
from database import Base, SessionLocal, engine, get_db  # noqa: E402
from main import app  # noqa: E402

Base.metadata.create_all(bind=engine)
ADMIN = ("admin@example.com", "Admin@12345")
db = SessionLocal()
if not UserRepository(db).get_by_email(ADMIN[0]):
    UserRepository(db).create("System Administrator", ADMIN[0], hash_password(ADMIN[1]), role="admin")
db.close()

TICKET = {"title": "Unable to access email", "description": "The email application displays an access error.",
          "category": "Technical", "priority": "Medium"}
RESULTS = []  # dicts


def log_size():
    return LOG_PATH.stat().st_size if LOG_PATH.exists() else 0


def new_lines(start):
    with open(LOG_PATH, "r", encoding="utf-8") as f:
        f.seek(start)
        return f.read().splitlines()


def run(sid, desc, fn, expected_status, level, needle, shot):
    """fn() -> response. Records status check + whether the expected log entry was produced."""
    start = log_size()
    r = fn()
    lines = new_lines(start)
    match = next((ln for ln in lines if f"| {level}" in ln and needle in ln), "")
    status_ok = r.status_code == expected_status
    RESULTS.append(dict(id=sid, desc=desc, status=r.status_code, expected=expected_status, status_ok=status_ok,
                        body=r.text[:300].replace("\n", " "), level=level, needle=needle,
                        log_ok=bool(match), log_line=match, shot=shot))
    print(f"{'PASS' if status_ok and match else 'FAIL'}  {sid}  HTTP {r.status_code} (expected {expected_status})  "
          f"log={'yes' if match else 'NO'}  {desc}")
    return r


def client():
    return TestClient(app, raise_server_exceptions=False)


if not ARGS.exceptions_only:
    user, other, admin = client(), client(), client()
    reg = {"name": "Asha Rao", "email": "asha@example.com", "password": "Support@123"}
    cred = {"email": "asha@example.com", "password": "Support@123"}

    # ------------------------------------------------------------ positive
    run("P01", "Register a new normal user", lambda: user.post("/register", json=reg), 201, "INFO", "New user registered", "P01_Register.png")
    run("P02", "Login with valid credentials", lambda: user.post("/login", json=cred), 200, "INFO", "User logged in successfully", "P02_Login.png")
    run("P03", "Access user dashboard", lambda: user.get("/dashboard"), 200, "INFO", "User dashboard viewed", "P03_UserDashboard.png")
    t = run("P04", "Create a support ticket", lambda: user.post("/tickets", json=TICKET), 201, "INFO", "Ticket created successfully", "P04_CreateTicket.png")
    tid = t.json()["id"]
    user.post("/tickets", json={**TICKET, "title": "Invoice question", "category": "Billing", "description": "Please explain the invoice."})
    run("P05", "Retrieve all personal tickets", lambda: user.get("/tickets"), 200, "INFO", "Tickets retrieved", "P05_GetMyTickets.png")
    run("P06", "Retrieve individual ticket", lambda: user.get(f"/tickets/{tid}"), 200, "INFO", "Ticket retrieved", "P06_GetTicket.png")
    run("P07", "Update ticket using PUT", lambda: user.put(f"/tickets/{tid}", json={**TICKET, "description": "The issue still occurs after restarting.", "priority": "High"}), 200, "INFO", "Ticket updated successfully (PUT)", "P07_PutTicket.png")
    run("P08", "Partially update ticket using PATCH", lambda: user.patch(f"/tickets/{tid}", json={"priority": "Low"}), 200, "INFO", "Ticket updated successfully (PATCH", "P08_PatchTicket.png")
    # a second ticket for the admin scenarios, then delete the first as the owner
    t2 = user.post("/tickets", json={**TICKET, "title": "VPN not connecting"}).json()["id"]
    t3 = user.post("/tickets", json={**TICKET, "title": "Printer offline", "category": "General"}).json()["id"]
    run("P09", "Delete own ticket", lambda: user.delete(f"/tickets/{tid}"), 200, "INFO", "Ticket deleted", "P09_DeleteOwnTicket.png")
    run("P10", "Logout", lambda: user.post("/logout"), 200, "INFO", "User logged out", "P10_Logout.png")
    run("P11", "Administrator login", lambda: admin.post("/login", json={"email": ADMIN[0], "password": ADMIN[1]}), 200, "INFO", "User logged in successfully: user_id=1 role=admin", "P11_AdminLogin.png")
    run("P12", "Access admin dashboard", lambda: admin.get("/admin/dashboard"), 200, "INFO", "Admin dashboard viewed", "P12_AdminDashboard.png")
    run("P13", "Retrieve all registered users", lambda: admin.get("/admin/users"), 200, "INFO", "retrieved all users", "P13_AdminUsers.png")
    run("P14", "Retrieve all tickets", lambda: admin.get("/admin/tickets"), 200, "INFO", "retrieved all tickets", "P14_AdminTickets.png")
    run("P15", "Administrator updates ticket status", lambda: admin.patch(f"/admin/tickets/{t2}", json={"status": "In Progress"}), 200, "INFO", "Admin activity: administrator updated ticket", "P15_AdminUpdateStatus.png")
    run("P16", "Administrator updates priority", lambda: admin.patch(f"/admin/tickets/{t2}", json={"priority": "High"}), 200, "INFO", "Admin activity: administrator updated ticket", "P16_AdminUpdatePriority.png")
    run("P17", "Administrator deletes ticket", lambda: admin.delete(f"/tickets/{t3}"), 200, "INFO", "role=admin", "P17_AdminDeleteTicket.png")

    # ------------------------------------------------------------ negative
    fresh = client()
    run("N01", "Register with invalid email", lambda: fresh.post("/register", json={**reg, "email": "asha.example.com"}), 422, "WARNING", "Invalid request data", "N01_InvalidEmail.png")
    run("N02", "Register with duplicate email", lambda: fresh.post("/register", json=reg), 409, "WARNING", "Registration conflict", "N02_DuplicateEmail.png")
    run("N03", "Register without mandatory fields", lambda: fresh.post("/register", json={"email": "x@example.com", "password": "Support@123"}), 422, "WARNING", "Invalid request data", "N03_MissingFields.png")
    run("N04", "Login with incorrect password", lambda: fresh.post("/login", json={**cred, "password": "WrongPassword"}), 401, "WARNING", "Invalid login credentials", "N04_WrongPassword.png")
    run("N05", "Login with unregistered email", lambda: fresh.post("/login", json={"email": "unknown@example.com", "password": "Support@123"}), 401, "WARNING", "Invalid login credentials", "N05_UnknownEmail.png")
    run("N06", "Access dashboard without login", lambda: fresh.get("/dashboard"), 401, "WARNING", "Unauthorized access attempt", "N06_DashboardNoLogin.png")
    user.post("/login", json=cred)
    other.post("/register", json={"name": "Ravi Kumar", "email": "ravi@example.com", "password": "Support@123"})
    other.post("/login", json={"email": "ravi@example.com", "password": "Support@123"})
    run("N07", "Access admin dashboard as normal user", lambda: user.get("/admin/dashboard"), 403, "WARNING", "normal user attempted administrator operation", "N07_AdminDashboardAsUser.png")
    run("N08", "Access another user's ticket", lambda: other.get(f"/tickets/{t2}"), 403, "WARNING", "attempted to access ticket", "N08_OtherUsersTicket.png")
    run("N09", "Create ticket with missing title", lambda: user.post("/tickets", json={k: v for k, v in TICKET.items() if k != "title"}), 422, "WARNING", "Invalid request data", "N09_MissingTitle.png")
    run("N10", "Create ticket with empty description", lambda: user.post("/tickets", json={**TICKET, "description": ""}), 422, "WARNING", "Invalid request data", "N10_EmptyDescription.png")
    run("N11", "Create ticket with invalid priority", lambda: user.post("/tickets", json={**TICKET, "priority": "Urgent"}), 422, "WARNING", "Invalid request data", "N11_InvalidPriority.png")
    run("N12", "Retrieve a non-existing ticket", lambda: user.get("/tickets/9999"), 404, "WARNING", "Ticket not found", "N12_GetNonExisting.png")
    run("N13", "Update a non-existing ticket", lambda: user.put("/tickets/9999", json=TICKET), 404, "WARNING", "Ticket not found", "N13_UpdateNonExisting.png")
    run("N14", "Delete a non-existing ticket", lambda: user.delete("/tickets/9999"), 404, "WARNING", "Ticket not found", "N14_DeleteNonExisting.png")
    run("N15", "Update ticket with invalid category", lambda: user.put(f"/tickets/{t2}", json={**TICKET, "category": "Accounts"}), 422, "WARNING", "Invalid request data", "N15_InvalidCategory.png")
    user.post("/logout")
    run("N16", "Access protected endpoint after logout", lambda: user.get("/tickets"), 401, "WARNING", "Unauthorized access attempt", "N16_AfterLogout.png")
    user.post("/login", json=cred)
    run("N17", "Normal user attempts administrator ticket update", lambda: user.patch(f"/admin/tickets/{t2}", json={"status": "Closed"}), 403, "WARNING", "normal user attempted administrator operation", "N17_UserAdminPatch.png")
    r = run("N18", "Public registration attempts to assign admin role (role safely defaults to user)",
            lambda: fresh.post("/register", json={"name": "Mallory", "email": "mallory@example.com", "password": "Support@123", "role": "admin"}),
            201, "INFO", "New user registered", "N18_AdminRoleAttempt.png")
    assert r.json()["role"] == "user"

# ----------------------------------------------------------- exceptions
ticket_cache.clear()
ex_user = client()
ex_user.post("/register", json={"name": "Exc User", "email": "exc@example.com", "password": "Support@123"})
ex_user.post("/login", json={"email": "exc@example.com", "password": "Support@123"})
real_id = ex_user.post("/tickets", json=TICKET).json()["id"]
SAFE = 500

def check_safe(sid, fn, needle, shot, desc):
    r = run(sid, desc, fn, SAFE, "ERROR", needle, shot)
    safe = r.json() == {"detail": "An unexpected error occurred"} and "Traceback" not in r.text
    RESULTS[-1]["status_ok"] = RESULTS[-1]["status_ok"] and safe

with patch.object(TicketRepository, "create", side_effect=SQLAlchemyError("simulated database failure")):
    check_safe("E01", lambda: ex_user.post("/tickets", json=TICKET), "Database operation failed during ticket creation", "E01_DatabaseFailure.png", "Database operation fails during ticket creation (controlled patch)")
ticket_cache.clear()
with patch.object(TicketRepository, "list_for_user", side_effect=SQLAlchemyError("simulated database failure")):
    check_safe("E02", lambda: ex_user.get("/tickets"), "Database operation failed during ticket retrieval", "E02_RetrievalFailure.png", "Database operation fails during ticket retrieval (controlled patch)")
with patch.object(TicketRepository, "update", side_effect=RuntimeError("simulated unexpected failure")):
    check_safe("E03", lambda: ex_user.patch(f"/tickets/{real_id}", json={"priority": "High"}), "Unexpected application exception during ticket update", "E03_UpdateException.png", "Unexpected exception during ticket update (controlled patch)")
with patch.object(TicketRepository, "delete", side_effect=RuntimeError("simulated unexpected failure")):
    check_safe("E04", lambda: ex_user.delete(f"/tickets/{real_id}"), "Unexpected application exception during ticket deletion", "E04_DeleteException.png", "Unexpected exception during ticket deletion (controlled patch)")

mock_repo = MagicMock(name="TicketRepository")
mock_repo.get.side_effect = SQLAlchemyError("simulated mocked-dependency failure")
mock_user = MagicMock(id=1, role="user", name="Mock")
app.dependency_overrides[get_ticket_repo] = lambda: mock_repo
app.dependency_overrides[get_current_user] = lambda: mock_user
check_safe("E05", lambda: client().get("/tickets/1"), "Database operation failed during ticket retrieval", "E05_MockedDependencyException.png", "Mocked dependency (MagicMock) raises an exception")
app.dependency_overrides.clear()

def broken_db():
    raise RuntimeError("simulated: cannot open database session")
    yield
app.dependency_overrides[get_db] = broken_db
check_safe("E06", lambda: client().get("/tickets"), "Unexpected application exception", "E06_SessionFailure.png", "Database session/dependency fails (controlled override)")
app.dependency_overrides.clear()

# -------------------------------------------------------------- reports
def passed(r):
    return r["status_ok"] and r["log_ok"]

order = {"P": 0, "N": 1, "E": 2}
RESULTS.sort(key=lambda r: (order[r["id"][0]], r["id"]))
sub = {"P": "Positive", "N": "Negative", "E": "Exceptions"}

with open(ROOT / "Scenario_Verification_Sheet.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Scenario ID", "Executed (Yes/No)", "Screenshot filename", "Log verified (Yes/No)", "Expected log level", "Matching log entry"])
    for r in RESULTS:
        w.writerow([r["id"], "Yes", f'{sub[r["id"][0]]}/{r["shot"]}', "Yes" if r["log_ok"] else "No", r["level"], r["log_line"]])

with open(ROOT / "Scenario_Verification_Sheet.md", "w", encoding="utf-8") as f:
    f.write("# Scenario Verification Sheet (Scenario -> Screenshot -> Application Log)\n\n")
    f.write("| Scenario ID | Executed (Yes/No) | Screenshot filename | Log verified (Yes/No) | Level | Application log entry |\n|---|---|---|---|---|---|\n")
    for r in RESULTS:
        f.write(f"| {r['id']} | Yes | {sub[r['id'][0]]}/{r['shot']} | {'Yes' if r['log_ok'] else 'No'} | {r['level']} | `{r['log_line'].replace('|', chr(92) + '|')}` |\n")

with open(ROOT / "Scenario_Execution_Report.md", "w", encoding="utf-8") as f:
    f.write("# Scenario Execution Report\n\n| ID | Scenario | Expected HTTP | Actual HTTP | Result | Response (truncated) |\n|---|---|---|---|---|---|\n")
    for r in RESULTS:
        f.write(f"| {r['id']} | {r['desc']} | {r['expected']} | {r['status']} | {'PASS' if passed(r) else 'FAIL'} | `{r['body'].replace('|', '/')}` |\n")

total, ok = len(RESULTS), sum(passed(r) for r in RESULTS)
print(f"\n{ok}/{total} scenarios passed (HTTP status + log entry verified).")
print("Written: Scenario_Verification_Sheet.md/.csv, Scenario_Execution_Report.md, logs/application.log")
sys.exit(0 if ok == total else 1)
