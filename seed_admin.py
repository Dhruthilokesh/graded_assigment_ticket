"""Controlled administrator setup (admin is never creatable via /register).

Usage:
    set ADMIN_EMAIL / ADMIN_PASSWORD (and optionally ADMIN_NAME) in the environment, then
        python seed_admin.py
    If variables are missing you will be prompted for them.
"""
import getpass
import os

from auth import hash_password
from crud import UserRepository
from database import Base, SessionLocal, engine
from logging_config import logger
import models  # noqa: F401


def main() -> None:
    non_interactive = bool(os.getenv("ADMIN_EMAIL") and os.getenv("ADMIN_PASSWORD"))
    name = os.getenv("ADMIN_NAME") or ("System Administrator" if non_interactive
                                        else input("Admin name [System Administrator]: ").strip() or "System Administrator")
    email = (os.getenv("ADMIN_EMAIL") or input("Admin email: ").strip()).lower()
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Admin password (min 8 chars): ")
    if not email or len(password) < 8:
        raise SystemExit("A valid email and a password of at least 8 characters are required.")

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        repo = UserRepository(db)
        if repo.get_by_email(email):
            print(f"User {email} already exists - nothing to do.")
            return
        user = repo.create(name, email, hash_password(password), role="admin")
        logger.info("Administrator account created via seed script: user_id=%s email=%s", user.id, user.email)
        print(f"Administrator created: id={user.id} email={user.email}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
