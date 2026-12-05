"""
Vakalat AI — Law Tutor Data Models
===================================
Pydantic v2 schemas for Phase 2 (Law Explainer, Quiz & Grader).
Supports tag-based output modes: \\summary, \\points, \\quotes, \\example, \\punishment, or full (default).
"""

from typing import List, Optional
from pydantic import BaseModel, Field

from .offense import CitationDetail


class TutorExplainRequest(BaseModel):
    """
    Request body for POST /api/v1/tutor/explain
    A law student asks the AI to explain a law, Act, or specific section.
    Supports optional slash/backslash tags in `query` (e.g. '\\summary', '\\points', '\\quotes').
    """
    query: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description=(
            "Law, Act, or section to explain. Optionally append a tag like "
            "'\\summary', '\\points', '\\quotes', '\\example', or '\\punishment'."
        ),
        examples=["Explain BNS Section 304 \\summary"],
    )
    language: Optional[str] = Field(
        default="en",
        description="Preferred explanation language: 'en', 'hi', or 'hinglish'.",
        pattern="^(en|hi|hinglish)$",
    )
    include_audio: Optional[bool] = Field(
        default=True,
        description="If true, populates audio_url for Edge-TTS playback.",
    )


class TutorExplainResponse(BaseModel):
    """
    Structured legal study notes returned by POST /api/v1/tutor/explain.
    Fields populated depend on the requested tag mode (default: 'full').
    """
    mode: str = Field(
        default="full",
        description="Output mode triggered by tag: 'full', 'summary', 'points', 'quotes', 'example', or 'punishment'.",
    )
    topic: str = Field(..., description="Topic or section title, e.g. 'Section 304 — Snatching'.")
    act_name: str = Field(..., description="Governing Act, e.g. 'Bharatiya Nyaya Sanhita, 2023'.")
    new_law_section: Optional[str] = Field(
        default=None,
        description="New law section label (e.g. 'BNS Section 318(4)').",
    )
    old_law_equivalent: Optional[str] = Field(
        default=None,
        description="Equivalent old IPC/CrPC/IEA section (e.g. 'IPC Section 420 (Cheating)').",
    )
    summary: Optional[str] = Field(
        default=None,
        description="Concise summary (populated when \\summary tag is used).",
    )
    points: Optional[List[str]] = Field(
        default=None,
        description="Bulleted study points (populated when \\points tag is used).",
    )
    full_explanation: Optional[str] = Field(
        default=None,
        description="Detailed explanation in paragraph format (populated in default/\\full mode).",
    )
    keywords: Optional[List[str]] = Field(
        default=None,
        description="Key legal terms and concepts (populated in default/\\full mode).",
    )
    official_quotes: Optional[List[str]] = Field(
        default=None,
        description="Direct verbatim quotes from the official section text (populated in \\full or \\quotes mode).",
    )
    punishment_and_bail: Optional[str] = Field(
        default=None,
        description="Statutory punishment, bailable/non-bailable, and cognizable status (populated in \\full or \\punishment mode).",
    )
    real_world_example: Optional[str] = Field(
        default=None,
        description="Practical illustration (populated in \\full or \\example mode).",
    )
    source_citations: List[str] = Field(
        default=[],
        description="Source references retrieved from ChromaDB.",
    )
    citation_details: List[CitationDetail] = Field(
        default=[],
        description="Exact bare-act paragraphs retrieved from ChromaDB for citation verification.",
    )
    audio_url: Optional[str] = Field(
        default=None,
        description="Streamable MP3 URL for listening to the explanation.",
    )
