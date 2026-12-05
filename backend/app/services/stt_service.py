"""
Vakalat AI — Speech-to-Text Service (Gemini Audio + Whisper Fallback)
======================================================================
Converts voice recordings (English, Hindi, Hinglish) to text.
Primary: Gemini multimodal audio (accurate Hindi Devanagari + English translation for RAG).
Fallback: OpenAI Whisper ('base') when offline or if Gemini is unavailable.

Supported input formats:
    .m4a, .aac, .wav, .mp3, .ogg, .webm, .flac
"""

import base64
import json
import logging
import os
import re
import tempfile
from dataclasses import dataclass
from typing import Optional

from ..config import GEMINI_MODEL, GOOGLE_API_KEY

logger = logging.getLogger(__name__)

WHISPER_MODEL_SIZE = "base"

LANGUAGE_MAP = {
    "english":  "en",
    "hindi":    "hi",
    "hinglish": "hinglish",
    "en":       "en",
    "hi":       "hi",
}

AUDIO_MIME_TYPES = {
    ".mp3":  "audio/mp3",
    ".wav":  "audio/wav",
    ".m4a":  "audio/mp4",
    ".aac":  "audio/aac",
    ".ogg":  "audio/ogg",
    ".webm": "audio/webm",
    ".flac": "audio/flac",
}


@dataclass
class TranscriptionResult:
    """
    Result returned by STTService after transcribing audio.
    """
    text: str                               # Transcribed text in spoken language
    detected_language: str                  # "en" or "hi"
    raw_language: str                       # Raw language string
    english_text: Optional[str] = None      # English translation (for ChromaDB search)


class STTService:
    """
    Speech-to-Text service using Gemini multimodal audio with local Whisper fallback.
    """

    def __init__(self, model_size: str = WHISPER_MODEL_SIZE):
        self.model_size = model_size
        self._model = None
        self._gemini_llm = None

    def _get_gemini_llm(self):
        if self._gemini_llm is None and GOOGLE_API_KEY:
            from langchain_google_genai import ChatGoogleGenerativeAI
            self._gemini_llm = ChatGoogleGenerativeAI(
                model=GEMINI_MODEL,
                google_api_key=GOOGLE_API_KEY,
                temperature=0.0,
            )
        return self._gemini_llm

    def _load_whisper_model(self):
        if self._model is None:
            try:
                import whisper
                logger.info(f"Loading Whisper '{self.model_size}' model...")
                self._model = whisper.load_model(self.model_size)
                logger.info(f"Whisper '{self.model_size}' model loaded successfully.")
            except ImportError:
                raise RuntimeError("openai-whisper is not installed. Run: pip install openai-whisper")
            except Exception as e:
                raise RuntimeError(f"Failed to load Whisper model: {e}") from e
        return self._model

    def _normalise_language(self, raw: Optional[str]) -> str:
        if not raw:
            return "en"
        return LANGUAGE_MAP.get(raw.lower().strip(), "en")

    def _transcribe_with_gemini(self, audio_bytes: bytes, suffix: str) -> Optional[TranscriptionResult]:
        llm = self._get_gemini_llm()
        if not llm:
            return None

        mime_type = AUDIO_MIME_TYPES.get(suffix.lower(), "audio/mp4")
        b64_data = base64.b64encode(audio_bytes).decode("utf-8")

        from langchain_core.messages import HumanMessage
        prompt = (
            "Listen carefully to this audio recording (which may be in English, Hindi, or Hinglish, "
            "possibly mentioning Indian laws or describing a crime). "
            "Transcribe it accurately in its spoken language (Devanagari for Hindi, "
            "Roman script for Hinglish, English for English). "
            "Also provide an accurate English translation in `english_text`. "
            "Respond ONLY with raw JSON (no markdown fences): "
            '{"text": "...", "english_text": "...", "language": "en|hi|hinglish"}'
        )

        msg = HumanMessage(
            content=[
                {"type": "text", "text": prompt},
                {"type": "media", "mime_type": mime_type, "data": b64_data},
            ]
        )

        try:
            resp = llm.invoke([msg])
            raw = resp.content
            if isinstance(raw, list):
                raw = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in raw)
            cleaned = re.sub(r"^```(?:json)?\s*", "", raw.strip())
            cleaned = re.sub(r"\s*```$", "", cleaned)
            data = json.loads(cleaned)

            text = (data.get("text") or "").strip()
            eng = (data.get("english_text") or text).strip()
            lang = self._normalise_language(data.get("language", "en"))

            if not text:
                return None

            logger.info(f"Gemini STT done | lang={lang} | text='{text[:60]}'")
            return TranscriptionResult(
                text=text,
                detected_language=lang,
                raw_language=lang,
                english_text=eng,
            )
        except Exception as e:
            logger.warning(f"Gemini STT failed, falling back to Whisper: {e}")
            return None

    def transcribe(
        self,
        audio_bytes: bytes,
        suffix: str = ".m4a",
    ) -> TranscriptionResult:
        """
        Transcribes raw audio bytes to text (supports English and Hindi).
        Uses Gemini multimodal audio first for high Hindi accuracy, falling back to local Whisper.
        """
        if not audio_bytes:
            raise ValueError("audio_bytes is empty — cannot transcribe.")

        # 1. Try Gemini multimodal audio (handles Hindi Devanagari + Hinglish accurately)
        gemini_result = self._transcribe_with_gemini(audio_bytes, suffix)
        if gemini_result is not None:
            return gemini_result

        # 2. Fallback: Local Whisper
        model = self._load_whisper_model()
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name

            logger.info(f"Whisper transcribing audio | size={len(audio_bytes):,} bytes | format={suffix}")
            legal_prompt = (
                "Indian law, Section, BNS, Bharatiya Nyaya Sanhita, BNSS, IPC, "
                "IT Act, POCSO, FIR, offense, punishment, police complaint."
            )
            result = model.transcribe(
                tmp_path,
                fp16=False,
                language=None,
                initial_prompt=legal_prompt,
            )

            text = result.get("text", "").strip()
            raw_language = result.get("language", "en")
            norm_language = self._normalise_language(raw_language)

            english_text = text
            if norm_language != "en":
                try:
                    trans_res = model.transcribe(tmp_path, fp16=False, task="translate")
                    english_text = trans_res.get("text", "").strip() or text
                except Exception:
                    pass

            logger.info(f"Whisper done | lang={norm_language} | text='{text[:60]}'")
            return TranscriptionResult(
                text=text,
                detected_language=norm_language,
                raw_language=raw_language,
                english_text=english_text,
            )

        except Exception as e:
            logger.error(f"Whisper transcription failed: {e}")
            raise RuntimeError(f"Transcription failed: {e}") from e

        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def transcribe_file(self, file_path: str) -> TranscriptionResult:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Audio file not found: {file_path}")
        suffix = os.path.splitext(file_path)[1] or ".wav"
        with open(file_path, "rb") as f:
            audio_bytes = f.read()
        return self.transcribe(audio_bytes=audio_bytes, suffix=suffix)


_stt_instance: Optional[STTService] = None


def get_stt_service() -> STTService:
    global _stt_instance
    if _stt_instance is None:
        _stt_instance = STTService()
    return _stt_instance
