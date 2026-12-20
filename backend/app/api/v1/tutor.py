"""
Vakalat AI — Law Tutor API Endpoints (Phase 2)
===============================================
Free, authenticated endpoints for law students:
    POST /api/v1/tutor/explain          ← Explain any law/section (supports \\summary, \\points, etc.)
    POST /api/v1/tutor/quiz/generate    ← Generate 5 exam questions on a topic
    POST /api/v1/tutor/quiz/grade       ← Grade typed text answers & save score
    POST /api/v1/tutor/quiz/grade-file  ← Grade audio (.m4a/.mp3/.wav) or handwritten image (.jpg/.png) answer
    GET  /api/v1/tutor/quiz/history     ← View past quiz scores
"""

import json
import logging
from io import BytesIO
from typing import List
from PIL import Image, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from ...api.deps import get_current_user
from ...chains.quiz_chain import get_quiz_chain
from ...chains.tutor_chain import get_tutor_chain
from ...db.database import get_db
from ...models.quiz import (
    IRACCoachRequest,
    QuestionGradeResult,
    QuizAttempt,
    QuizGenerateRequest,
    QuizGenerateResponse,
    QuizGradeResponse,
    QuizGradeTextRequest,
    QuizHistoryItem,
    QuizQuestionPublic,
    QuizSession,
)
from ...models.tutor import TutorExplainRequest, TutorExplainResponse
from ...models.user import User
from ...services.ocr_service import get_ocr_service
from ...services.stt_service import get_stt_service

from ...models.history import HistoryItem, TutorTurn, list_turns, save_turn
from ...services.answer_cache import answer_cache

logger = logging.getLogger(__name__)

tutor_router = APIRouter()

AUDIO_EXTENSIONS = {".m4a", ".aac", ".wav", ".mp3", ".ogg", ".webm", ".flac", ".wma"}
IMAGE_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def validate_answer_file(data: bytes, ext: str) -> None:
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "Answer file exceeds 25 MiB.")
    if ext not in IMAGE_MIME_TYPES:
        return
    try:
        with Image.open(BytesIO(data)) as image:
            if Image.MIME.get(image.format) != IMAGE_MIME_TYPES[ext]:
                raise HTTPException(415, "Image content does not match its file extension.")
            if image.width * image.height > 20_000_000 or getattr(image, "n_frames", 1) != 1:
                raise HTTPException(413, "Upload one still image of at most 20 megapixels.")
            image.verify()
    except Image.DecompressionBombError as exc:
        raise HTTPException(413, "Image dimensions are too large.") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise HTTPException(415, "The uploaded image could not be read.") from exc


# ─────────────────────────────────────────────────────────────────────────────
# SPRINT 2.2 — LAW EXPLAINER
# ─────────────────────────────────────────────────────────────────────────────

@tutor_router.post(
    "/explain",
    response_model=TutorExplainResponse,
    status_code=status.HTTP_200_OK,
    summary="Explain Law or Section (Sign-in Required)",
    description=(
        "Explains any Indian law, Act, or section. Supports tag modifiers in `query` "
        "(`\\summary`, `\\points`, `\\quotes`, `\\example`, `\\punishment`, or full by default)."
    ),
)
async def explain_law(
    request: TutorExplainRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TutorExplainResponse:
    try:
        language = request.language or "en"
        include_audio = request.include_audio is not False
        key = ("tutor", current_user.id, request.query.strip(), language, include_audio)
        result, cache_status = await answer_cache.resolve(
            key, lambda: get_tutor_chain().explain(
                query=request.query, language=language, include_audio=include_audio,
            ),
        )
        save_turn(db, TutorTurn, current_user.id, request.query, language, "text", result)
        response.headers["X-Cache"] = cache_status
        response.headers["Cache-Control"] = "private, no-store"
        return result
    except RuntimeError as e:
        logger.error(f"AI service error in /tutor/explain: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"AI service error: {str(e)}",
        )
    except ValueError as e:
        logger.error(f"Response parsing error in /tutor/explain: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Response parsing error: {str(e)}",
        )
    except Exception as e:
        logger.error(f"Unexpected error in /tutor/explain: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unexpected error: {str(e)}",
        )


# ─────────────────────────────────────────────────────────────────────────────
# SPRINT 2.3 — QUIZ GENERATOR & MULTI-MODAL GRADER
# ─────────────────────────────────────────────────────────────────────────────

@tutor_router.post(
    "/quiz/generate",
    response_model=QuizGenerateResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate 5-Question Law Quiz",
)
async def generate_quiz(
    request: QuizGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizGenerateResponse:
    """Generates 5 exam-style questions for a given law/section and stores the session."""
    try:
        chain = get_quiz_chain()
        generated = await chain.generate_quiz(
            topic=request.topic,
            language=request.language or "en",
        )
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    questions_raw = generated["questions"]
    session = QuizSession(
        user_id=current_user.id,
        topic=request.topic,
        act_name=generated["act_name"],
        language=request.language or "en",
        questions_json=json.dumps(questions_raw),
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    public_questions = [
        QuizQuestionPublic(
            question_number=q["question_number"],
            question_type=q["question_type"],
            question_text=q["question_text"],
            max_marks=float(q.get("max_marks", 10.0)),
        )
        for q in questions_raw
    ]
    total_max = sum(q.max_marks for q in public_questions)

    return QuizGenerateResponse(
        session_id=session.id,
        topic=session.topic,
        act_name=session.act_name,
        total_max_marks=total_max,
        questions=public_questions,
    )


@tutor_router.post(
    "/quiz/grade",
    response_model=QuizGradeResponse,
    status_code=status.HTTP_200_OK,
    summary="Grade Text Answers for a Quiz Session",
)
async def grade_text_quiz(
    request: QuizGradeTextRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizGradeResponse:
    """Grades typed student answers against the stored model answers and saves the attempt."""
    session = (
        db.query(QuizSession)
        .filter(QuizSession.id == request.session_id, QuizSession.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz session not found.")

    questions_map = {q["question_number"]: q for q in json.loads(session.questions_json)}
    chain = get_quiz_chain()
    results: List[QuestionGradeResult] = []
    total_score = 0.0
    max_score = 0.0

    for item in request.answers:
        q = questions_map.get(item.question_number)
        if not q:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Question {item.question_number} does not exist in session {session.id}.",
            )

        q_max = float(q.get("max_marks", 10.0))
        graded = await chain.grade_single_answer(
            question_text=q["question_text"],
            model_answer=q["model_answer"],
            student_answer=item.answer_text,
            max_marks=q_max,
            language=session.language,
        )
        total_score += graded["score"]
        max_score += q_max
        results.append(
            QuestionGradeResult(
                question_number=item.question_number,
                input_mode="text",
                extracted_answer=item.answer_text,
                score=graded["score"],
                max_marks=q_max,
                feedback=graded["feedback"],
                irac_breakdown=graded["irac_breakdown"],
                missing_elements=graded["missing_elements"],
                improvement_advice=graded["improvement_advice"],
                model_answer=q["model_answer"],
            )
        )

    attempt = QuizAttempt(
        session_id=session.id,
        user_id=current_user.id,
        total_score=total_score,
        max_score=max_score,
        results_json=json.dumps([r.model_dump() for r in results]),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    pct = round((total_score / max_score) * 100, 1) if max_score > 0 else 0.0
    return QuizGradeResponse(
        attempt_id=attempt.id,
        session_id=session.id,
        topic=session.topic,
        total_score=total_score,
        max_score=max_score,
        percentage=pct,
        results=results,
    )


@tutor_router.post(
    "/quiz/grade-file",
    response_model=QuestionGradeResult,
    status_code=status.HTTP_200_OK,
    summary="Grade Voice Recording or Handwritten Answer Image",
    description=(
        "Upload an **audio recording** (`.m4a`, `.wav`, `.mp3`) or a **handwritten answer photo** "
        "(`.jpg`, `.jpeg`, `.png`, `.webp`) for a specific `session_id` and `question_number`. "
        "Extracts the answer via Whisper STT or Gemini Vision OCR and grades it."
    ),
)
async def grade_file_answer(
    session_id: int = Form(...),
    question_number: int = Form(..., ge=1, le=5),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuestionGradeResult:
    """Grades a single answer submitted as an audio recording or handwritten photo."""
    session = (
        db.query(QuizSession)
        .filter(QuizSession.id == session_id, QuizSession.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz session not found.")

    questions_map = {q["question_number"]: q for q in json.loads(session.questions_json)}
    q = questions_map.get(question_number)
    if not q:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Question {question_number} does not exist in session {session.id}.",
        )

    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing filename.")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    fname_lower = file.filename.lower()
    ext = "." + fname_lower.rsplit(".", 1)[-1] if "." in fname_lower else ""

    await run_in_threadpool(validate_answer_file, file_bytes, ext)
    if ext in IMAGE_MIME_TYPES:
        input_mode = "image"
        ocr = get_ocr_service()
        extracted_answer = await ocr.extract_text(
            image_bytes=file_bytes,
            mime_type=IMAGE_MIME_TYPES[ext],
        )
    elif ext in AUDIO_EXTENSIONS:
        input_mode = "audio"
        stt = get_stt_service()
        transcription = await run_in_threadpool(stt.transcribe, audio_bytes=file_bytes, suffix=ext)
        extracted_answer = transcription.text.strip()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext}'. Upload an image (.jpg, .png, .webp) or audio (.m4a, .wav, .mp3).",
        )

    if not extracted_answer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not extract any answer text from the uploaded {input_mode}.",
        )

    q_max = float(q.get("max_marks", 10.0))
    chain = get_quiz_chain()
    graded = await chain.grade_single_answer(
        question_text=q["question_text"],
        model_answer=q["model_answer"],
        student_answer=extracted_answer,
        max_marks=q_max,
        language=session.language,
    )

    result = QuestionGradeResult(
        question_number=question_number,
        input_mode=input_mode,
        extracted_answer=extracted_answer,
        score=graded["score"],
        max_marks=q_max,
        feedback=graded["feedback"],
        irac_breakdown=graded["irac_breakdown"],
        missing_elements=graded["missing_elements"],
        improvement_advice=graded["improvement_advice"],
        model_answer=q["model_answer"],
    )

    attempt = QuizAttempt(
        session_id=session.id,
        user_id=current_user.id,
        total_score=graded["score"],
        max_score=q_max,
        results_json=json.dumps([result.model_dump()]),
    )
    db.add(attempt)
    db.commit()

    return result


@tutor_router.get(
    "/quiz/history",
    response_model=List[QuizHistoryItem],
    status_code=status.HTTP_200_OK,
    summary="Get Student Quiz Score History",
)
def get_quiz_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[QuizHistoryItem]:
    """Returns the authenticated student's past quiz attempts and scores."""
    rows = (
        db.query(QuizAttempt, QuizSession.topic)
        .join(QuizSession, QuizAttempt.session_id == QuizSession.id)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.created_at.desc())
        .limit(50)
        .all()
    )

    return [
        QuizHistoryItem(
            attempt_id=attempt.id,
            session_id=attempt.session_id,
            topic=topic,
            total_score=attempt.total_score,
            max_score=attempt.max_score,
            percentage=round((attempt.total_score / attempt.max_score) * 100, 1)
            if attempt.max_score > 0
            else 0.0,
            created_at=attempt.created_at,
        )
        for attempt, topic in rows
    ]


# ─────────────────────────────────────────────────────────────────────────────
# STANDALONE IRAC ANSWER COACH (LLB / PCS-J / CLAT PG)
# ─────────────────────────────────────────────────────────────────────────────

@tutor_router.post(
    "/irac-coach",
    response_model=QuestionGradeResult,
    status_code=status.HTTP_200_OK,
    summary="IRAC Answer Structure Coach (Text)",
    description=(
        "Evaluates any custom LLB / PCS-J / CLAT PG legal answer strictly like a Senior Judge "
        "using the 4-pillar IRAC rubric: Issue (2), Rule (3), Application (3.5), Conclusion (1.5)."
    ),
)
async def irac_coach_text(
    request: IRACCoachRequest,
    current_user: User = Depends(get_current_user),
) -> QuestionGradeResult:
    chain = get_quiz_chain()
    graded = await chain.grade_single_answer(
        question_text=request.question_text,
        model_answer="",
        student_answer=request.student_answer,
        max_marks=10.0,
        language=request.language or "en",
        retrieve_context=True,
    )
    return QuestionGradeResult(
        question_number=1,
        input_mode="text",
        extracted_answer=request.student_answer,
        score=graded["score"],
        max_marks=10.0,
        feedback=graded["feedback"],
        irac_breakdown=graded["irac_breakdown"],
        missing_elements=graded["missing_elements"],
        improvement_advice=graded["improvement_advice"],
        model_answer=graded["model_answer"],
    )


@tutor_router.post(
    "/irac-coach-file",
    response_model=QuestionGradeResult,
    status_code=status.HTTP_200_OK,
    summary="IRAC Answer Structure Coach (Handwritten Image OCR / Voice Audio)",
)
async def irac_coach_file(
    question_text: str = Form(..., min_length=5, max_length=3000),
    language: str = Form(default="en", pattern="^(en|hi|hinglish)$"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> QuestionGradeResult:
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing filename.")
    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    fname_lower = file.filename.lower()
    ext = "." + fname_lower.rsplit(".", 1)[-1] if "." in fname_lower else ""

    await run_in_threadpool(validate_answer_file, file_bytes, ext)
    if ext in IMAGE_MIME_TYPES:
        input_mode = "image"
        extracted_answer = await get_ocr_service().extract_text(
            image_bytes=file_bytes,
            mime_type=IMAGE_MIME_TYPES[ext],
        )
    elif ext in AUDIO_EXTENSIONS:
        input_mode = "audio"
        transcription = await run_in_threadpool(get_stt_service().transcribe, audio_bytes=file_bytes, suffix=ext)
        extracted_answer = transcription.text.strip()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext}'. Upload an image or audio file.",
        )

    if not extracted_answer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not extract any answer text from the uploaded {input_mode}.",
        )

    chain = get_quiz_chain()
    graded = await chain.grade_single_answer(
        question_text=question_text,
        model_answer="",
        student_answer=extracted_answer,
        max_marks=10.0,
        language=language,
        retrieve_context=True,
    )
    return QuestionGradeResult(
        question_number=1,
        input_mode=input_mode,
        extracted_answer=extracted_answer,
        score=graded["score"],
        max_marks=10.0,
        feedback=graded["feedback"],
        irac_breakdown=graded["irac_breakdown"],
        missing_elements=graded["missing_elements"],
        improvement_advice=graded["improvement_advice"],
        model_answer=graded["model_answer"],
    )


@tutor_router.get("/history", response_model=list[HistoryItem])
def get_tutor_history(
    limit: int = Query(20, ge=1, le=100),
    before_id: int | None = Query(None, ge=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_turns(db, TutorTurn, current_user.id, limit, before_id)
