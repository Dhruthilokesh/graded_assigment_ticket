# Online Support Ticket Management System (FastAPI)

REST API where registered users raise and track support tickets and an administrator manages all tickets.
Session-based authentication (Starlette `SessionMiddleware`, **no JWT**), role-based authorization, SQLite + SQLAlchemy,
Pydantic v2 validation, logging, in-memory caching, Pytest + `unittest.mock.MagicMock`.

## Technologies
FastAPI · SQLite · SQLAlchemy 2.x · Pydantic v2 (`from_attributes`) · Starlette SessionMiddleware · passlib (bcrypt) ·
Python `logging` · dict-based TTL cache · Pytest + FastAPI TestClient + MagicMock · Swagger UI (`/docs`).

## Folder structure
```
SupportTicketManagement/
|-- main.py              # app, middleware, exception handlers, all endpoints
|-- database.py          # engine, SessionLocal, Base, get_db
|-- models.py            # User, SupportTicket (exactly two tables)
|-- schemas.py           # Pydantic request/response models
|-- auth.py              # hashing, session validation, role dependencies
|-- crud.py              # repositories + dependency providers (mockable)
|-- logging_config.py    # logging -> logs/application.log
|-- cache.py             # in-memory TTL cache
|-- seed_admin.py        # controlled administrator creation
|-- run_scenarios.py     # runs P01-P17, N01-N18, E01-E06, builds log + traceability sheet
|-- tests/ (conftest.py, test_tickets.py, test_mocking.py)
|-- logs/application.log
|-- Pytest_Results/pytest_output.txt
|-- Swagger_Screenshots/{Positive,Negative,Exceptions}/
|-- SWAGGER_GUIDE.md, Scenario_Verification_Sheet.md/.csv, Scenario_Execution_Report.md
|-- requirements.txt, .env.example, README.md
```

## Database relationship
`users (1) ──< (many) support_tickets` — `SupportTicket.user_id` is a foreign key to `User.id`.
SQLAlchemy: `User.tickets` (one-to-many, cascade delete) ↔ `SupportTicket.user` (many-to-one).
Columns follow the assignment exactly (table names: `users`, `support_tickets`).

## Installation
```bash
python -m venv venv
# Windows:  venv\Scripts\activate        macOS/Linux:  source venv/bin/activate
pip install -r requirements.txt
```

## Environment variables
| Variable | Purpose |
|---|---|
| `SESSION_SECRET_KEY` | Secret signing the session cookie (**set this**; if missing a random temporary one is generated) |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_NAME` | Used by `seed_admin.py` (prompted if absent) |
| `DATABASE_URL` (optional) | default `sqlite:///./support_tickets.db` |
| `CACHE_TTL_SECONDS` (optional) | default 60 |

Windows (PowerShell): `$env:SESSION_SECRET_KEY="a-long-random-string"`  ·  macOS/Linux: `export SESSION_SECRET_KEY="a-long-random-string"`
(Secrets are never hardcoded or logged.)

## Administrator account setup
Admins cannot be created through `/register` (role is always `user`; a `role` field in the body is ignored).
```bash
# set ADMIN_EMAIL and ADMIN_PASSWORD (min 8 chars) then:
python seed_admin.py          # or just run it and answer the prompts
```

## Run the application
```bash
uvicorn main:app --reload
```
Swagger UI: **http://127.0.0.1:8000/docs** (tables are created automatically on startup).

## Normal user registration
`POST /register` with `{"name": "Asha Rao", "email": "asha@example.com", "password": "Support@123"}` then `POST /login`.
Swagger keeps the `session` cookie automatically (same origin). Follow `SWAGGER_GUIDE.md` for the full demonstration.

## Run the tests
```bash
python -m pytest            # 55 tests: real API tests + MagicMock tests (isolated in-memory DB)
python -m pytest -v | tee Pytest_Results/pytest_output.txt
python run_scenarios.py     # executes all 41 mandatory scenarios & generates logs + traceability sheet
```

## Endpoints
| Method | Path | Access |
|---|---|---|
| POST | /register, /login, /logout | public |
| GET | /dashboard | normal user |
| POST | /tickets | normal user |
| GET | /tickets | logged-in user's own tickets (cached) |
| GET/PUT/PATCH/DELETE | /tickets/{id} | owner or admin |
| GET | /admin/dashboard, /admin/users, /admin/tickets | admin |
| PATCH | /admin/tickets/{id} | admin (status and/or priority) |

## Implemented features & policies
- **Validation**: separate models for register, login, ticket create/PUT/PATCH, admin PATCH, responses. PATCH keeps unspecified fields; empty/null PATCH → 422. Validation errors never echo passwords.
- **Security**: bcrypt hashing; password/hash never returned or logged; session rotated on login, cleared on logout; inactive users rejected.
- **Authorization**: 401 unauthenticated, 403 no permission. **Cross-user policy: 403** if the ticket exists but is not yours, **404** if it does not exist. Admin may view/update/delete any ticket but cannot create tickets or open the user dashboard.
- **Logging** (`logs/application.log`, timestamps + levels): INFO for successes/admin activity, WARNING for failed login, 401/403/404, validation errors, ERROR for DB failures and unexpected exceptions (with stack trace in the log only; clients get `{"detail": "An unexpected error occurred"}`).
- **Caching**: `GET /tickets` cached per user (`tickets:user:<id>`, 60 s TTL); invalidated on create/update/delete (including admin changes to that user's ticket).
- **MagicMock tests**: `get_ticket_repo` / `get_current_user` are replaced through `app.dependency_overrides` (GET success, GET 404, POST create, raised exception, plus E01-E06 failures, ownership and cache-hit assertions). The whole app is never mocked.

## Evidence workflow for submission
1. `python -m pytest -v | tee Pytest_Results/pytest_output.txt` and screenshot the terminal.
2. Delete `logs/application.log`, start the server and perform the Swagger scenarios in `SWAGGER_GUIDE.md`, saving one screenshot per scenario into `Swagger_Screenshots/`.
3. `python run_scenarios.py --exceptions-only` to append the controlled E01–E06 failures (screenshot the terminal output into `Exceptions/`).
4. Check `Scenario_Verification_Sheet.md` against your screenshots (`python run_scenarios.py` regenerates it with log-line matching).
5. Push to Git and record the repository URL and final commit ID:
```bash
git init && git add . && git commit -m "Support Ticket Management System" && git remote add origin <url> && git push -u origin main
git rev-parse HEAD
```
