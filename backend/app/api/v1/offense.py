"""
Vakalat AI — Offense API Endpoints
====================================
Handles all offense identification requests.

Endpoints:
    POST /api/v1/offense/identify        ← text input
    POST /api/v1/offense/identify-voice  ← voice input (Sprint 1.2)
"""

from fastapi import APIRouter, HTTPException, status

from ...models.offense import OffenseIdentifyRequest, OffenseIdentifyResponse
from ...chains.offense_chains import get_offense_chain

offense_router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/v1/offense/identify
# ─────────────────────────────────────────────────────────────────────────────

@offense_router.post(
    "/identify",
    response_model=OffenseIdentifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Identify Offense from Text",
    description=(
        "Accepts a plain-language description of an incident and returns a "
        "full legal analysis — offense name, applicable Act, specific sections, "
        "punishments, plain explanation, and recommended action.\n\n"
        "Powered by ChromaDB retrieval over 26 Indian Acts + Gemini 3.6 Flash."
    ),
)
async def identify_offense(
    request: OffenseIdentifyRequest,
) -> OffenseIdentifyResponse:
    """
    Main offense identification endpoint.
    Runs the full RAG pipeline: ChromaDB → Gemini → structured JSON.
    """
    try:
        chain = get_offense_chain()
        result = await chain.identify(
            query=request.query,
            language=request.language or "en",
            filter_act=request.filter_act,
        )
        return result

    except RuntimeError as e:
        # Gemini API call failed
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"AI service error: {str(e)}",
        )
    except ValueError as e:
        # JSON parsing failed
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Response parsing error: {str(e)}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unexpected error: {str(e)}",
        )


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/v1/offense/identify-voice  [Sprint 1.2 — Audio Pipeline]
# ─────────────────────────────────────────────────────────────────────────────

@offense_router.post(
    "/identify-voice",
    response_model=OffenseIdentifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Identify Offense from Voice",
    description=(
        "Accepts a voice recording (`.m4a`, `.wav`, `.mp3`), transcribes it "
        "using Whisper, runs the RAG pipeline, and returns a legal analysis "
        "with an audio URL for the spoken response.\n\n"
        "**Coming in Sprint 1.2** after the audio pipeline is built."
    ),
)
async def identify_offense_voice():
    """
    Voice-based offense identification.
    STT (Whisper) → RAG chain → TTS (Edge-TTS) → JSON + MP3 URL.
    To be implemented in Sprint 1.2.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Voice endpoint coming in Sprint 1.2 — audio pipeline not built yet.",
    )