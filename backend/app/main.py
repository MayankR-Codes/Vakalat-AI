"""
Vakalat AI — FastAPI Application Entry Point
=============================================
Bootstraps the FastAPI app with:
  - OpenAPI documentation metadata
  - CORS middleware (Flutter mobile app support)
  - Startup event (pre-warms ChromaDB + Gemini chain)
  - Shutdown event (graceful cleanup)
  - Health check endpoint
  - API v1 router

Run with:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.v1.router import api_router
from .chains.offense_chains import get_offense_chain
from .config import AUTO_INGEST_ON_EMPTY, FREE_TESTING_MODE, GEMINI_MODEL
from .db.database import init_db
from .models.offense import HealthResponse

# ─────────────────────────────────────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("vakalat_ai")


# ─────────────────────────────────────────────────────────────────────────────
# LIFESPAN — Startup & Shutdown Events
# Using the modern lifespan context manager (replaces @app.on_event)
# ─────────────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Runs once at startup before any requests are handled.
    Pre-warms the OffenseChain so the first API request isn't slow.

    Everything before `yield` runs at startup.
    Everything after `yield` runs at shutdown.
    """
    # ── STARTUP ──────────────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("  Vakalat AI Backend — Starting Up")
    logger.info("=" * 60)

    try:
        logger.info("Initializing database tables...")
        init_db()
        logger.info("Pre-warming OffenseChain (ChromaDB + Gemini)...")
        chain = get_offense_chain()                  # Initialises singleton
        stats = chain.vector_service.get_collection_stats()
        doc_count = stats.get("document_count", 0)

        if doc_count == 0:
            if AUTO_INGEST_ON_EMPTY:
                logger.warning(
                    "ChromaDB collection is empty — auto-ingesting Acts from data/Acts/..."
                )
                from ..scripts.ingest_pdfs import run_ingestion

                run_ingestion(
                    reset=False,
                    save_chunks=False,
                    vector_service=chain.vector_service,
                )
                doc_count = chain.vector_service.get_collection_stats().get("document_count", 0)
                logger.info(f"Auto-ingestion complete — {doc_count:,} legal chunks loaded.")
            else:
                logger.warning(
                    "ChromaDB collection is EMPTY. "
                    "Run `python backend/scripts/ingest_pdfs.py` to index the Acts."
                )
        else:
            logger.info(f"ChromaDB ready — {doc_count:,} legal chunks loaded.")

        logger.info(f"Gemini model configured: {GEMINI_MODEL}")
        logger.info(f"Free testing mode: {FREE_TESTING_MODE}")
        logger.info("Vakalat AI is READY to serve requests.")

    except Exception as e:
        logger.error(f"Startup failed: {e}")
        raise

    logger.info("=" * 60)

    yield  # Application runs here — handling requests

    # ── SHUTDOWN ─────────────────────────────────────────────────────────────
    logger.info("Vakalat AI Backend — Shutting down gracefully.")


# ─────────────────────────────────────────────────────────────────────────────
# FASTAPI APP INSTANCE
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Vakalat AI",
    description=(
        "**Vakalat AI** — Legal Intelligence for Every Indian Citizen.\n\n"
        "Submit a plain-language description of an incident and receive a "
        "structured legal analysis identifying the applicable Indian Act, "
        "specific sections, punishments, and actionable next steps.\n\n"
        f"Powered by **Google Gemini (`{GEMINI_MODEL}`)** and a RAG pipeline over "
        "**26 Indian Acts** indexed in ChromaDB.\n\n"
        "> ⚠️ For educational purposes only. Not a substitute for legal advice."
    ),
    version="1.0.0",
    contact={
        "name": "Vakalat AI",
    },
    license_info={
        "name": "Private & Proprietary",
    },
    openapi_tags=[
        {
            "name": "Health",
            "description": "Server health and status check.",
        },
        {
            "name": "Offense",
            "description": (
                "Identify Indian law offenses from a citizen's plain-language "
                "incident description. Supports text and voice input."
            ),
        },
        {
            "name": "Audio",
            "description": (
                "Speech-to-Text (Whisper) and Text-to-Speech (Edge-TTS) "
                "endpoints for voice-based interaction."
            ),
        },
    ],
    lifespan=lifespan,
    docs_url="/docs",       # Swagger UI
    redoc_url="/redoc",     # ReDoc UI
)


# ─────────────────────────────────────────────────────────────────────────────
# CORS MIDDLEWARE
# Allows the Flutter app (running on emulator or real device) to call this API.
# ─────────────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    # Allow all origins in development.
    # In production, replace "*" with your Flutter app's domain.
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────────────────────────────────────
# INCLUDE API ROUTER
# All /api/v1/... endpoints are registered here.
# ─────────────────────────────────────────────────────────────────────────────

app.include_router(api_router, prefix="/api/v1")


# ─────────────────────────────────────────────────────────────────────────────
# HEALTH CHECK
# ─────────────────────────────────────────────────────────────────────────────

@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Health Check",
    description="Returns the current health status of the Vakalat AI backend.",
)
async def health_check() -> HealthResponse:
    """
    Quick health check endpoint.
    Used by Flutter to verify the server is reachable before sending requests.
    Also useful for uptime monitoring in production.
    """
    return HealthResponse(
        status="healthy",
        service="Vakalat AI Backend",
        version="1.0.0",
    )


# ─────────────────────────────────────────────────────────────────────────────
# ROOT REDIRECT
# ─────────────────────────────────────────────────────────────────────────────

@app.get(
    "/",
    include_in_schema=False,   # Hide from Swagger docs
)
async def root():
    """
    Friendly root response directing Flutter/API developers to endpoints & docs.
    """
    return {
        "service": "Vakalat AI Backend",
        "version": "2.0.0",
        "status": "running",
        "free_testing_mode": FREE_TESTING_MODE,
        "docs": "/docs",
        "openapi": "/openapi.json",
        "health": "/health",
        "api": "/api/v1",
    }