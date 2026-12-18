"""Database operations (repositories). Routes depend on these via FastAPI
dependencies so tests can replace them with MagicMock objects."""
from typing import Dict, List, Optional

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from database import get_db
from models import SupportTicket, User, utcnow

STATUSES = ("Open", "In Progress", "Resolved", "Closed")


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, user_id: int) -> Optional[User]:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> Optional[User]:
        return self.db.scalar(select(User).where(User.email == email))

    def create(self, name: str, email: str, hashed_password: str, role: str = "user") -> User:
        user = User(name=name, email=email, password=hashed_password, role=role, is_active=True)
        try:
            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)
            return user
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def list_all(self) -> List[User]:
        return list(self.db.scalars(select(User).order_by(User.id)))

    def count(self) -> int:
        return self.db.scalar(select(func.count(User.id))) or 0


class TicketRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, user_id: int, data: dict) -> SupportTicket:
        ticket = SupportTicket(user_id=user_id, status="Open", **data)
        try:
            self.db.add(ticket)
            self.db.commit()
            self.db.refresh(ticket)
            return ticket
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def get(self, ticket_id: int) -> Optional[SupportTicket]:
        return self.db.get(SupportTicket, ticket_id)

    def list_for_user(self, user_id: int) -> List[SupportTicket]:
        stmt = select(SupportTicket).where(SupportTicket.user_id == user_id).order_by(SupportTicket.id)
        return list(self.db.scalars(stmt))

    def recent_for_user(self, user_id: int, limit: int = 5) -> List[SupportTicket]:
        stmt = (
            select(SupportTicket)
            .where(SupportTicket.user_id == user_id)
            .order_by(SupportTicket.created_at.desc(), SupportTicket.id.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def list_all(self) -> List[SupportTicket]:
        stmt = select(SupportTicket).options(joinedload(SupportTicket.user)).order_by(SupportTicket.id)
        return list(self.db.scalars(stmt))

    def update(self, ticket: SupportTicket, changes: dict) -> SupportTicket:
        try:
            for field, value in changes.items():
                setattr(ticket, field, value)
            ticket.updated_at = utcnow()
            self.db.commit()
            self.db.refresh(ticket)
            return ticket
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def delete(self, ticket: SupportTicket) -> None:
        try:
            self.db.delete(ticket)
            self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def count_by_status(self, user_id: Optional[int] = None) -> Dict[str, int]:
        stmt = select(SupportTicket.status, func.count(SupportTicket.id)).group_by(SupportTicket.status)
        if user_id is not None:
            stmt = stmt.where(SupportTicket.user_id == user_id)
        counts = {s: 0 for s in STATUSES}
        for status, n in self.db.execute(stmt):
            counts[status] = n
        return counts


# ---- dependency providers (override these in tests with MagicMock) ----
def get_user_repo(db: Session = Depends(get_db)) -> UserRepository:
    return UserRepository(db)


def get_ticket_repo(db: Session = Depends(get_db)) -> TicketRepository:
    return TicketRepository(db)
