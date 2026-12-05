"""
Vakalat AI — Text-to-Speech Service (Edge-TTS)
================================================
Converts legal explanation text to natural-sounding Indian speech
using Microsoft Edge-TTS (free, no API key required).

Voices used:
    English → en-IN-NeerjaNeural  (Indian English, female, clear)
    Hindi   → hi-IN-SwaraNeural   (Hindi, female, natural)

Output:
    Raw MP3 bytes — Flutter plays directly using audioplayers package.
    No file saved on server (streamed in memory).

Usage:
    tts = TTSService()
    mp3_bytes = await tts.synthesize(
        text="Under BNS Section 304, this is a non-bailable offense.",
        language="en"
    )
    # mp3_bytes → send directly to Flutter as audio/mpeg response
"""

import asyncio
import io
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# VOICE CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────

VOICES = {
    "en":       "en-IN-NeerjaNeural",           # Indian English — female, clear
    "hi":       "hi-IN-SwaraNeural",            # Hindi — female, natural
    "hinglish": "en-IN-NeerjaExpressiveNeural", # Hinglish (Roman Hindi + English)
}

DEFAULT_LANGUAGE = "en"
DEFAULT_VOICE    = VOICES[DEFAULT_LANGUAGE]

# Speech rate and volume (Edge-TTS SSML format)
SPEECH_RATE   = "+0%"    # Normal speed — adjust to "+10%" for faster
SPEECH_VOLUME = "+0%"    # Normal volume


# ─────────────────────────────────────────────────────────────────────────────
# TTS SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TTSService:
    """
    Text-to-Speech service powered by Microsoft Edge-TTS.

    Why Edge-TTS?
        - Free forever — no API key, no rate limits, no cost
        - Microsoft neural voices sound very natural
        - en-IN-NeerjaNeural is specifically trained for Indian English
        - Supports SSML for fine control over speech rate and emphasis
        - Returns raw MP3 bytes — no files needed on server
    """

    def _get_voice(self, language: str) -> str:
        """
        Returns the Edge-TTS voice name for a given language code.
        Falls back to Indian English if language is not supported.
        """
        return VOICES.get(language.lower(), DEFAULT_VOICE)

    async def synthesize(
        self,
        text: str,
        language: str = DEFAULT_LANGUAGE,
    ) -> bytes:
        """
        Converts text to speech and returns raw MP3 bytes.

        Args:
            text     : The text to synthesize. Should be the plain_explanation
                       or recommended_action from OffenseIdentifyResponse.
            language : 'en' for Indian English, 'hi' for Hindi.

        Returns:
            Raw MP3 bytes ready to stream to Flutter.

        Raises:
            ValueError  : If text is empty.
            RuntimeError: If Edge-TTS synthesis fails.
        """
        if not text or not text.strip():
            raise ValueError("text is empty — cannot synthesize speech.")

        try:
            import edge_tts
        except ImportError:
            raise RuntimeError(
                "edge-tts is not installed. "
                "Run: pip install edge-tts"
            )

        voice = self._get_voice(language)

        logger.info(
            f"Synthesizing speech | voice={voice} | "
            f"text_length={len(text)} chars"
        )

        try:
            # Edge-TTS communicate object
            communicate = edge_tts.Communicate(
                text=text,
                voice=voice,
                rate=SPEECH_RATE,
                volume=SPEECH_VOLUME,
            )

            # Collect all audio chunks into memory
            mp3_buffer = io.BytesIO()

            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    mp3_buffer.write(chunk["data"])

            mp3_bytes = mp3_buffer.getvalue()

            if not mp3_bytes:
                raise RuntimeError(
                    "Edge-TTS returned empty audio. "
                    "Check your internet connection."
                )

            logger.info(
                f"TTS complete | voice={voice} | "
                f"output_size={len(mp3_bytes):,} bytes"
            )

            return mp3_bytes

        except Exception as e:
            logger.error(f"Edge-TTS synthesis failed: {e}")
            raise RuntimeError(f"Speech synthesis failed: {e}") from e

    async def synthesize_explanation(
        self,
        primary_offense: str,
        plain_explanation: str,
        recommended_action: str,
        language: str = DEFAULT_LANGUAGE,
    ) -> bytes:
        """
        Convenience method — builds a complete spoken legal summary
        from the offense identification result and synthesizes it.

        Combines the offense name + explanation + action into one
        natural spoken paragraph instead of reading raw JSON fields.

        Args:
            primary_offense    : e.g. "Snatching and Hurt"
            plain_explanation  : Simple citizen-friendly explanation
            recommended_action : What the citizen should do next
            language           : 'en' or 'hi'

        Returns:
            Raw MP3 bytes of the complete spoken legal summary.
        """
        if language == "hi":
            spoken_text = (
                f"आपके मामले में: {primary_offense}। "
                f"{plain_explanation} "
                f"आपको यह करना चाहिए: {recommended_action}"
            )
        else:
            spoken_text = (
                f"Based on your description, the offense identified is: {primary_offense}. "
                f"{plain_explanation} "
                f"Here is what you should do: {recommended_action}"
            )

        return await self.synthesize(text=spoken_text, language=language)

    @staticmethod
    def list_available_voices() -> dict:
        """
        Returns the dictionary of supported language-to-voice mappings.
        Useful for debugging or extending language support in future.
        """
        return VOICES.copy()


# ─────────────────────────────────────────────────────────────────────────────
# SINGLETON FACTORY
# ─────────────────────────────────────────────────────────────────────────────

_tts_instance: Optional[TTSService] = None


def get_tts_service() -> TTSService:
    """
    Returns a module-level singleton TTSService instance.
    TTSService is stateless so instantiation is trivial — the singleton
    pattern is used for consistency with other services.

    Usage in API routers:
        tts = get_tts_service()
        mp3_bytes = await tts.synthesize(text="...", language="en")
    """
    global _tts_instance
    if _tts_instance is None:
        _tts_instance = TTSService()
    return _tts_instance