"""
Vakalat AI — Audio API Endpoints
==================================
Handles Speech-to-Text (STT via OpenAI Whisper) and
Text-to-Speech (TTS via Microsoft Edge-TTS) requests.

Endpoints:
    POST /api/v1/audio/transcribe   ← voice (.m4a, .wav, .mp3) → text + language
    POST /api/v1/audio/synthesize   ← text → MP3 audio stream (JSON or Form body)
    GET  /api/v1/audio/synthesize   ← text query → MP3 audio stream (for direct audio player streaming)
    GET  /api/v1/audio/voices       ← list available voice configurations
"""

import io
import logging
from typing import Optional
from starlette.concurrency import run_in_threadpool
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response, StreamingResponse

from ...models.offense import SynthesizeRequest, TranscribeResponse
from ...services.stt_service import get_stt_service
from ...services.tts_service import get_tts_service

logger = logging.getLogger(__name__)

audio_router = APIRouter()

# Max allowed audio upload size (25 MB)
MAX_AUDIO_SIZE_BYTES = 25 * 1024 * 1024

SUPPORTED_AUDIO_EXTENSIONS = {
    ".m4a", ".aac", ".wav", ".mp3", ".ogg", ".webm", ".flac", ".wma"
}


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/v1/audio/transcribe
# ─────────────────────────────────────────────────────────────────────────────

@audio_router.post(
    "/transcribe",
    response_model=TranscribeResponse,
    status_code=status.HTTP_200_OK,
    summary="Transcribe Voice to Text",
    description=(
        "Accepts a voice recording (`.m4a`, `.aac`, `.wav`, `.mp3`, `.ogg`, `.webm`) "
        "and returns transcribed text and detected language ('en' or 'hi') using OpenAI Whisper."
    ),
)
async def transcribe_audio(
    file: UploadFile = File(
        ...,
        description="Audio file recording from mobile or browser.",
    ),
) -> TranscribeResponse:
    """
    Speech-to-Text using OpenAI Whisper (base model).
    Runs fully local and offline after model download.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No file uploaded or filename is missing.",
        )

    # Determine suffix for ffmpeg decoder hint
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
        logger.error(f"Failed to read uploaded audio file: {e}")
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
            detail=f"Audio file exceeds maximum size limit of {MAX_AUDIO_SIZE_BYTES // (1024 * 1024)}MB.",
        )

    try:
        stt = get_stt_service()
        result = await run_in_threadpool(stt.transcribe, audio_bytes=audio_bytes, suffix=suffix)

        if not result.text.strip():
            logger.warning("Whisper transcribed empty speech from audio.")

        return TranscribeResponse(
            text=result.text,
            detected_language=result.detected_language,
        )

    except RuntimeError as e:
        logger.error(f"Whisper transcription failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Transcription processing error: {str(e)}",
        )
    except Exception as e:
        logger.error(f"Unexpected error in audio transcription: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unexpected error during transcription: {str(e)}",
        )


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/v1/audio/synthesize
# ─────────────────────────────────────────────────────────────────────────────

@audio_router.post(
    "/synthesize",
    status_code=status.HTTP_200_OK,
    summary="Synthesize Text to Speech (POST)",
    description=(
        "Converts text into natural-sounding Indian English (`en-IN-NeerjaNeural`) or "
        "Hindi (`hi-IN-SwaraNeural`) speech using Microsoft Edge-TTS.\n\n"
        "Returns raw MP3 audio bytes streamable directly by mobile or web players."
    ),
    responses={
        200: {
            "content": {"audio/mpeg": {}},
            "description": "Streamable MP3 audio bytes.",
        }
    },
)
async def synthesize_speech_post(
    request: SynthesizeRequest,
):
    """
    Accepts text as JSON body, synthesizes speech via Edge-TTS,
    and returns streamable MP3 bytes.
    """
    if not request.text or not request.text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Field 'text' must not be empty.",
        )

    try:
        tts = get_tts_service()
        mp3_bytes = await tts.synthesize(text=request.text.strip(), language=request.language or "en")

        return Response(
            content=mp3_bytes,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": 'inline; filename="legal_explanation.mp3"',
                "Content-Length": str(len(mp3_bytes)),
            },
        )

    except RuntimeError as e:
        logger.error(f"TTS synthesis runtime error: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Speech synthesis service error: {str(e)}",
        )
    except Exception as e:
        logger.error(f"Unexpected error in TTS synthesis: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Speech synthesis failed: {str(e)}",
        )


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/v1/audio/synthesize
# ─────────────────────────────────────────────────────────────────────────────

@audio_router.get(
    "/synthesize",
    status_code=status.HTTP_200_OK,
    summary="Synthesize Text to Speech (GET stream)",
    description=(
        "Direct GET endpoint for audio playback. Accepts text and language query parameters, "
        "enabling direct use inside `<audio src='...'>` or Flutter `AudioPlayer.play(url)`."
    ),
    responses={
        200: {
            "content": {"audio/mpeg": {}},
            "description": "Streamable MP3 audio bytes.",
        }
    },
)
async def synthesize_speech_get(
    text: str = Query(..., min_length=1, max_length=5000, description="Text to convert to speech"),
    language: str = Query("en", pattern="^(en|hi|hinglish)$", description="Language code: 'en', 'hi', or 'hinglish'"),
):
    """
    Stream audio directly from query parameters.
    """
    try:
        tts = get_tts_service()
        mp3_bytes = await tts.synthesize(text=text.strip(), language=language)

        return Response(
            content=mp3_bytes,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": 'inline; filename="legal_explanation.mp3"',
                "Content-Length": str(len(mp3_bytes)),
            },
        )
    except RuntimeError as e:
        logger.error(f"TTS synthesis error: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Speech synthesis service error: {str(e)}",
        )
    except Exception as e:
        logger.error(f"Unexpected error in TTS GET: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Speech synthesis failed: {str(e)}",
        )


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/v1/audio/voices
# ─────────────────────────────────────────────────────────────────────────────

@audio_router.get(
    "/voices",
    status_code=status.HTTP_200_OK,
    summary="List Supported Voices",
    description="Returns available language mappings and corresponding neural voices.",
)
async def list_voices():
    """
    Returns available TTS voice mappings.
    """
    return {
        "voices": get_tts_service().list_available_voices(),
        "default_language": "en",
    }
