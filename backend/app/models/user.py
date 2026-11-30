"""
Vakalat AI — User & Subscription Models
=========================================
SQLAlchemy ORM model for users/subscriptions + Pydantic v2 schemas for Auth API.
"""

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Boolean, Column, DateTime, Integer, String

from ..db.database import Base


# ─────────────────────────────────────────────────────────────────────────────
# SQLALCHEMY ORM MODEL
# ─────────────────────────────────────────────────────────────────────────────

class User(Base):
    """
    User account & subscription status table.
    """
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)

    is_active = Column(Boolean, default=True, nullable=False)
    is_subscribed = Column(Boolean, default=False, nullable=False)
    subscription_plan = Column(String(50), nullable=True)  # e.g. 'monthly', 'yearly'
    subscription_expires_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


# ─────────────────────────────────────────────────────────────────────────────
# PYDANTIC V2 SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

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
    is_subscribed: bool
    subscription_plan: Optional[str] = None
    subscription_expires_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    """JWT access token response."""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class SubscriptionRequest(BaseModel):
    """Request body to activate a subscription plan (dev/webhook)."""
    plan: str = Field(..., pattern="^(monthly|yearly)$", description="'monthly' or 'yearly'")
