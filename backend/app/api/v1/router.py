"""
Vakalat AI — Central API Router (v1)
=====================================
This is the single point that collects ALL sub-routers and registers
them under the /api/v1 prefix defined in main.py.

URL structure that gets created:
    /api/v1/offense/identify           ← from offense.py
    /api/v1/offense/identify-voice     ← from offense.py
    /api/v1/audio/transcribe           ← from audio.py
    /api/v1/audio/synthesize           ← from audio.py

To add a new feature in the future (e.g. Phase 2 Law Tutor):
    1. Create  api/v1/tutor.py  with its own APIRouter
    2. Import it here and add:  api_router.include_router(tutor_router, ...)
    3. Done — main.py needs zero changes.
"""

from fastapi import APIRouter

from .offense import offense_router
from .audio import audio_router
from .auth import auth_router
from .tutor import tutor_router

# ─────────────────────────────────────────────────────────────────────────────
# ROOT API ROUTER
# All sub-routers plug into this one object.
# main.py registers THIS router with: app.include_router(api_router, prefix="/api/v1")
# ─────────────────────────────────────────────────────────────────────────────

api_router = APIRouter()

# Mount offense endpoints → /api/v1/offense/...
api_router.include_router(
    offense_router,
    prefix="/offense",
    tags=["Offense"],
)

# Mount audio endpoints → /api/v1/audio/...
api_router.include_router(
    audio_router,
    prefix="/audio",
    tags=["Audio"],
)

# Mount auth & subscription endpoints → /api/v1/auth/...
api_router.include_router(
    auth_router,
    prefix="/auth",
    tags=["Auth & Subscriptions"],
)

# Mount Phase 2 Law Tutor endpoints → /api/v1/tutor/...
api_router.include_router(
    tutor_router,
    prefix="/tutor",
    tags=["Law Tutor (Phase 2)"],
)