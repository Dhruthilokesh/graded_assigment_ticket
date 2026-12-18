"""Online Support Ticket Management System - FastAPI application.

Run:  uvicorn main:app --reload      Swagger UI: http://127.0.0.1:8000/docs
"""
import os
import secrets
from contextlib import asynccontextmanager, contextmanager
from typing import List

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

import models  # noqa: F401  (registers tables on Base)
from auth import (
    FORBIDDEN,
    LoggedHTTPException,
    get_current_user,
    hash_password,
    require_admin,
    require_normal_user,
    verify_password,
)
from cache import tickets_key, ticket_cache
from crud import TicketRepository, UserRepository, get_ticket_repo, get_user_repo
from database import Base, engine
from logging_config import logger
from schemas import (
    AdminDashboardResponse,
    AdminTicketPatch,
    AdminTicketResponse,
    DashboardResponse,
    LoginResponse,
    MessageResponse,
    TicketCreate,
    TicketPatch,
    TicketResponse,
    TicketUpdate,
    UserCreate,
    UserLogin,
    UserResponse,
)

GENERIC_ERROR = "An unexpected error occurred"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    logger.info("Application started; database tables ensured")
    yield
    logger.info("Application stopped")


app = FastAPI(
    title="Online Support Ticket Management System",
    description="Session-authenticated REST API for support tickets (FastAPI + SQLAlchemy + SQLite).",
    version="1.0.0",
    lifespan=lifespan,
)

# ------------------------------------------------------------------ session
_secret = os.getenv("SESSION_SECRET_KEY")
if not _secret:
    _secret = secrets.token_urlsafe(32)
    logger.warning("SESSION_SECRET_KEY not set; using a temporary random secret (sessions reset on restart)")

app.add_middleware(
    SessionMiddleware,
    secret_key=_secret,
    session_cookie="session",
    max_age=60 * 60 * 8,
    same_site="lax",
    https_only=False,  # set True behind HTTPS
)


# --------------------------------------------------------- error handling
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # 'input' is stripped on purpose: it may contain passwords.
    errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    summary = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in errors)
    logger.warning("Invalid request data: %s %s - %s", request.method, request.url.path, summary)
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if not getattr(exc, "already_logged", False):
        where = f"{request.method} {request.url.path}"
        if exc.status_code == 401:
            logger.warning("Unauthorized access attempt: %s - %s", where, exc.detail)
        elif exc.status_code == 403:
            logger.warning("Forbidden access attempt: %s - %s", where, exc.detail)
        elif exc.status_code == 404:
            logger.warning("Resource not found: %s - %s", where, exc.detail)
        elif exc.status_code >= 500:
            logger.error("Server error %s: %s - %s", exc.status_code, where, exc.detail)
        else:
            logger.warning("HTTP %s: %s - %s", exc.status_code, where, exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail},
                        headers=getattr(exc, "headers", None))


@app.exception_handler(Exception)
async def unexpected_exception_handler(request: Request, exc: Exception):
    logger.error("Unexpected application exception: %s %s - %s: %s",
                 request.method, request.url.path, type(exc).__name__, exc, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": GENERIC_ERROR})


@contextmanager
def guarded(action: str):
    """Log DB/unexpected failures at ERROR and convert them to a safe HTTP 500."""
    try:
        yield
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.error("Database operation failed during %s: %s", action, type(exc).__name__, exc_info=exc)
        raise LoggedHTTPException(status_code=500, detail=GENERIC_ERROR)
    except Exception as exc:
        logger.error("Unexpected application exception during %s: %s", action, type(exc).__name__, exc_info=exc)
        raise LoggedHTTPException(status_code=500, detail=GENERIC_ERROR)


def get_ticket_or_error(tickets: TicketRepository, ticket_id: int, user):
    """404 if missing; 403 if a normal user touches someone else's ticket (policy: 403)."""
    ticket = tickets.get(ticket_id)
    if ticket is None:
        logger.warning("Ticket not found: id=%s requested by user_id=%s", ticket_id, user.id)
        raise LoggedHTTPException(status_code=404, detail="Ticket not found")
    if user.role != "admin" and ticket.user_id != user.id:
        logger.warning("Forbidden access: user_id=%s attempted to access ticket %s owned by user_id=%s",
                       user.id, ticket_id, ticket.user_id)
        raise LoggedHTTPException(status_code=403, detail=FORBIDDEN)
    return ticket


# ----------------------------------------------------------- authentication
@app.post("/register", response_model=UserResponse, status_code=201, tags=["Authentication"])
def register(payload: UserCreate, users: UserRepository = Depends(get_user_repo)):
    with guarded("registration"):
        if users.get_by_email(payload.email):
            logger.warning("Registration conflict: email already registered (%s)", payload.email)
            raise LoggedHTTPException(status_code=409, detail="Email already registered")
        try:
            user = users.create(payload.name, payload.email, hash_password(payload.password), role="user")
        except IntegrityError:
            logger.warning("Registration conflict: email already registered (%s)", payload.email)
            raise LoggedHTTPException(status_code=409, detail="Email already registered")
        logger.info("New user registered: user_id=%s email=%s", user.id, user.email)
        return user


@app.post("/login", response_model=LoginResponse, tags=["Authentication"])
def login(payload: UserLogin, request: Request, users: UserRepository = Depends(get_user_repo)):
    with guarded("login"):
        user = users.get_by_email(payload.email)
        if not verify_password(payload.password, user.password if user else None):
            logger.warning("Invalid login credentials for email=%s", payload.email)
            raise LoggedHTTPException(status_code=401, detail="Invalid email or password")
        if not user.is_active:
            logger.warning("Login rejected: inactive account user_id=%s", user.id)
            raise LoggedHTTPException(status_code=403, detail="Account is inactive")
        request.session.clear()  # new session on login (prevents fixation)
        request.session["user_id"] = user.id
        request.session["role"] = user.role
        logger.info("User logged in successfully: user_id=%s role=%s", user.id, user.role)
        return LoginResponse(message="Login successful", user_id=user.id, role=user.role)


@app.post("/logout", response_model=MessageResponse, tags=["Authentication"])
def logout(request: Request):
    user_id = request.session.get("user_id")
    request.session.clear()
    logger.info("User logged out: user_id=%s", user_id)
    return MessageResponse(message="Logout successful")


# ------------------------------------------------------------------ tickets
@app.post("/tickets", response_model=TicketResponse, status_code=201, tags=["Tickets"])
def create_ticket(payload: TicketCreate, user=Depends(require_normal_user),
                  tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("ticket creation"):
        ticket = tickets.create(user.id, payload.model_dump())  # user_id from session only
        ticket_cache.invalidate(tickets_key(user.id))
        logger.info("Ticket created successfully: ticket_id=%s user_id=%s", ticket.id, user.id)
        return ticket


@app.get("/tickets", response_model=List[TicketResponse], tags=["Tickets"])
def list_my_tickets(user=Depends(get_current_user), tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("ticket retrieval"):
        key = tickets_key(user.id)
        cached = ticket_cache.get(key)
        if cached is not None:
            logger.info("Tickets retrieved (cache hit): user_id=%s count=%s", user.id, len(cached))
            return cached
        result = [TicketResponse.model_validate(t).model_dump(mode="json")
                  for t in tickets.list_for_user(user.id)]
        ticket_cache.set(key, result)
        logger.info("Tickets retrieved (database): user_id=%s count=%s", user.id, len(result))
        return result


@app.get("/tickets/{ticket_id}", response_model=TicketResponse, tags=["Tickets"])
def get_ticket(ticket_id: int, user=Depends(get_current_user),
               tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("ticket retrieval"):
        ticket = get_ticket_or_error(tickets, ticket_id, user)
        logger.info("Ticket retrieved: ticket_id=%s user_id=%s", ticket_id, user.id)
        return ticket


@app.put("/tickets/{ticket_id}", response_model=TicketResponse, tags=["Tickets"])
def update_ticket(ticket_id: int, payload: TicketUpdate, user=Depends(get_current_user),
                  tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("ticket update"):
        ticket = get_ticket_or_error(tickets, ticket_id, user)
        owner_id = ticket.user_id
        updated = tickets.update(ticket, payload.model_dump())
        ticket_cache.invalidate(tickets_key(owner_id))
        logger.info("Ticket updated successfully (PUT): ticket_id=%s by user_id=%s", ticket_id, user.id)
        return updated


@app.patch("/tickets/{ticket_id}", response_model=TicketResponse, tags=["Tickets"])
def patch_ticket(ticket_id: int, payload: TicketPatch, user=Depends(get_current_user),
                 tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("ticket update"):
        ticket = get_ticket_or_error(tickets, ticket_id, user)
        owner_id = ticket.user_id
        changes = payload.model_dump(exclude_unset=True)
        updated = tickets.update(ticket, changes)
        ticket_cache.invalidate(tickets_key(owner_id))
        logger.info("Ticket updated successfully (PATCH %s): ticket_id=%s by user_id=%s",
                    sorted(changes), ticket_id, user.id)
        return updated


@app.delete("/tickets/{ticket_id}", response_model=MessageResponse, tags=["Tickets"])
def delete_ticket(ticket_id: int, user=Depends(get_current_user),
                  tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("ticket deletion"):
        ticket = get_ticket_or_error(tickets, ticket_id, user)
        owner_id = ticket.user_id
        tickets.delete(ticket)
        ticket_cache.invalidate(tickets_key(owner_id))
        logger.info("Ticket deleted: ticket_id=%s by user_id=%s role=%s", ticket_id, user.id, user.role)
        return MessageResponse(message="Ticket deleted successfully")


# --------------------------------------------------------------- dashboards
@app.get("/dashboard", response_model=DashboardResponse, tags=["Dashboard"])
def user_dashboard(user=Depends(require_normal_user), tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("user dashboard"):
        counts = tickets.count_by_status(user.id)
        recent = tickets.recent_for_user(user.id, limit=5)
        logger.info("User dashboard viewed: user_id=%s", user.id)
        return DashboardResponse(
            message=f"Welcome, {user.name} (User ID: {user.id})",
            user_id=user.id,
            user_name=user.name,
            total_tickets=sum(counts.values()),
            open_tickets=counts["Open"],
            in_progress_tickets=counts["In Progress"],
            resolved_tickets=counts["Resolved"],
            recent_tickets=[TicketResponse.model_validate(t) for t in recent],
        )


@app.get("/admin/dashboard", response_model=AdminDashboardResponse, tags=["Admin"])
def admin_dashboard(admin=Depends(require_admin), users: UserRepository = Depends(get_user_repo),
                    tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("admin dashboard"):
        counts = tickets.count_by_status()
        logger.info("Admin dashboard viewed: admin_id=%s", admin.id)
        return AdminDashboardResponse(
            total_users=users.count(),
            total_tickets=sum(counts.values()),
            open_tickets=counts["Open"],
            in_progress_tickets=counts["In Progress"],
            resolved_tickets=counts["Resolved"],
            closed_tickets=counts["Closed"],
        )


@app.get("/admin/users", response_model=List[UserResponse], tags=["Admin"])
def admin_list_users(admin=Depends(require_admin), users: UserRepository = Depends(get_user_repo)):
    with guarded("admin user listing"):
        result = users.list_all()
        logger.info("Admin activity: admin_id=%s retrieved all users (count=%s)", admin.id, len(result))
        return result


@app.get("/admin/tickets", response_model=List[AdminTicketResponse], tags=["Admin"])
def admin_list_tickets(admin=Depends(require_admin), tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("admin ticket listing"):
        result = tickets.list_all()
        logger.info("Admin activity: admin_id=%s retrieved all tickets (count=%s)", admin.id, len(result))
        return result


@app.patch("/admin/tickets/{ticket_id}", response_model=TicketResponse, tags=["Admin"])
def admin_update_ticket(ticket_id: int, payload: AdminTicketPatch, admin=Depends(require_admin),
                        tickets: TicketRepository = Depends(get_ticket_repo)):
    with guarded("admin ticket update"):
        ticket = tickets.get(ticket_id)
        if ticket is None:
            logger.warning("Ticket not found: id=%s requested by admin_id=%s", ticket_id, admin.id)
            raise LoggedHTTPException(status_code=404, detail="Ticket not found")
        owner_id = ticket.user_id
        changes = payload.model_dump(exclude_unset=True)
        updated = tickets.update(ticket, changes)
        ticket_cache.invalidate(tickets_key(owner_id))
        logger.info("Admin activity: administrator updated ticket status/priority: admin_id=%s ticket_id=%s changes=%s",
                    admin.id, ticket_id, changes)
        return updated


@app.get("/", include_in_schema=False)
def root():
    return {"message": "Support Ticket Management API. Open /docs for Swagger UI."}
