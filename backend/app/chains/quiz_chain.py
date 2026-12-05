"""
Vakalat AI — Quiz Generator & Grader Chain (Sprint 2.3)
========================================================
Generates 5 law exam questions from ChromaDB + Gemini,
and grades student answers (from text, Whisper audio, or Gemini Vision OCR).
"""

import json
import logging
import re
from typing import Optional

from langchain_core.messages import SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from ..config import GEMINI_MODEL, GOOGLE_API_KEY
from ..prompts.quiz_prompts import (
    get_grader_human_message,
    get_grader_system_prompt,
    get_quiz_generator_human_message,
    get_quiz_generator_system_prompt,
)
from ..services.vector_store import VectorStoreService

logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 5


class QuizChain:
    """
    AI chain for generating law quizzes and grading multi-modal student answers.
    """

    def __init__(self):
        if not GOOGLE_API_KEY:
            raise EnvironmentError(
                "GOOGLE_API_KEY is not set. Add it to your .env file to use Gemini."
            )

        self.llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            google_api_key=GOOGLE_API_KEY,
            temperature=0.2,
            convert_system_message_to_human=False,
        )
        self.vector_service = VectorStoreService()

    @staticmethod
    def _parse_json(raw_text: str) -> dict:
        cleaned = raw_text.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        return json.loads(cleaned)

    @staticmethod
    def _extract_text(content) -> str:
        if isinstance(content, list):
            return "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            )
        return str(content)

    async def generate_quiz(self, topic: str, language: str = "en") -> dict:
        """
        Retrieves relevant legal chunks and generates 5 questions + model answers.
        Returns dict: {"act_name": ..., "questions": [...]}
        """
        raw_docs = self.vector_service.similarity_search(query=topic, k=DEFAULT_TOP_K)
        if not raw_docs:
            context_str = "No specific legal text found in database."
        else:
            chunks = []
            for idx, doc in enumerate(raw_docs, 1):
                meta = doc.metadata or {}
                act = meta.get("act_name", "Unknown Act")
                page = meta.get("page", "?")
                chunks.append(f"[{idx}] {act} (Page {page}):\n{doc.page_content}")
            context_str = "\n\n".join(chunks)

        messages = [
            SystemMessage(content=get_quiz_generator_system_prompt(language=language)),
            get_quiz_generator_human_message(topic=topic, context=context_str),
        ]

        try:
            response = await self.llm.ainvoke(messages)
            raw_text = self._extract_text(response.content)
        except Exception as e:
            logger.error(f"Gemini quiz generation failed: {e}")
            raise RuntimeError(f"LLM call failed: {e}") from e

        try:
            data = self._parse_json(raw_text)
        except Exception as e:
            logger.error(f"Failed to parse quiz JSON: {e} | raw={raw_text[:200]}")
            raise ValueError(f"Failed to parse quiz response as JSON: {e}") from e

        questions = data.get("questions", [])[:5]
        return {
            "act_name": data.get("act_name", "Indian Law"),
            "questions": questions,
        }

    async def grade_single_answer(
        self,
        question_text: str,
        model_answer: str,
        student_answer: str,
        max_marks: float = 2.0,
        language: str = "en",
    ) -> dict:
        """
        Grades a single student answer against the model answer.
        Returns dict: {"score": float, "feedback": str}
        """
        messages = [
            SystemMessage(content=get_grader_system_prompt(language=language)),
            get_grader_human_message(
                question_text=question_text,
                model_answer=model_answer,
                student_answer=student_answer,
                max_marks=max_marks,
            ),
        ]

        try:
            response = await self.llm.ainvoke(messages)
            raw_text = self._extract_text(response.content)
        except Exception as e:
            logger.error(f"Gemini grading failed: {e}")
            raise RuntimeError(f"LLM grading failed: {e}") from e

        try:
            data = self._parse_json(raw_text)
        except Exception as e:
            logger.error(f"Failed to parse grading JSON: {e} | raw={raw_text[:200]}")
            raise ValueError(f"Failed to parse grading response as JSON: {e}") from e

        raw_score = float(data.get("score", 0.0))
        clamped_score = max(0.0, min(max_marks, round(raw_score * 2) / 2))
        return {
            "score": clamped_score,
            "feedback": data.get("feedback", ""),
        }


_quiz_chain_instance: Optional[QuizChain] = None


def get_quiz_chain() -> QuizChain:
    """Returns a module-level singleton QuizChain instance."""
    global _quiz_chain_instance
    if _quiz_chain_instance is None:
        _quiz_chain_instance = QuizChain()
    return _quiz_chain_instance
