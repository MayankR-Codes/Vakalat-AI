"""
Vakalat AI — Audio API Endpoints
==================================
Handles Speech-to-Text and Text-to-Speech requests.

Endpoints:
    POST /api/v1/audio/transcribe   ← voice → text  (Whisper)
    POST /api/v1/audio/synthesize   ← text → MP3    (Edge-TTS)

Status: Stubs — to be fully implemented in Sprint 1.2
        after stt_service.py and tts_service.py are built.
"""

from fastapi import APIRouter, HTTPException, status

audio_router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/v1/audio/transcribe  [Sprint 1.2]
# ─────────────────────────────────────────────────────────────────────────────

@audio_router.post(
    "/transcribe",
    status_code=status.HTTP_200_OK,
    summary="Transcribe Voice to Text",
    description=(
        "Accepts a voice recording (`.m4a`, `.wav`, `.mp3`, `.ogg`) and "
        "returns the transcribed text using OpenAI Whisper.\n\n"
        "**Coming in Sprint 1.2.**"
    ),
)
async def transcribe_audio():
    """
    Speech-to-Text using Whisper.
    To be implemented in Sprint 1.2.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Audio transcription coming in Sprint 1.2 — STT service not built yet.",
    )


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/v1/audio/synthesize  [Sprint 1.2]
# ─────────────────────────────────────────────────────────────────────────────

@audio_router.post(
    "/synthesize",
    status_code=status.HTTP_200_OK,
    summary="Synthesize Text to Speech",
    description=(
        "Converts text to natural-sounding Indian English or Hindi speech "
        "using Microsoft Edge-TTS and returns a streamable MP3.\n\n"
        "**Coming in Sprint 1.2.**"
    ),
)
async def synthesize_speech():
    """
    Text-to-Speech using Edge-TTS.
    To be implemented in Sprint 1.2.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Speech synthesis coming in Sprint 1.2 — TTS service not built yet.",
    )