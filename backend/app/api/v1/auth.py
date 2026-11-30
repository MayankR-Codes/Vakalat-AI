"""
Vakalat AI — Auth & Subscription API Endpoints
================================================
Handles user registration, JWT login, profile, and subscription status.

Endpoints:
    POST /api/v1/auth/register           ← Create new user account
    POST /api/v1/auth/login              ← Authenticate & receive JWT token
    GET  /api/v1/auth/me                 ← Get current user profile
    POST /api/v1/auth/subscribe          ← Activate subscription plan
    GET  /api/v1/auth/tutor-access-check ← Verify Phase 2 paywall access
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ...api.deps import get_current_user, require_subscription
from ...db.database import get_db
from ...models.user import (
    SubscriptionRequest,
    TokenResponse,
    User,
    UserCreate,
    UserLogin,
    UserResponse,
)
from ...services.auth_service import (
    create_access_token,
    hash_password,
    verify_password,
)

auth_router = APIRouter()


@auth_router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register New User",
)
def register_user(request: UserCreate, db: Session = Depends(get_db)):
    """Creates a new user account and returns a JWT access token."""
    existing = db.query(User).filter(User.email == request.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=request.email,
        full_name=request.full_name,
        hashed_password=hash_password(request.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=str(user.id))
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@auth_router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Login User",
)
def login_user(request: UserLogin, db: Session = Depends(get_db)):
    """Authenticates user credentials and returns a JWT access token."""
    user = db.query(User).filter(User.email == request.email).first()
    if not user or not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled.",
        )

    token = create_access_token(subject=str(user.id))
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@auth_router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Current User Profile",
)
def get_me(current_user: User = Depends(get_current_user)):
    """Returns the authenticated user's profile and subscription status."""
    return UserResponse.model_validate(current_user)


@auth_router.post(
    "/subscribe",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Activate Subscription Plan",
)
def activate_subscription(
    request: SubscriptionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Activates a monthly (30 days) or yearly (365 days) subscription.
    In production, this is triggered after Razorpay/Stripe webhook verification.
    """
    days = 365 if request.plan == "yearly" else 30
    current_user.is_subscribed = True
    current_user.subscription_plan = request.plan
    current_user.subscription_expires_at = datetime.now(timezone.utc) + timedelta(days=days)
    db.commit()
    db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@auth_router.get(
    "/tutor-access-check",
    status_code=status.HTTP_200_OK,
    summary="Verify Phase 2 Paywall Access",
)
def check_tutor_access(current_user: User = Depends(require_subscription)):
    """Protected endpoint to verify active subscription for Law Tutor AI."""
    return {
        "access": True,
        "plan": current_user.subscription_plan,
        "expires_at": current_user.subscription_expires_at,
    }
