"""
Vakalat AI — Handwritten Answer OCR Service (Gemini Vision)
===========================================================
Extracts text from photos of handwritten or printed law student answers
using Google Gemini multimodal vision capabilities.
"""

import base64
import logging
from typing import Optional

from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from ..config import GEMINI_MODEL, GOOGLE_API_KEY

logger = logging.getLogger(__name__)


class OCRService:
    """
    Extracts handwritten or printed text from answer sheet images using Gemini Vision.
    """

    def __init__(self):
        if not GOOGLE_API_KEY:
            raise EnvironmentError(
                "GOOGLE_API_KEY is not set. Add it to your .env file to use Gemini Vision OCR."
            )
        self.llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            google_api_key=GOOGLE_API_KEY,
            temperature=0.0,
        )

    async def extract_text(
        self,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
    ) -> str:
        """
        Transcribes handwritten or printed answer text from raw image bytes.
        """
        if not image_bytes:
            raise ValueError("image_bytes is empty — cannot perform OCR.")

        b64_data = base64.b64encode(image_bytes).decode("utf-8")
        data_uri = f"data:{mime_type};base64,{b64_data}"

        message = HumanMessage(
            content=[
                {
                    "type": "text",
                    "text": (
                        "Transcribe all handwritten or printed text from this student's answer sheet image "
                        "accurately. Preserve legal section numbers, Act names, and sentences faithfully. "
                        "Return ONLY the transcribed text with no commentary."
                    ),
                },
                {
                    "type": "image_url",
                    "image_url": {"url": data_uri},
                },
            ]
        )

        try:
            response = await self.llm.ainvoke([message])
            content = response.content
            if isinstance(content, list):
                content = "".join(
                    part.get("text", "") if isinstance(part, dict) else str(part)
                    for part in content
                )
            return content.strip()
        except Exception as e:
            logger.error(f"Gemini Vision OCR failed: {e}")
            raise RuntimeError(f"OCR extraction failed: {e}") from e


_ocr_instance: Optional[OCRService] = None


def get_ocr_service() -> OCRService:
    """Returns a module-level singleton OCRService instance."""
    global _ocr_instance
    if _ocr_instance is None:
        _ocr_instance = OCRService()
    return _ocr_instance
