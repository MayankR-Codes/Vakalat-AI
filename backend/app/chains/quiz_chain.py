"""
Vakalat AI — Quiz Generator & Strict IRAC Grader Chain (Sprint 2.3)
====================================================================
Generates 5 law exam questions from ChromaDB + Gemini,
and grades student answers strictly using the 4-pillar IRAC rubric
(Issue -> Rule -> Application -> Conclusion).
"""

import json
import logging
import re
from typing import Optional

from langchain_core.messages import SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from ..config import GEMINI_MODEL, GOOGLE_API_KEY
from ..models.quiz import IRACBreakdown, IRACPillarScore
from ..prompts.quiz_prompts import (
    get_grader_human_message,
    get_grader_system_prompt,
    get_quiz_generator_human_message,
    get_quiz_generator_system_prompt,
)
from ..services.law_mapper import augment_query_with_new_law
from ..services.vector_store import VectorStoreService

logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 5


class QuizChain:
    """
    AI chain for generating law quizzes and strictly grading answers via IRAC.
    """

    def __init__(self):
        if not GOOGLE_API_KEY:
            raise EnvironmentError(
                "GOOGLE_API_KEY is not set. Add it to your .env file to use Gemini."
            )

        self.llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            google_api_key=GOOGLE_API_KEY,
            temperature=0.15,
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

    @staticmethod
    def _clamp_half(val: float, max_val: float) -> float:
        return max(0.0, min(max_val, round(float(val) * 2) / 2))

    def _retrieve_context_str(self, query: str) -> str:
        search_topic = augment_query_with_new_law(query)
        raw_docs = self.vector_service.similarity_search(query=search_topic, k=DEFAULT_TOP_K)
        if not raw_docs:
            return "No specific legal text found in database."
        chunks = []
        for idx, doc in enumerate(raw_docs, 1):
            meta = doc.metadata or {}
            act = meta.get("act_name", "Unknown Act")
            page = meta.get("page", "?")
            chunks.append(f"[{idx}] {act} (Page {page}):\n{doc.page_content}")
        return "\n\n".join(chunks)

    async def generate_quiz(self, topic: str, language: str = "en") -> dict:
        """
        Retrieves relevant legal chunks and generates 5 questions + IRAC model answers.
        """
        context_str = self._retrieve_context_str(topic)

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

        if data.get("is_legal_topic") is False:
            raise ValueError(
                data.get(
                    "message",
                    "This topic is not related to this model. Please enter an Indian law, Act, or section.",
                )
            )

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
        max_marks: float = 10.0,
        language: str = "en",
        retrieve_context: bool = False,
    ) -> dict:
        """
        Grades a student's answer strictly on the 4 IRAC pillars:
        Issue (2.0), Rule (3.0), Application (3.5), Conclusion (1.5).
        """
        legal_context = self._retrieve_context_str(question_text) if retrieve_context else ""
        include_model = not bool(model_answer)

        messages = [
            SystemMessage(content=get_grader_system_prompt(language=language, include_model_answer=include_model)),
            get_grader_human_message(
                question_text=question_text,
                model_answer=model_answer,
                student_answer=student_answer,
                max_marks=max_marks,
                legal_context=legal_context,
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

        issue_d = data.get("issue", {})
        rule_d = data.get("rule", {})
        app_d = data.get("application", {})
        conc_d = data.get("conclusion", {})

        issue_p = IRACPillarScore(
            score=self._clamp_half(issue_d.get("score", 0.0), 2.0),
            max_score=2.0,
            critique=issue_d.get("critique", ""),
        )
        rule_p = IRACPillarScore(
            score=self._clamp_half(rule_d.get("score", 0.0), 3.0),
            max_score=3.0,
            critique=rule_d.get("critique", ""),
        )
        app_p = IRACPillarScore(
            score=self._clamp_half(app_d.get("score", 0.0), 3.5),
            max_score=3.5,
            critique=app_d.get("critique", ""),
        )
        conc_p = IRACPillarScore(
            score=self._clamp_half(conc_d.get("score", 0.0), 1.5),
            max_score=1.5,
            critique=conc_d.get("critique", ""),
        )

        breakdown = IRACBreakdown(
            issue=issue_p,
            rule=rule_p,
            application=app_p,
            conclusion=conc_p,
        )

        raw_total = issue_p.score + rule_p.score + app_p.score + conc_p.score
        scaled_score = self._clamp_half(raw_total * (max_marks / 10.0), max_marks)

        return {
            "score": scaled_score,
            "feedback": data.get("feedback", ""),
            "irac_breakdown": breakdown,
            "missing_elements": data.get("missing_elements", []),
            "improvement_advice": data.get("improvement_advice", ""),
            "model_answer": model_answer or data.get("model_answer", ""),
        }


_quiz_chain_instance: Optional[QuizChain] = None


def get_quiz_chain() -> QuizChain:
    """Returns a module-level singleton QuizChain instance."""
    global _quiz_chain_instance
    if _quiz_chain_instance is None:
        _quiz_chain_instance = QuizChain()
    return _quiz_chain_instance
