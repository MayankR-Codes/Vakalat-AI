"""Free account registration, sign-in, and profile endpoints."""

import os
import secrets
import string
import time

from pydantic import BaseModel, EmailStr, Field
from fastapi import Header, APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..auth_route import AuthRoute

from ...api.deps import get_current_user
from .google_auth import GoogleIdentity, google_router
from ...db.database import get_db
from ...models.user import (
    PasswordResetState,
    TokenResponse,
    User,
    UserCreate,
    UserLogin,
    UserResponse,
)
from ...services.auth_service import (
    BCRYPT_MAX_PASSWORD_BYTES,
    create_access_token,
    hash_password,
    verify_password,
)

auth_router = APIRouter(route_class=AuthRoute)
auth_router.include_router(google_router)


def require_verified_request(x_registration_key: str = Header(default="")):
    expected = os.getenv("REGISTRATION_KEY")
    if not expected or not secrets.compare_digest(
        x_registration_key.encode(), expected.encode()
    ):
        raise HTTPException(403, "Verify your email through Vakalat first.")


def validate_new_password(password: str):
    if len(password.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
        raise HTTPException(422, "Use at most 72 bytes for the password.")
    groups = (string.ascii_uppercase, string.ascii_lowercase, string.digits, string.punctuation)
    if len(password) < 6 or not all(any(c in group for c in password) for group in groups):
        raise HTTPException(422, "Use at least six characters including uppercase, lowercase, a number and a symbol.")


class PasswordReset(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    verified_at_ms: int = Field(strict=True, gt=0)


@auth_router.post("/reset-password", dependencies=[Depends(require_verified_request)])
def reset_password(request: PasswordReset, db: Session = Depends(get_db)):
    validate_new_password(request.password)
    user = db.query(User).filter(User.email == request.email).with_for_update().first()
    if not user or not user.is_active:
        raise HTTPException(404, "No active account for this email. Check the address.")
    state = db.get(PasswordResetState, user.id)
    now = time.time_ns() // 1_000_000
    if not 0 <= now - request.verified_at_ms < 600000 or (
        state and request.verified_at_ms <= state.changed_ms
    ):
        raise HTTPException(403, "Verification expired. Request another code.")
    user.hashed_password = hash_password(request.password)
    if not state:
        state = PasswordResetState(user_id=user.id)
        db.add(state)
    state.changed_ms = max(request.verified_at_ms, time.time_ns() // 1_000_000)
    db.commit()
    return {"ok": True}


@auth_router.post(
    "/register",
    dependencies=[Depends(require_verified_request)],
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register New User",
)
def register_user(request: UserCreate, db: Session = Depends(get_db)):
    """Creates a new user account and returns a JWT access token."""
    validate_new_password(request.password)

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
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.query(User.id).filter(User.email == request.email).first():
            raise HTTPException(409, "An account with this email already exists.") from None
        raise HTTPException(500, "Account creation failed.") from None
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
    user = db.query(User).filter(User.email == request.email).with_for_update(read=True).first()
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
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Returns the authenticated user's profile."""
    profile = UserResponse.model_validate(current_user)
    profile.google_linked = db.query(GoogleIdentity).filter_by(user_id=current_user.id).first() is not None
    return profile


@auth_router.get("/tutor-access-check", summary="Check signed-in tutor access")
def check_tutor_access(current_user: User = Depends(get_current_user)):
    return {"access": True}
