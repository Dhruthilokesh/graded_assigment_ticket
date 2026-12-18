"""SQLAlchemy models: exactly two tables - users and support_tickets."""
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from database import Base


def utcnow() -> datetime:
    """Naive UTC timestamp (matches the assignment's example timestamps)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password = Column(String(255), nullable=False)  # hashed, never returned
    role = Column(String(20), nullable=False, default="user")  # user | admin
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    # One user -> many tickets
    tickets = relationship("SupportTicket", back_populates="user", cascade="all, delete-orphan")


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(20), nullable=False)  # Technical | Billing | General
    priority = Column(String(20), nullable=False)  # Low | Medium | High
    status = Column(String(20), nullable=False, default="Open")  # Open | In Progress | Resolved | Closed
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    # Each ticket -> exactly one user
    user = relationship("User", back_populates="tickets")
