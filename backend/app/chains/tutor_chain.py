"""
Vakalat AI — Law Tutor RAG Chain
=================================
Core AI pipeline for Sprint 2.2 (Law Explainer AI).
Retrieves relevant legal text from ChromaDB and generates structured study notes
based on optional tag modifiers:
    \\summary     -> concise 2-3 sentence summary
    \\points      -> bulleted study points
    \\quotes      -> verbatim official section quotes
    \\example     -> practical illustration
    \\punishment  -> punishment & bail details
    \\full (or no tag) -> full paragraph explanation + keywords + quotes + punishment + example
"""

import json
import logging
import re
from typing import Optional
from urllib.parse import quote

from langchain_core.messages import SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from ..config import GEMINI_MODEL, GOOGLE_API_KEY
from ..models.tutor import TutorExplainResponse
from ..prompts.tutor_prompts import get_tutor_human_message, get_tutor_system_prompt
from ..services.vector_store import VectorStoreService

logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 5
TUTOR_TEMPERATURE = 0.2

TAG_ALIASES = {
    "summary": "summary",
    "summarry": "summary",
    "sum": "summary",
    "points": "points",
    "point": "points",
    "bullets": "points",
    "quotes": "quotes",
    "quote": "quotes",
    "example": "example",
    "examples": "example",
    "punishment": "punishment",
    "bail": "punishment",
    "full": "full",
}


class TutorChain:
    """
    RAG chain that explains Indian laws and sections in tag-selected formats.
    """

    def __init__(self):
        if not GOOGLE_API_KEY:
            raise EnvironmentError(
                "GOOGLE_API_KEY is not set. Add it to your .env file to use Gemini."
            )

        self.llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            google_api_key=GOOGLE_API_KEY,
            temperature=TUTOR_TEMPERATURE,
            convert_system_message_to_human=False,
        )
        self.vector_service = VectorStoreService()

        logger.info(
            f"TutorChain initialised | model={GEMINI_MODEL} | "
            f"collection={self.vector_service.collection_name}"
        )

    @staticmethod
    def _parse_query_tag(query: str) -> tuple[str, str]:
        """
        Extracts a tag like '\\summary' or '/points' from the query string.
        Returns (clean_query, mode). Defaults to 'full' if no recognized tag is found.
        """
        mode = "full"
        matches = re.findall(r"(?:^|\s)[\\/]([a-zA-Z]+)\b", query)
        for tag in reversed(matches):
            normalized = TAG_ALIASES.get(tag.lower())
            if normalized:
                mode = normalized
                break

        clean_query = re.sub(r"(?:^|\s)[\\/][a-zA-Z]+\b", " ", query).strip()
        clean_query = re.sub(r"\s{2,}", " ", clean_query) or query
        return clean_query, mode

    def _retrieve_context(
        self,
        query: str,
        k: int = DEFAULT_TOP_K,
        act_name: Optional[str] = None,
    ) -> tuple[str, list]:
        filter_dict = {"act_name": act_name} if act_name else None
        raw_docs = self.vector_service.similarity_search(
            query=query,
            k=k,
            filter_dict=filter_dict,
        )

        if not raw_docs:
            return "No specific legal text found in database.", []

        chunks = []
        for idx, doc in enumerate(raw_docs, 1):
            meta = doc.metadata or {}
            act = meta.get("act_name", "Unknown Act")
            page = meta.get("page", "?")
            chunks.append(f"[{idx}] {act} (Page {page}):\n{doc.page_content}")

        return "\n\n".join(chunks), raw_docs

    @staticmethod
    def _extract_citations(raw_docs: list) -> list[str]:
        citations = []
        seen = set()
        for doc in raw_docs:
            meta = doc.metadata or {}
            act = meta.get("act_name", "Unknown Act")
            page = meta.get("page", "?")
            label = f"{act} (Page {page})"
            if label not in seen:
                seen.add(label)
                citations.append(label)
        return citations

    @staticmethod
    def _parse_json_response(raw_text: str) -> dict:
        cleaned = raw_text.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        return json.loads(cleaned)

    async def explain(
        self,
        query: str,
        act_name: Optional[str] = None,
        language: str = "en",
        include_audio: bool = True,
    ) -> TutorExplainResponse:
        """
        Parses optional tag modifier from query, retrieves relevant legal provisions,
        and generates the requested format (full, summary, points, quotes, example, punishment).
        """
        clean_query, mode = self._parse_query_tag(query)
        logger.info(f"TutorChain.explain | mode={mode} | query='{clean_query[:60]}'")

        context_str, raw_docs = self._retrieve_context(
            query=clean_query,
            k=DEFAULT_TOP_K,
            act_name=act_name,
        )

        messages = [
            SystemMessage(content=get_tutor_system_prompt(language=language, mode=mode)),
            get_tutor_human_message(query=clean_query, context=context_str),
        ]

        try:
            response = await self.llm.ainvoke(messages)
            raw_content = response.content
            if isinstance(raw_content, list):
                raw_content = "".join(
                    part.get("text", "") if isinstance(part, dict) else str(part)
                    for part in raw_content
                )
        except Exception as e:
            logger.error(f"Gemini API call failed in TutorChain: {e}")
            raise RuntimeError(f"LLM call failed: {e}") from e

        try:
            data = self._parse_json_response(raw_content)
        except Exception as e:
            logger.error(f"Failed to parse TutorChain JSON: {e} | raw={raw_content[:200]}")
            raise ValueError(f"Failed to parse AI response as JSON: {e}") from e

        result = TutorExplainResponse(
            mode=mode,
            topic=data.get("topic", clean_query),
            act_name=data.get("act_name", act_name or "Indian Law"),
            summary=data.get("summary") if mode == "summary" else None,
            points=data.get("points") if mode == "points" else None,
            full_explanation=data.get("full_explanation") if mode == "full" else None,
            keywords=data.get("keywords") if mode == "full" else None,
            official_quotes=data.get("official_quotes") if mode in ("full", "quotes") else None,
            punishment_and_bail=data.get("punishment_and_bail") if mode in ("full", "punishment") else None,
            real_world_example=data.get("real_world_example") if mode in ("full", "example") else None,
            source_citations=self._extract_citations(raw_docs),
        )

        if include_audio:
            spoken_body = (
                result.summary
                or (" ".join(result.points) if result.points else None)
                or (" ".join(result.official_quotes) if mode == "quotes" and result.official_quotes else None)
                or result.punishment_and_bail
                or result.real_world_example
                or result.full_explanation
                or ""
            )
            spoken_text = f"{result.topic} under {result.act_name}. {spoken_body}"
            result.audio_url = (
                f"/api/v1/audio/synthesize?text={quote(spoken_text[:1000])}&language={language}"
            )

        return result


_tutor_chain_instance: Optional[TutorChain] = None


def get_tutor_chain() -> TutorChain:
    """Returns a module-level singleton TutorChain instance."""
    global _tutor_chain_instance
    if _tutor_chain_instance is None:
        _tutor_chain_instance = TutorChain()
    return _tutor_chain_instance
