"""
Vakalat AI — Offense Identifier Data Models
Pydantic v2 schemas for request validation and response serialization.
Designed to be Flutter/Dart-friendly (snake_case, fully typed, nullable fields explicit).
"""
from pydantic import BaseModel, Field
from typing import List, Optional


# ─────────────────────────────────────────────────────────────
# REQUEST MODELS
# ─────────────────────────────────────────────────────────────

class OffenseIdentifyRequest(BaseModel):
    """
    Request body for POST /api/v1/offense/identify
    The user describes an incident in plain language.
    """
    query: str = Field(
        ...,
        min_length=5,
        max_length=2000,
        description="Plain-language description of the incident or legal situation.",
        examples=["Two men grabbed my sister's purse and pushed her down on the street."],
    )
    language: Optional[str] = Field(
        default="en",
        description="Preferred response language: 'en', 'hi', or 'hinglish'.",
        pattern="^(en|hi|hinglish)$",
    )
    filter_act: Optional[str] = Field(
        default=None,
        description=(
            "Optional: restrict retrieval to a specific Act. "
            "E.g. 'BNS', 'POCSO', 'IT Act', 'NDPS'. "
            "Leave null to search across all 26 Acts."
        ),
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "query": "My landlord entered my house without permission and threatened me.",
                    "language": "en",
                    "filter_act": None,
                }
            ]
        }
    }


# ─────────────────────────────────────────────────────────────
# RESPONSE MODELS
# ─────────────────────────────────────────────────────────────

class LegalSection(BaseModel):
    """
    Represents a single applicable legal section with its punishment details.
    Maps directly to a Dart class for Flutter integration.
    """
    section_number: str = Field(
        ...,
        description="Section identifier, e.g. 'Section 304', 'Section 66C'.",
    )
    section_title: str = Field(
        ...,
        description="Human-readable title of the section, e.g. 'Snatching', 'Identity theft'.",
    )
    punishment: str = Field(
        ...,
        description="Statutory punishment as written in the Act (imprisonment, fine, or both).",
    )
    is_bailable: Optional[bool] = Field(
        default=None,
        description="True if the offense is bailable (accused can get bail as a right). False if non-bailable.",
    )
    is_cognizable: Optional[bool] = Field(
        default=None,
        description="True if police can arrest without a warrant. False if a warrant is required.",
    )
    old_equivalent: Optional[str] = Field(
        default=None,
        description="Equivalent legacy section (e.g. 'IPC Section 420' for BNS 318, 'CrPC Section 154' for BNSS 173).",
    )


class CitationDetail(BaseModel):
    """
    Verified source chunk retrieved from the Indian Law PDF corpus.
    Allows frontend/Flutter to open a modal showing the exact bare-act text.
    """
    label: str = Field(..., description="Display label, e.g. 'BNS (Pages 79,80)'.")
    act_name: str = Field(..., description="Act name metadata from ChromaDB.")
    pages: str = Field(..., description="Page number(s) in the official PDF.")
    excerpt: str = Field(..., description="Exact bare-act paragraph retrieved from ChromaDB.")


class OffenseIdentifyResponse(BaseModel):
    """
    Full structured legal analysis returned after offense identification.
    This is the main response body for POST /api/v1/offense/identify.
    """
    primary_offense: str = Field(
        ...,
        description="Name of the primary identified offense, e.g. 'Snatching and Hurt'.",
    )
    primary_act: str = Field(
        ...,
        description="Full name of the governing Act, e.g. 'Bharatiya Nyaya Sanhita, 2023'.",
    )
    sections: List[LegalSection] = Field(
        ...,
        description="List of all applicable sections with their punishments and cognizability.",
    )
    plain_explanation: str = Field(
        ...,
        description=(
            "Simple, jargon-free explanation of the offense written for a non-lawyer citizen. "
            "Should explain what law applies and why."
        ),
    )
    recommended_action: str = Field(
        ...,
        description=(
            "Immediate practical steps the citizen should take, "
            "e.g. 'File an FIR at the nearest police station under BNS Section 304'."
        ),
    )
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="AI confidence in the offense identification, from 0.0 (low) to 1.0 (high).",
    )
    source_citations: List[str] = Field(
        default=[],
        description="List of source references retrieved from ChromaDB, e.g. ['BNS (Pages 79,80)'].",
    )
    citation_details: List[CitationDetail] = Field(
        default=[],
        description="Exact bare-act paragraphs retrieved from ChromaDB for citation verification.",
    )
    audio_url: Optional[str] = Field(
        default=None,
        description=(
            "URL to download the synthesized MP3 audio response. "
            "Populated only when TTS is requested or used via the voice endpoint."
        ),
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "primary_offense": "Snatching and Hurt",
                    "primary_act": "Bharatiya Nyaya Sanhita, 2023",
                    "sections": [
                        {
                            "section_number": "Section 304",
                            "section_title": "Snatching",
                            "punishment": "Imprisonment up to 3 years and liable to fine",
                            "is_bailable": False,
                            "is_cognizable": True,
                        },
                        {
                            "section_number": "Section 115",
                            "section_title": "Voluntarily causing hurt",
                            "punishment": "Imprisonment up to 1 year, or fine up to Rs. 10,000, or both",
                            "is_bailable": True,
                            "is_cognizable": False,
                        },
                    ],
                    "plain_explanation": (
                        "Under the new BNS 2023 law, seizing property quickly by force is specifically "
                        "categorized as Snatching (Section 304), which is a non-bailable, cognizable offense. "
                        "This means the police can arrest the accused without a warrant."
                    ),
                    "recommended_action": (
                        "File an immediate FIR at the local police station under BNS Section 304. "
                        "Request CCTV footage from nearby street cameras as evidence."
                    ),
                    "confidence_score": 0.95,
                    "source_citations": ["BNS (Pages 79,80)", "BNS (Pages 38,39)"],
                    "audio_url": None,
                }
            ]
        }
    }


# ─────────────────────────────────────────────────────────────
# AUDIO MODELS
# ─────────────────────────────────────────────────────────────

class TranscribeResponse(BaseModel):
    """
    Response for POST /api/v1/audio/transcribe
    Returns the transcribed text from a voice recording.
    """
    text: str = Field(
        ...,
        description="Transcribed text from the uploaded audio file.",
    )
    detected_language: str = Field(
        ...,
        description="Language detected by Whisper, e.g. 'en', 'hi'.",
    )


class SynthesizeRequest(BaseModel):
    """
    Request body for POST /api/v1/audio/synthesize
    Converts legal explanation text to speech audio.
    """
    text: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Text to convert to natural speech.",
        examples=["Under BNS Section 304, snatching is a non-bailable offense."],
    )
    language: Optional[str] = Field(
        default="en",
        description="Spoken language: 'en', 'hi', or 'hinglish'.",
        pattern="^(en|hi|hinglish)$",
    )


# ─────────────────────────────────────────────────────────────
# HEALTH MODEL
# ─────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    """
    Response for GET /health
    """
    status: str = Field(..., description="Server status. 'healthy' when running normally.")
    service: str = Field(..., description="Service name.")
    version: str = Field(..., description="Current product version.")
