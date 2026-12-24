"""User account and authentication models."""

from datetime import datetime, timezone

from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import BigInteger, ForeignKey, Boolean, Column, DateTime, Integer, String

from ..db.database import Base


# ─────────────────────────────────────────────────────────────────────────────
# SQLALCHEMY ORM MODEL
# ─────────────────────────────────────────────────────────────────────────────

class User(Base):
    """
    User account table.
    """
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)

    is_active = Column(Boolean, default=True, nullable=False)
    # Older databases require a value on insert for this non-null column.
    _legacy_subscription = Column("is_subscribed", Boolean, default=False, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


# ─────────────────────────────────────────────────────────────────────────────
# PYDANTIC V2 SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class PasswordResetState(Base):
    __tablename__ = "password_reset_state"
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    changed_ms = Column(BigInteger, nullable=False)


def session_revoked(db, user_id, claims):
    state = db.get(PasswordResetState, user_id)
    return state is not None and claims.get("issued_ms", 0) <= state.changed_ms


class UserCreate(BaseModel):
    """Request body for POST /api/v1/auth/register"""
    email: EmailStr = Field(..., description="User email address.")
    full_name: str = Field(..., min_length=2, max_length=100, description="Full name.")
    password: str = Field(..., min_length=6, max_length=128, description="Account password.")


class UserLogin(BaseModel):
    """Request body for POST /api/v1/auth/login"""
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    """Public user profile returned by API."""
    id: int
    email: EmailStr
    full_name: str
    is_active: bool
    created_at: datetime
    google_linked: bool = False

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    """JWT access token response."""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
