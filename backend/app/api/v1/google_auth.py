"""Google OIDC authorization-code flow with a browser-bound, one-use handoff."""

import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode, urlsplit

import requests
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import RedirectResponse
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_oauth2_token
from pydantic import BaseModel, EmailStr, Field, ValidationError
from sqlalchemy import Column, ForeignKey, Integer, String, delete, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ... import config
from ...db.database import Base, get_db
from ...models.user import session_revoked, TokenResponse, User, UserResponse
from ...services.auth_service import create_access_token, decode_access_token, hash_password

from ..auth_route import AuthRoute

google_router = APIRouter(prefix="/google", route_class=AuthRoute)
CALLBACK_PATH = "/api/v1/auth/google/callback"
TOKEN_PATTERN = r"^[A-Za-z0-9_-]{43}$"
NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


class GoogleIdentity(Base):
    __tablename__ = "google_identities"
    subject = Column(String(255), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)


class GoogleFlow(Base):
    """Short-lived state or ticket. Raw browser credentials are never persisted."""
    __tablename__ = "google_oauth_flows"
    digest = Column(String(64), primary_key=True)
    expires = Column(Integer, index=True, nullable=False)
    challenge = Column(String(43), nullable=False)
    nonce = Column(String(43))
    verifier = Column(String(43))
    subject = Column(String(255))
    email = Column(String(255))
    name = Column(String(255))


class Start(BaseModel):
    challenge: str = Field(pattern=TOKEN_PATTERN)
    origin: str


class Exchange(BaseModel):
    code: str = Field(pattern=TOKEN_PATTERN)
    verifier: str = Field(pattern=TOKEN_PATTERN)


class Identity(BaseModel):
    sub: str = Field(min_length=1, max_length=255)
    email: EmailStr
    name: str | None = None


def _challenge(value: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(value.encode()).digest()).decode().rstrip("=")


def _digest(kind: str, value: str) -> str:
    return hashlib.sha256((kind + ":" + value).encode()).hexdigest()


def _valid_url(url: str, path: str) -> bool:
    try:
        parts = urlsplit(url)
        return bool(
            parts.hostname and not parts.username and not parts.password
            and parts.path == path and not parts.query and not parts.fragment
            and "\\" not in url and not any(c.isspace() for c in url)
            and (parts.scheme == "https" or
                 (parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1"}))
        )
    except ValueError:
        return False


def _settings():
    if not (config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET
            and _valid_url(config.GOOGLE_REDIRECT_URI, CALLBACK_PATH)
            and _valid_url(config.GOOGLE_FRONTEND_ORIGIN, "")):
        raise HTTPException(503, "Google sign-in is not configured.")


@google_router.post("/start")
def start(body: Start, db: Session = Depends(get_db)):
    _settings()
    if body.origin != config.GOOGLE_FRONTEND_ORIGIN:
        raise HTTPException(400, "Frontend origin does not match the Google sign-in configuration.")
    now = int(time.time())
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    db.execute(delete(GoogleFlow).where(GoogleFlow.expires <= now))
    db.add(GoogleFlow(digest=_digest("state", state), expires=now + 600,
                      challenge=body.challenge, nonce=nonce, verifier=verifier))
    db.commit()
    params = urlencode({
        "client_id": config.GOOGLE_CLIENT_ID,
        "redirect_uri": config.GOOGLE_REDIRECT_URI,
        "response_type": "code", "scope": "openid email profile",
        "state": state, "nonce": nonce, "prompt": "select_account",
        "code_challenge_method": "S256", "code_challenge": _challenge(verifier),
    })
    return {"url": "https://accounts.google.com/o/oauth2/v2/auth?" + params}


def _consume(db: Session, kind: str, value: str, challenge: str | None = None) -> GoogleFlow | None:
    key = _digest(kind, value)
    row = db.get(GoogleFlow, key)
    if not row or row.expires <= time.time() or (
        challenge is not None and not secrets.compare_digest(challenge, row.challenge)
    ):
        db.rollback()
        return None
    # Only one worker can delete the row, including on concurrent callbacks.
    db.expunge(row)
    result = db.execute(delete(GoogleFlow).where(GoogleFlow.digest == key))
    db.commit()
    return row if result.rowcount == 1 else None


def _google_identity(code: str, flow: GoogleFlow) -> Identity:
    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={"code": code, "client_id": config.GOOGLE_CLIENT_ID,
              "client_secret": config.GOOGLE_CLIENT_SECRET,
              "redirect_uri": config.GOOGLE_REDIRECT_URI,
              "grant_type": "authorization_code", "code_verifier": flow.verifier},
        timeout=15, allow_redirects=False,
    )
    response.raise_for_status()
    claims = verify_oauth2_token(
        response.json()["id_token"], GoogleRequest(), audience=config.GOOGLE_CLIENT_ID,
    )
    if claims.get("nonce") != flow.nonce or claims.get("email_verified") is not True:
        raise ValueError("Unverified identity")
    return Identity.model_validate(claims)


def _back(**params):
    target = config.GOOGLE_FRONTEND_ORIGIN + "/api/auth/google/finish?" + urlencode(params)
    return RedirectResponse(target, status_code=303, headers=NO_STORE)


@google_router.get("/callback")
def callback(state: str = "", code: str = "", error: str = "", db: Session = Depends(get_db)):
    _settings()
    flow = _consume(db, "state", state) if state else None
    if not flow:
        return _back(error="expired")
    if error or not code:
        return _back(error="cancelled" if error == "access_denied" else "failed")
    try:
        identity = _google_identity(code, flow)
    except (requests.RequestException, GoogleAuthError, KeyError, ValueError, TypeError, ValidationError):
        return _back(error="failed")

    ticket = secrets.token_urlsafe(32)
    db.add(GoogleFlow(digest=_digest("ticket", ticket), expires=int(time.time()) + 90,
                      challenge=flow.challenge, subject=identity.sub, email=identity.email,
                      name=(identity.name or "").strip()[:100]))
    db.commit()
    return _back(code=ticket)


@google_router.post("/exchange", response_model=TokenResponse)
def exchange(body: Exchange, authorization: str | None = Header(None), db: Session = Depends(get_db)):
    _settings()
    identity = _consume(db, "ticket", body.code, _challenge(body.verifier))
    if not identity or not identity.subject:
        raise HTTPException(401, "Invalid or expired sign-in code.")

    # A bearer token is sent only after an explicit Link Google action.
    link_id = None
    if authorization is not None:
        scheme, _, token = authorization.partition(" ")
        claims = decode_access_token(token) if scheme.lower() == "bearer" else None
        if not claims or not str(claims.get("sub", "")).isdecimal():
            raise HTTPException(401, "Sign in again to link Google.")
        link_id = int(claims["sub"])
        if session_revoked(db, link_id, claims):
            raise HTTPException(401, "Sign in again to link Google.")

    linked = db.get(GoogleIdentity, identity.subject)
    if linked:
        user = db.get(User, linked.user_id)
        if link_id is not None and link_id != linked.user_id:
            raise HTTPException(409, "Google account already linked.")
    elif link_id is not None:
        user = db.get(User, link_id)
        if not user or user.email.casefold() != identity.email.casefold():
            raise HTTPException(409, "Use the Google account with your Vakalat email.")
    else:
        if db.query(User.id).filter(func.lower(User.email) == identity.email.lower()).first():
            raise HTTPException(409, "Sign in with your password to link Google.")
        # Existing schemas require a password hash. No usable password is assigned.
        user = User(email=identity.email, full_name=identity.name or identity.email.split("@")[0],
                    hashed_password=hash_password(secrets.token_urlsafe(32)))
        db.add(user)

    try:
        db.flush()
        if not user or not user.is_active:
            raise HTTPException(403, "Account unavailable.")
        if not linked:
            db.add(GoogleIdentity(subject=identity.subject, user_id=user.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account already exists or is linked.") from None
    return TokenResponse(access_token=create_access_token(str(user.id)), user=UserResponse.model_validate(user))
