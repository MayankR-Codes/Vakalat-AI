"""
Vakalat AI — FastAPI Auth & Paywall Dependencies
===================================================
Provides:
  - get_current_user: Validates JWT Bearer token and loads User from DB.
    In FREE_TESTING_MODE, falls back to a demo user if no token is provided.
  - require_subscription: Paywall dependency for Phase 2 (Law Tutor & Grader).
    Bypassed when FREE_TESTING_MODE is True.
"""

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..config import FREE_TESTING_MODE
from ..db.database import get_db
from ..models.user import User
from ..services.auth_service import decode_access_token, hash_password

bearer_scheme = HTTPBearer(auto_error=False)


def _get_or_create_demo_user(db: Session) -> User:
    """Returns a persistent demo user for FREE_TESTING_MODE."""
    demo = db.query(User).filter(User.email == "demo@vakalat.ai").first()
    if not demo:
        demo = User(
            email="demo@vakalat.ai",
            full_name="Demo Tester",
            hashed_password=hash_password("demo1234"),
            is_active=True,
            is_subscribed=True,
            subscription_plan="free_testing",
        )
        db.add(demo)
        db.commit()
        db.refresh(demo)
    return demo


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Validates the Authorization: Bearer <token> header and returns the active User.
    In FREE_TESTING_MODE, allows unauthenticated requests using a demo user.
    """
    if not credentials or not credentials.credentials:
        if FREE_TESTING_MODE:
            return _get_or_create_demo_user(db)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please provide a Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )

    return user


def require_subscription(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """
    Paywall dependency for Phase 2 endpoints.
    Bypassed when FREE_TESTING_MODE is enabled.
    """
    if FREE_TESTING_MODE:
        return current_user

    if not current_user.is_subscribed:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Active subscription required to access Law Tutor AI.",
        )

    if current_user.subscription_expires_at:
        expires_at = current_user.subscription_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < datetime.now(timezone.utc):
            current_user.is_subscribed = False
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Your subscription has expired. Please renew to continue.",
            )

    return current_user
