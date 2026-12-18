"""Pydantic v2 request and response models."""
from datetime import datetime
from typing import Annotated, List, Literal, Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Category = Literal["Technical", "Billing", "General"]
Priority = Literal["Low", "Medium", "High"]
Status = Literal["Open", "In Progress", "Resolved", "Closed"]

NonEmptyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]

MIN_PASSWORD_LENGTH = 8


# ---------------------------------------------------------------- requests
class UserCreate(BaseModel):
    """Registration. A 'role' field, if sent, is ignored: role is always 'user'."""
    name: NonEmptyName
    email: EmailStr
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=64)

    @field_validator("email")
    @classmethod
    def normalise_email(cls, v: str) -> str:
        return v.lower()

    @field_validator("password")
    @classmethod
    def bcrypt_limit(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password is too long")
        return v


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalise_email(cls, v: str) -> str:
        return v.lower()


class TicketCreate(BaseModel):
    """user_id is intentionally absent: ownership comes from the session."""
    title: Title
    description: Description
    category: Category
    priority: Priority


class TicketUpdate(BaseModel):
    """PUT - complete update of the editable fields."""
    title: Title
    description: Description
    category: Category
    priority: Priority


class _AtLeastOneField(BaseModel):
    @model_validator(mode="after")
    def _check(self):
        provided = self.model_fields_set
        if not provided:
            raise ValueError("At least one field must be provided")
        for name in provided:
            if getattr(self, name) is None:
                raise ValueError(f"'{name}' cannot be null")
        return self


class TicketPatch(_AtLeastOneField):
    """PATCH - only supplied fields change."""
    title: Optional[Title] = None
    description: Optional[Description] = None
    category: Optional[Category] = None
    priority: Optional[Priority] = None


class AdminTicketPatch(_AtLeastOneField):
    """Administrator PATCH - status and/or priority only."""
    status: Optional[Status] = None
    priority: Optional[Priority] = None


# --------------------------------------------------------------- responses
class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    role: str
    is_active: bool


class TicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str
    category: str
    priority: str
    status: str
    user_id: int
    created_at: datetime
    updated_at: datetime


class AdminTicketResponse(TicketResponse):
    user: UserResponse


class LoginResponse(BaseModel):
    message: str
    user_id: int
    role: str


class MessageResponse(BaseModel):
    message: str


class DashboardResponse(BaseModel):
    message: str
    user_id: int
    user_name: str
    total_tickets: int
    open_tickets: int
    in_progress_tickets: int
    resolved_tickets: int
    recent_tickets: List[TicketResponse]


class AdminDashboardResponse(BaseModel):
    total_users: int
    total_tickets: int
    open_tickets: int
    in_progress_tickets: int
    resolved_tickets: int
    closed_tickets: int
