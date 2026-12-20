"""
Vakalat AI — Offense API Endpoints
====================================
Handles all offense identification requests (text and voice).

Endpoints:
    POST /api/v1/offense/identify        ← text input (RAG pipeline)
    POST /api/v1/offense/identify-voice  ← voice input (STT → RAG → TTS URL)
"""

import logging
from typing import Optional
from urllib.parse import quote
from starlette.concurrency import run_in_threadpool
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status

from ...models.offense import OffenseIdentifyRequest, OffenseIdentifyResponse
from ...chains.offense_chains import get_offense_chain
from ...services.law_mapper import lookup_law_mapping
from ...services.stt_service import get_stt_service

SUPPORTED_LANGS = ("en", "hi", "hinglish")

from sqlalchemy.orm import Session
from ...db.database import get_db
from ...api.deps import get_optional_user, get_current_user
from ...models.user import User
from ...models.history import HistoryItem, OffenseTurn, list_turns, save_turn
from ...services.answer_cache import answer_cache

logger = logging.getLogger(__name__)

offense_router = APIRouter()

MAX_AUDIO_SIZE_BYTES = 25 * 1024 * 1024
SUPPORTED_AUDIO_EXTENSIONS = {
    ".m4a", ".aac", ".wav", ".mp3", ".ogg", ".webm", ".flac", ".wma"
}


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
    response: Response,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> OffenseIdentifyResponse:
    """
    Main offense identification endpoint.
    Runs the full RAG pipeline: ChromaDB → Gemini → structured JSON.
    """
    try:
        language = request.language or "en"
        key = (
            ("offense", current_user.id, request.query.strip(), language, request.filter_act)
            if current_user else None
        )
        result, cache_status = await answer_cache.resolve(
            key, lambda: get_offense_chain().identify(
                query=request.query, language=language, filter_act=request.filter_act,
            ),
        )
        if current_user:
            save_turn(db, OffenseTurn, current_user.id, request.query, language, "text", result)
        response.headers["X-Cache"] = cache_status
        response.headers["Cache-Control"] = "private, no-store"
        return result

    except RuntimeError as e:
        # Gemini API call failed
        logger.error(f"AI service error during offense identification: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"AI service error: {str(e)}",
        )
    except ValueError as e:
        # JSON parsing failed
        logger.error(f"Response parsing error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Response parsing error: {str(e)}",
        )
    except Exception as e:
        logger.error(f"Unexpected error during offense identification: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unexpected error: {str(e)}",
        )


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/v1/offense/identify-voice
# ─────────────────────────────────────────────────────────────────────────────

@offense_router.post(
    "/identify-voice",
    response_model=OffenseIdentifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Identify Offense from Voice",
    description=(
        "Accepts a voice recording (`.m4a`, `.aac`, `.wav`, `.mp3`), transcribes it "
        "using Whisper, executes the RAG legal pipeline, and returns the legal analysis "
        "with an audio playback URL for the spoken explanation."
    ),
)
async def identify_offense_voice(
    file: UploadFile = File(
        ...,
        description="Audio voice recording (.m4a from Flutter, .wav, .mp3, etc.)",
    ),
    language: Optional[str] = Form(
        default=None,
        description="Preferred language ('en' or 'hi'). If omitted, language is auto-detected.",
    ),
    filter_act: Optional[str] = Form(
        default=None,
        description="Optional filter for specific Indian Act (e.g. 'BNS', 'POCSO', 'IT Act').",
    ),
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> OffenseIdentifyResponse:
    """
    Voice-based offense identification:
    STT (Whisper) → RAG chain (ChromaDB + Gemini) → TTS audio URL.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No audio file uploaded or filename is missing.",
        )

    # Determine file extension for ffmpeg
    filename_lower = file.filename.lower()
    suffix = ".m4a"
    for ext in SUPPORTED_AUDIO_EXTENSIONS:
        if filename_lower.endswith(ext):
            suffix = ext
            break
    else:
        raise HTTPException(status_code=415, detail="Unsupported audio file extension.")

    try:
        audio_bytes = await file.read()
    except Exception as e:
        logger.error(f"Failed to read uploaded audio bytes: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to read audio file: {str(e)}",
        )

    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file is empty (0 bytes).",
        )

    if len(audio_bytes) > MAX_AUDIO_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Audio file exceeds {MAX_AUDIO_SIZE_BYTES // (1024 * 1024)}MB size limit.",
        )

    # 1. Speech-to-Text via Whisper
    try:
        stt = get_stt_service()
        transcription = await run_in_threadpool(stt.transcribe, audio_bytes=audio_bytes, suffix=suffix)
    except Exception as e:
        logger.error(f"Voice transcription failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Voice transcription failed: {str(e)}",
        )

    query_text = transcription.text.strip()
    if not query_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No intelligible speech could be detected in the recording. Please speak clearly and try again.",
        )

    # Choose language: explicit user param > detected from speech > "en"
    if language in SUPPORTED_LANGS:
        chosen_lang = language
    else:
        chosen_lang = transcription.detected_language if transcription.detected_language in SUPPORTED_LANGS else "en"

    logger.info(
        f"Transcribed voice input | lang={chosen_lang} | "
        f"text='{query_text[:60]}...'"
    )

    # 2. Run RAG Legal Pipeline (using English translation for ChromaDB search when spoken in Hindi)
    try:
        chain = get_offense_chain()
        result = await chain.identify(
            query=query_text,
            language=chosen_lang,
            filter_act=filter_act,
            search_query=transcription.english_text,
        )
    except RuntimeError as e:
        logger.error(f"AI service error during voice analysis: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"AI service error: {str(e)}",
        )
    except ValueError as e:
        logger.error(f"JSON parsing error during voice analysis: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Response parsing error: {str(e)}",
        )
    except Exception as e:
        logger.error(f"Unexpected error in voice offense pipeline: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unexpected error: {str(e)}",
        )

    # 3. Attach streamable TTS audio URL for the citizen-friendly response
    # Frame the user's question suitably before giving the legal response
    framed_question = query_text.rstrip(".?!।")
    if chosen_lang == "hi":
        spoken_summary = (
            f"आपके सवाल के अनुसार: {framed_question}। "
            f"भारतीय कानून के तहत पहचाना गया अपराध है: {result.primary_offense}, "
            f"{result.primary_act} के अंतर्गत। "
            f"{result.plain_explanation} "
            f"सुझाव: {result.recommended_action}"
        )
    elif chosen_lang == "hinglish":
        spoken_summary = f"{result.primary_offense}. {result.plain_explanation} {result.recommended_action}"
    else:
        spoken_summary = (
            f"Regarding your query: {framed_question}. "
            f"Based on Indian law, the offense identified is {result.primary_offense} "
            f"under {result.primary_act}. "
            f"{result.plain_explanation} "
            f"Recommended Action: {result.recommended_action}"
        )
    safe_text = quote(spoken_summary[:1000])
    result.audio_url = f"/api/v1/audio/synthesize?text={safe_text}&language={chosen_lang}"

    if current_user:
        save_turn(db, OffenseTurn, current_user.id, query_text, chosen_lang, "voice", result)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/v1/offense/law-map  [Old Law ↔ New Law Mapper]
# ─────────────────────────────────────────────────────────────────────────────

@offense_router.get(
    "/law-map",
    status_code=status.HTTP_200_OK,
    summary="Old Law ↔ New Law Mapper (IPC/CrPC/IEA ↔ BNS/BNSS/BNSA)",
)
def map_old_new_law(
    query: Optional[str] = Query(default=None, description="e.g. 'IPC 420', 'BNS 304', 'CrPC 154', 'IEA 65B'"),
    act: Optional[str] = Query(default=None, description="Act abbreviation: IPC, BNS, CrPC, BNSS, IEA, BNSA"),
    section: Optional[str] = Query(default=None, description="Section number, e.g. '420' or '318'"),
):
    """Converts between IPC/CrPC/IEA sections and BNS/BNSS/BNSA sections."""
    matches = lookup_law_mapping(act=act, section=section, query=query)
    return {"query": query or f"{act or ''} {section or ''}".strip(), "count": len(matches), "mappings": matches}


@offense_router.get("/history", response_model=list[HistoryItem])
def get_offense_history(
    limit: int = Query(20, ge=1, le=100),
    before_id: int | None = Query(None, ge=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_turns(db, OffenseTurn, current_user.id, limit, before_id)
