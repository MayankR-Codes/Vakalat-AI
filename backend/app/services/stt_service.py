"""
Vakalat AI — Speech-to-Text Service (Whisper)
===============================================
Converts voice recordings to text using OpenAI's Whisper model.
Runs fully offline after the first model download (~74MB for 'base').

Supported input formats (via ffmpeg):
    .m4a  — Flutter default recording format
    .aac  — Android native audio
    .wav  — Standard uncompressed audio
    .mp3  — Compressed audio
    .ogg  — Telegram-style audio
    .webm — Browser audio

Usage:
    stt = STTService()
    result = stt.transcribe(audio_bytes=raw_bytes, suffix=".m4a")
    print(result.text)             # "Someone snatched my phone"
    print(result.detected_language) # "en"
"""

import io
import logging
import os
import tempfile
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

WHISPER_MODEL_SIZE = "base"   # 74MB — good balance of speed and accuracy

# Language code mapping: Whisper returns full names, we normalise to short codes
LANGUAGE_MAP = {
    "english": "en",
    "hindi":   "hi",
    "en":      "en",
    "hi":      "hi",
}


# ─────────────────────────────────────────────────────────────────────────────
# RESULT DATACLASS
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class TranscriptionResult:
    """
    Result returned by STTService after transcribing audio.
    Maps directly to TranscribeResponse Pydantic model in models/offense.py.
    """
    text: str              # Transcribed text
    detected_language: str # Normalised language code: "en" or "hi"
    raw_language: str      # Raw language string from Whisper (e.g. "english")


# ─────────────────────────────────────────────────────────────────────────────
# STT SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class STTService:
    """
    Speech-to-Text service powered by OpenAI Whisper.

    The Whisper model is loaded once on first use and reused for all
    subsequent requests (singleton pattern via get_stt_service factory).

    Why Whisper?
        - Runs locally — no API key, no cost, no rate limits
        - Excellent at Indian English accents
        - Auto-detects Hindi vs English
        - Works with all audio formats via ffmpeg
    """

    def __init__(self, model_size: str = WHISPER_MODEL_SIZE):
        self.model_size = model_size
        self._model = None   # Loaded lazily on first transcription request

    def _load_model(self):
        """
        Loads the Whisper model into memory.
        Downloads it (~74MB) on first use, then caches it locally.
        Subsequent loads are instant from the local cache.
        """
        if self._model is None:
            try:
                import whisper
                logger.info(
                    f"Loading Whisper '{self.model_size}' model... "
                    f"(downloads ~74MB on first use)"
                )
                self._model = whisper.load_model(self.model_size)
                logger.info(f"Whisper '{self.model_size}' model loaded successfully.")
            except ImportError:
                raise RuntimeError(
                    "openai-whisper is not installed. "
                    "Run: pip install openai-whisper"
                )
            except Exception as e:
                raise RuntimeError(f"Failed to load Whisper model: {e}") from e

        return self._model

    def _normalise_language(self, raw: Optional[str]) -> str:
        """
        Converts Whisper's raw language output to a short code.
        Whisper returns full names like 'english', 'hindi'.
        We normalise to 'en', 'hi'.
        Defaults to 'en' for unrecognised languages.
        """
        if not raw:
            return "en"
        return LANGUAGE_MAP.get(raw.lower(), "en")

    def transcribe(
        self,
        audio_bytes: bytes,
        suffix: str = ".m4a",
    ) -> TranscriptionResult:
        """
        Transcribes raw audio bytes to text.

        Whisper requires a file path (not bytes), so we write
        the bytes to a temporary file, transcribe, then clean up.

        Args:
            audio_bytes : Raw audio bytes from the uploaded file.
            suffix      : File extension hint (e.g. '.m4a', '.wav').
                          Helps ffmpeg choose the right decoder.

        Returns:
            TranscriptionResult with text and detected language.

        Raises:
            RuntimeError: If Whisper model fails to load or transcribe.
            ValueError  : If audio_bytes is empty.
        """
        if not audio_bytes:
            raise ValueError("audio_bytes is empty — cannot transcribe.")

        model = self._load_model()

        # Write bytes to a temp file — Whisper needs a file path
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                delete=False,
                suffix=suffix,
            ) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name

            logger.info(
                f"Transcribing audio | size={len(audio_bytes):,} bytes | "
                f"format={suffix}"
            )

            # Run Whisper transcription with Indian legal context prompt
            # to avoid mishearing terms like "Section" as "sex".
            legal_prompt = (
                "Indian law, Section, BNS, Bharatiya Nyaya Sanhita, BNSS, IPC, "
                "IT Act, POCSO, FIR, offense, punishment, police complaint."
            )
            result = model.transcribe(
                tmp_path,
                fp16=False,        # fp16 causes issues on CPU — keep False
                language=None,     # Auto-detect language
                initial_prompt=legal_prompt,
            )

            text          = result.get("text", "").strip()
            raw_language  = result.get("language", "en")
            norm_language = self._normalise_language(raw_language)

            logger.info(
                f"Transcription done | lang={norm_language} | "
                f"text='{text[:60]}...'"
            )

            return TranscriptionResult(
                text=text,
                detected_language=norm_language,
                raw_language=raw_language,
            )

        except Exception as e:
            logger.error(f"Whisper transcription failed: {e}")
            raise RuntimeError(f"Transcription failed: {e}") from e

        finally:
            # Always clean up the temp file
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def transcribe_file(self, file_path: str) -> TranscriptionResult:
        """
        Convenience method — transcribes directly from a file path.
        Useful for testing with local audio files.

        Args:
            file_path: Absolute or relative path to an audio file.

        Returns:
            TranscriptionResult with text and detected language.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Audio file not found: {file_path}")

        suffix = os.path.splitext(file_path)[1] or ".wav"

        with open(file_path, "rb") as f:
            audio_bytes = f.read()

        return self.transcribe(audio_bytes=audio_bytes, suffix=suffix)


# ─────────────────────────────────────────────────────────────────────────────
# SINGLETON FACTORY
# ─────────────────────────────────────────────────────────────────────────────

_stt_instance: Optional[STTService] = None


def get_stt_service() -> STTService:
    """
    Returns a module-level singleton STTService instance.
    The Whisper model is loaded once and reused across all requests.

    Usage in API routers:
        stt = get_stt_service()
        result = stt.transcribe(audio_bytes=file_bytes, suffix=".m4a")
    """
    global _stt_instance
    if _stt_instance is None:
        _stt_instance = STTService()
    return _stt_instance