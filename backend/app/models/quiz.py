"""
Vakalat AI — Quiz & Grading Models (Phase 2, Sprint 2.3)
=========================================================
SQLAlchemy ORM tables (QuizSession, QuizAttempt) and Pydantic v2 schemas.
"""

from datetime import datetime, timezone
from typing import List, Optional

from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text

from ..db.database import Base


# ─────────────────────────────────────────────────────────────────────────────
# SQLALCHEMY ORM MODELS
# ─────────────────────────────────────────────────────────────────────────────

class QuizSession(Base):
    """Stores a generated 5-question quiz session for a student."""
    __tablename__ = "quiz_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    topic = Column(String(255), nullable=False)
    act_name = Column(String(255), nullable=False)
    language = Column(String(10), default="en", nullable=False)
    questions_json = Column(Text, nullable=False)  # JSON list of 5 questions + model_answers
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class QuizAttempt(Base):
    """Stores graded quiz attempt scores and per-question feedback."""
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("quiz_sessions.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    total_score = Column(Float, nullable=False)
    max_score = Column(Float, nullable=False)
    results_json = Column(Text, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


# ─────────────────────────────────────────────────────────────────────────────
# PYDANTIC V2 SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class QuizGenerateRequest(BaseModel):
    topic: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Law, Act, or section to generate a 5-question quiz on.",
        examples=["BNS Section 304 Snatching"],
    )
    language: Optional[str] = Field(
        default="en",
        pattern="^(en|hi|hinglish)$",
        description="Quiz language: 'en', 'hi', or 'hinglish'.",
    )


class QuizQuestionPublic(BaseModel):
    question_number: int
    question_type: str = Field(..., description="'short_answer', 'scenario', or 'true_false'")
    question_text: str
    max_marks: float = 10.0


class QuizGenerateResponse(BaseModel):
    session_id: int
    topic: str
    act_name: str
    total_max_marks: float
    questions: List[QuizQuestionPublic]


class TextAnswerItem(BaseModel):
    question_number: int = Field(..., ge=1, le=5)
    answer_text: str = Field(..., min_length=1, max_length=5000)


class QuizGradeTextRequest(BaseModel):
    session_id: int
    answers: List[TextAnswerItem] = Field(..., min_length=1, max_length=5)


class IRACPillarScore(BaseModel):
    score: float
    max_score: float
    critique: str


class IRACBreakdown(BaseModel):
    issue: IRACPillarScore
    rule: IRACPillarScore
    application: IRACPillarScore
    conclusion: IRACPillarScore


class QuestionGradeResult(BaseModel):
    question_number: int
    input_mode: str = Field(..., description="'text', 'audio', or 'image'")
    extracted_answer: str
    score: float
    max_marks: float
    feedback: str
    irac_breakdown: Optional[IRACBreakdown] = None
    missing_elements: List[str] = Field(default=[])
    improvement_advice: Optional[str] = None
    model_answer: str


class IRACCoachRequest(BaseModel):
    question_text: str = Field(..., min_length=5, max_length=3000, description="Law exam or Judiciary case problem.")
    student_answer: str = Field(..., min_length=1, max_length=8000, description="Student's written answer.")
    language: Optional[str] = Field(default="en", pattern="^(en|hi|hinglish)$")


class QuizGradeResponse(BaseModel):
    attempt_id: int
    session_id: int
    topic: str
    total_score: float
    max_score: float
    percentage: float
    results: List[QuestionGradeResult]


class QuizHistoryItem(BaseModel):
    attempt_id: int
    session_id: int
    topic: str
    total_score: float
    max_score: float
    percentage: float
    created_at: datetime
