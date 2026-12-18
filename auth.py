"""Password hashing, session-based authentication and role-based authorization."""
from fastapi import Depends, HTTPException, Request
from passlib.context import CryptContext

from crud import UserRepository, get_user_repo
from logging_config import logger

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_DUMMY_HASH = pwd_context.hash("dummy-password-for-timing")

UNAUTHENTICATED = "Authentication required"
FORBIDDEN = "You do not have permission to access this resource"


class LoggedHTTPException(HTTPException):
    """HTTPException whose event has already been logged at the raise site."""
    already_logged = True


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str | None) -> bool:
    # Always run a hash comparison to avoid user-enumeration timing differences.
    return pwd_context.verify(plain, hashed or _DUMMY_HASH) and hashed is not None


def _where(request: Request) -> str:
    return f"{request.method} {request.url.path}"


def get_current_user(request: Request, users: UserRepository = Depends(get_user_repo)):
    """Validate the session. 401 if not logged in."""
    user_id = request.session.get("user_id")
    if user_id is None:
        logger.warning("Unauthorized access attempt: %s - no active session", _where(request))
        raise LoggedHTTPException(status_code=401, detail=UNAUTHENTICATED)
    user = users.get_by_id(user_id)
    if user is None or not user.is_active:
        request.session.clear()
        logger.warning("Unauthorized access attempt: %s - session user invalid or inactive", _where(request))
        raise LoggedHTTPException(status_code=401, detail=UNAUTHENTICATED)
    return user


def require_admin(request: Request, user=Depends(get_current_user)):
    if user.role != "admin":
        logger.warning(
            "Forbidden access: normal user attempted administrator operation (user_id=%s) %s",
            user.id, _where(request),
        )
        raise LoggedHTTPException(status_code=403, detail=FORBIDDEN)
    return user


def require_normal_user(request: Request, user=Depends(get_current_user)):
    if user.role != "user":
        logger.warning("Forbidden access: role '%s' attempted user-only operation (user_id=%s) %s",
                       user.role, user.id, _where(request))
        raise LoggedHTTPException(status_code=403, detail=FORBIDDEN)
    return user
