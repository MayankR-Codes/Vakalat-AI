"""
Vakalat AI — Audio Pipeline Test Suite
========================================
Tests the complete voice pipeline for Sprint 1.2:
  1. TTS Service (Edge-TTS English & Hindi synthesis)
  2. STT Service (Whisper audio transcription & language detection)
  3. API Endpoints:
     - POST /api/v1/audio/transcribe
     - POST /api/v1/audio/synthesize
     - GET  /api/v1/audio/synthesize
     - GET  /api/v1/audio/voices
     - POST /api/v1/offense/identify-voice (End-to-End Voice Offense Identification)

Run from project root:
    python backend/tests/test_audio_pipeline.py
"""

import asyncio
import io
import os
import sys
import time
from pathlib import Path

# Configure UTF-8 stdout for Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Ensure backend root is in sys.path
CURRENT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = CURRENT_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient
from app.main import app
from app.services.stt_service import get_stt_service, STTService
from app.services.tts_service import get_tts_service, TTSService

client = TestClient(app)

PASSED = 0
FAILED = 0


def log_test(name: str, passed: bool, detail: str = ""):
    global PASSED, FAILED
    status_str = "PASS" if passed else "FAIL"
    symbol = "✅" if passed else "❌"
    print(f"[{status_str}] {symbol} {name}")
    if detail:
        print(f"       └── {detail}")
    if passed:
        PASSED += 1
    else:
        FAILED += 1


# ─────────────────────────────────────────────────────────────────────────────
# 1. TTS SERVICE TESTS
# ─────────────────────────────────────────────────────────────────────────────

async def test_tts_english_synthesis():
    """Verify Edge-TTS synthesizes Indian English into valid MP3 bytes."""
    tts = get_tts_service()
    text = "Under Section 304 of BNS, snatching is a serious cognizable crime."
    mp3_bytes = await tts.synthesize(text=text, language="en")

    is_valid = len(mp3_bytes) > 1000
    # MP3 header validation: ID3 tag or sync word 0xFF
    has_mp3_header = mp3_bytes.startswith(b"ID3") or mp3_bytes.startswith(b"\xff\xfb") or mp3_bytes.startswith(b"\xff\xf3")
    log_test(
        "TTS: Synthesize Indian English MP3",
        is_valid and has_mp3_header,
        f"Generated {len(mp3_bytes):,} bytes | Valid MP3 header: {has_mp3_header}"
    )
    return mp3_bytes


async def test_tts_hindi_synthesis():
    """Verify Edge-TTS synthesizes Hindi speech into valid MP3 bytes."""
    tts = get_tts_service()
    text = "भारतीय न्याय संहिता की धारा 304 के तहत फोन छीनना एक अपराध है।"
    mp3_bytes = await tts.synthesize(text=text, language="hi")

    is_valid = len(mp3_bytes) > 1000
    log_test(
        "TTS: Synthesize Hindi MP3",
        is_valid,
        f"Generated {len(mp3_bytes):,} bytes for Hindi speech"
    )
    return mp3_bytes


async def test_tts_convenience_explanation():
    """Verify TTS synthesize_explanation generates spoken legal summary."""
    tts = get_tts_service()
    mp3_bytes = await tts.synthesize_explanation(
        primary_offense="Snatching",
        plain_explanation="Someone seized your mobile phone using force.",
        recommended_action="Report immediately to local police station.",
        language="en"
    )
    is_valid = len(mp3_bytes) > 2000
    log_test(
        "TTS: Synthesize Complete Legal Summary",
        is_valid,
        f"Summary audio generated: {len(mp3_bytes):,} bytes"
    )


# ─────────────────────────────────────────────────────────────────────────────
# 2. STT SERVICE TESTS
# ─────────────────────────────────────────────────────────────────────────────

def test_stt_english_transcription(sample_mp3: bytes):
    """Verify Whisper transcribes English audio correctly."""
    stt = get_stt_service()
    result = stt.transcribe(audio_bytes=sample_mp3, suffix=".mp3")

    has_text = len(result.text.strip()) > 0
    is_english = result.detected_language == "en"
    contains_keywords = any(kw in result.text.lower() for kw in ["snatching", "bns", "section", "crime"])

    log_test(
        "STT: Whisper English Transcription",
        has_text and is_english and contains_keywords,
        f"Detected Lang: '{result.detected_language}' | Text: '{result.text}'"
    )


def test_stt_hindi_detection(hindi_mp3: bytes):
    """Verify Whisper auto-detects Hindi language from voice recording."""
    stt = get_stt_service()
    result = stt.transcribe(audio_bytes=hindi_mp3, suffix=".mp3")

    is_hindi = result.detected_language == "hi"
    log_test(
        "STT: Whisper Hindi Detection",
        is_hindi,
        f"Detected Lang: '{result.detected_language}'"
    )


# ─────────────────────────────────────────────────────────────────────────────
# 3. FASTAPI AUDIO API ENDPOINTS TESTS
# ─────────────────────────────────────────────────────────────────────────────

def test_api_voices():
    """Verify GET /api/v1/audio/voices returns supported voices."""
    resp = client.get("/api/v1/audio/voices")
    data = resp.json()
    is_ok = resp.status_code == 200 and "voices" in data and "en" in data["voices"]
    log_test(
        "API: GET /api/v1/audio/voices",
        is_ok,
        f"Status: {resp.status_code} | Default Lang: {data.get('default_language')}"
    )


def test_api_synthesize_post():
    """Verify POST /api/v1/audio/synthesize returns streamable MP3."""
    resp = client.post(
        "/api/v1/audio/synthesize",
        json={
            "text": "Your offense is identified under BNS Section 304.",
            "language": "en"
        }
    )
    is_ok = resp.status_code == 200 and resp.headers.get("content-type") == "audio/mpeg" and len(resp.content) > 1000
    log_test(
        "API: POST /api/v1/audio/synthesize (JSON)",
        is_ok,
        f"Status: {resp.status_code} | Audio Size: {len(resp.content):,} bytes"
    )


def test_api_synthesize_get():
    """Verify GET /api/v1/audio/synthesize supports query-param audio playback."""
    resp = client.get(
        "/api/v1/audio/synthesize",
        params={
            "text": "Cyber identity theft under IT Act Section 66C.",
            "language": "en"
        }
    )
    is_ok = resp.status_code == 200 and resp.headers.get("content-type") == "audio/mpeg" and len(resp.content) > 1000
    log_test(
        "API: GET /api/v1/audio/synthesize (Direct Audio Stream)",
        is_ok,
        f"Status: {resp.status_code} | Audio Size: {len(resp.content):,} bytes"
    )


def test_api_transcribe_upload(sample_audio: bytes):
    """Verify POST /api/v1/audio/transcribe accepts uploaded audio file."""
    files = {
        "file": ("recording.mp3", io.BytesIO(sample_audio), "audio/mpeg")
    }
    resp = client.post("/api/v1/audio/transcribe", files=files)
    is_ok = resp.status_code == 200
    data = resp.json() if is_ok else {}
    has_text = bool(data.get("text"))
    log_test(
        "API: POST /api/v1/audio/transcribe (File Upload)",
        is_ok and has_text,
        f"Status: {resp.status_code} | Transcribed: '{data.get('text', '')[:50]}...'"
    )


def test_api_identify_voice_e2e(sample_audio: bytes):
    """Verify POST /api/v1/offense/identify-voice runs full STT → RAG → TTS flow."""
    files = {
        "file": ("incident.mp3", io.BytesIO(sample_audio), "audio/mpeg")
    }
    data_form = {
        "language": "en"
    }
    resp = client.post("/api/v1/offense/identify-voice", files=files, data=data_form)
    is_ok = resp.status_code == 200
    data = resp.json() if is_ok else {}

    has_offense = bool(data.get("primary_offense"))
    has_act = bool(data.get("primary_act"))
    has_audio_url = bool(data.get("audio_url")) and data.get("audio_url", "").startswith("/api/v1/audio/synthesize")

    log_test(
        "API: POST /api/v1/offense/identify-voice (Full End-to-End Pipeline)",
        is_ok and has_offense and has_act and has_audio_url,
        f"Status: {resp.status_code} | Offense: '{data.get('primary_offense')}' | Act: '{data.get('primary_act')}' | Audio URL: '{data.get('audio_url', '')[:45]}...'"
    )


# ─────────────────────────────────────────────────────────────────────────────
# MAIN TEST RUNNER
# ─────────────────────────────────────────────────────────────────────────────

async def run_all_tests():
    print("=" * 75)
    print("  VAKALAT AI — AUDIO PIPELINE TEST SUITE (PHASE 1.2)")
    print("=" * 75)
    start_time = time.time()

    print("\n--- 1. Testing Text-to-Speech (Edge-TTS) Service ---")
    en_audio = await test_tts_english_synthesis()
    hi_audio = await test_tts_hindi_synthesis()
    await test_tts_convenience_explanation()

    print("\n--- 2. Testing Speech-to-Text (Whisper) Service ---")
    test_stt_english_transcription(en_audio)
    test_stt_hindi_detection(hi_audio)

    print("\n--- 3. Testing Audio API Endpoints (FastAPI) ---")
    test_api_voices()
    test_api_synthesize_post()
    test_api_synthesize_get()
    test_api_transcribe_upload(en_audio)

    print("\n--- 4. Testing End-to-End Voice Offense Pipeline ---")
    test_api_identify_voice_e2e(en_audio)

    elapsed = time.time() - start_time
    print("\n" + "=" * 75)
    print(f"  TEST RESULTS: {PASSED} PASSED | {FAILED} FAILED | Time: {elapsed:.2f}s")
    print("=" * 75)

    if FAILED > 0:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_all_tests())
