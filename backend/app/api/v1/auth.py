"""Free account registration, sign-in, and profile endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ...api.deps import get_current_user
from .google_auth import GoogleIdentity, google_router
from ...db.database import get_db
from ...models.user import (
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

auth_router = APIRouter()
auth_router.include_router(google_router)


@auth_router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register New User",
)
def register_user(request: UserCreate, db: Session = Depends(get_db)):
    """Creates a new user account and returns a JWT access token."""
    if len(request.password.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
        raise HTTPException(
            status_code=422,
            detail="Password must be at most 72 bytes when encoded as UTF-8.",
        )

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
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Returns the authenticated user's profile."""
    profile = UserResponse.model_validate(current_user)
    profile.google_linked = db.query(GoogleIdentity).filter_by(user_id=current_user.id).first() is not None
    return profile


@auth_router.get("/tutor-access-check", summary="Check signed-in tutor access")
def check_tutor_access(current_user: User = Depends(get_current_user)):
    return {"access": True}
