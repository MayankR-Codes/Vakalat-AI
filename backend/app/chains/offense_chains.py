"""
Vakalat AI — Offense Identification RAG Chain
==============================================
The core AI pipeline for Phase 1 / Version 1.

Flow:
    User query
        │
        ▼
    ChromaDB similarity search (top-k legal chunks)
        │
        ▼
    Build prompt (system prompt + retrieved context + query)
        │
        ▼
    Google Gemini 2.5 Flash (LangChain ChatGoogleGenerativeAI)
        │
        ▼
    Parse JSON → OffenseIdentifyResponse (Pydantic v2)
        │
        ▼
    Attach source citations → return

Usage:
    chain = OffenseChain()
    result = await chain.identify(query="Someone snatched my phone", language="en")
"""

import json
import logging
from typing import Optional

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage

from ..config import GOOGLE_API_KEY, GEMINI_MODEL
from ..models.offense import OffenseIdentifyResponse, LegalSection
from ..prompts.offense_prompts import get_system_prompt, get_human_message
from ..services.vector_store import VectorStoreService

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

DEFAULT_TOP_K       = 5     # Number of ChromaDB chunks to retrieve per query
# GEMINI_MODEL imported from config
GEMINI_TEMPERATURE  = 0.1   # Low temperature = more deterministic legal answers


# ─────────────────────────────────────────────────────────────────────────────
# OFFENSE CHAIN
# ─────────────────────────────────────────────────────────────────────────────

class OffenseChain:
    """
    RAG chain that identifies Indian law offenses from a citizen's
    plain-language incident description.

    Combines:
        - ChromaDB vector retrieval (26 Indian Acts)
        - Google Gemini 2.5 Flash (via LangChain)
        - Pydantic v2 response validation

    Instantiate once at app startup and reuse (singleton pattern).
    """

    def __init__(self):
        # Validate API key early so we get a clear error at startup
        if not GOOGLE_API_KEY:
            raise EnvironmentError(
                "GOOGLE_API_KEY is not set. "
                "Add it to your .env file to use Gemini."
            )

        # LangChain Gemini LLM
        self.llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            google_api_key=GOOGLE_API_KEY,
            temperature=GEMINI_TEMPERATURE,
            convert_system_message_to_human=False,
        )

        # ChromaDB vector store service (reuses existing Phase 0 service)
        self.vector_service = VectorStoreService()

        logger.info(
            f"OffenseChain initialised | model={GEMINI_MODEL} | "
            f"collection={self.vector_service.collection_name}"
        )


    # ── Private Helpers ───────────────────────────────────────────────────────

    def _retrieve_context(
        self,
        query: str,
        k: int = DEFAULT_TOP_K,
        filter_act: Optional[str] = None,
    ) -> tuple[str, list]:
        """
        Searches ChromaDB for the top-k most relevant legal chunks.

        Returns:
            context_str : Formatted string of all retrieved chunks (for the prompt).
            raw_docs    : Raw LangChain Document objects (for source citations).
        """
        filter_dict = {"act_name": filter_act} if filter_act else None

        raw_docs = self.vector_service.similarity_search(
            query=query,
            k=k,
            filter_dict=filter_dict,
        )

        if not raw_docs:
            logger.warning(f"No ChromaDB results for query: '{query[:60]}'")
            return "No relevant legal context found in the database.", []

        # Format retrieved chunks into a readable context block for the prompt
        context_parts = []
        for doc in raw_docs:
            act_name = doc.metadata.get("act_name", "Unknown Act")
            pages    = doc.metadata.get("pages", "N/A")
            context_parts.append(
                f"--- [{act_name}] (Pages: {pages}) ---\n{doc.page_content}"
            )

        return "\n\n".join(context_parts), raw_docs


    def _build_source_citations(self, raw_docs: list) -> list[str]:
        """
        Builds human-readable source citations from retrieved ChromaDB documents.
        Example output: ["BNS (Pages 79,80)", "POCSO Act (Pages 12,13)"]
        """
        seen = set()
        citations = []
        for doc in raw_docs:
            act_name = doc.metadata.get("act_name", "Unknown")
            pages    = doc.metadata.get("pages", "N/A")
            citation = f"{act_name} (Pages {pages})"
            if citation not in seen:
                seen.add(citation)
                citations.append(citation)
        return citations


    def _parse_gemini_response(self, raw_text: str) -> dict:
        """
        Parses Gemini's raw text output into a Python dict.
        Handles cases where Gemini wraps JSON in markdown code fences.
        """
        text = raw_text.strip()

        # Strip markdown code fences if present (```json ... ```)
        if text.startswith("```"):
            lines = text.split("\n")
            # Remove first line (```json or ```) and last line (```)
            lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()

        return json.loads(text)


    def _dict_to_response(
        self,
        data: dict,
        source_citations: list[str],
        audio_url: Optional[str] = None,
    ) -> OffenseIdentifyResponse:
        """
        Converts the parsed Gemini JSON dict into a validated
        OffenseIdentifyResponse Pydantic model.

        Attaches source_citations and optional audio_url.
        """
        # Parse sections list into LegalSection models
        sections = [
            LegalSection(
                section_number=s.get("section_number", "Unknown"),
                section_title=s.get("section_title", "Unknown"),
                punishment=s.get("punishment", "Not specified"),
                is_bailable=s.get("is_bailable"),
                is_cognizable=s.get("is_cognizable"),
            )
            for s in data.get("sections", [])
        ]

        # Clamp confidence_score between 0.0 and 1.0 defensively
        confidence = float(data.get("confidence_score", 0.5))
        confidence = max(0.0, min(1.0, confidence))

        return OffenseIdentifyResponse(
            primary_offense=data.get("primary_offense", "Unknown Offense"),
            primary_act=data.get("primary_act", "Unknown Act"),
            sections=sections,
            plain_explanation=data.get("plain_explanation", ""),
            recommended_action=data.get("recommended_action", ""),
            confidence_score=confidence,
            source_citations=source_citations,
            audio_url=audio_url,
        )


    # ── Public API ────────────────────────────────────────────────────────────

    async def identify(
        self,
        query: str,
        language: str = "en",
        filter_act: Optional[str] = None,
        audio_url: Optional[str] = None,
    ) -> OffenseIdentifyResponse:
        """
        Main entry point. Runs the full RAG pipeline asynchronously.

        Args:
            query      : Citizen's plain-language description of the incident.
            language   : 'en' (English) or 'hi' (Hindi). Default 'en'.
            filter_act : Optional Act name to restrict retrieval scope.
            audio_url  : Optional URL to a pre-generated TTS audio file.

        Returns:
            OffenseIdentifyResponse — fully validated Pydantic model.

        Raises:
            ValueError  : If Gemini returns unparseable JSON.
            RuntimeError: If the LLM call fails.
        """
        logger.info(
            f"OffenseChain.identify | lang={language} | "
            f"filter={filter_act} | query='{query[:60]}...'"
        )

        # Step 1: Retrieve relevant legal context from ChromaDB
        context_str, raw_docs = self._retrieve_context(
            query=query,
            k=DEFAULT_TOP_K,
            filter_act=filter_act,
        )
        logger.info(f"Retrieved {len(raw_docs)} chunks from ChromaDB.")

        # Step 2: Build source citations before calling LLM
        source_citations = self._build_source_citations(raw_docs)

        # Step 3: Build prompt messages
        system_prompt = get_system_prompt(language=language)
        human_message = get_human_message(
            query=query,
            context=context_str,
            language=language,
        )

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_message),
        ]

        # Step 4: Call Gemini
        try:
            response = await self.llm.ainvoke(messages)
            raw_text = response.content
            logger.debug(f"Gemini raw response (first 200 chars): {raw_text[:200]}")
        except Exception as e:
            logger.error(f"Gemini API call failed: {e}")
            raise RuntimeError(f"LLM call failed: {e}") from e

        # Step 5: Parse JSON from Gemini's response
        try:
            data = self._parse_gemini_response(raw_text)
        except json.JSONDecodeError as e:
            logger.error(f"JSON parse failed. Raw output: {raw_text[:400]}")
            raise ValueError(
                f"Gemini returned invalid JSON: {e}. "
                f"Raw output preview: {raw_text[:200]}"
            ) from e

        # Step 6: Validate and return structured response
        result = self._dict_to_response(
            data=data,
            source_citations=source_citations,
            audio_url=audio_url,
        )

        logger.info(
            f"Offense identified: '{result.primary_offense}' | "
            f"Act: '{result.primary_act}' | "
            f"Confidence: {result.confidence_score:.2f}"
        )

        return result


# ─────────────────────────────────────────────────────────────────────────────
# SINGLETON FACTORY
# Use this in the API routers — avoids re-initialising the LLM on every request.
# ─────────────────────────────────────────────────────────────────────────────

_offense_chain_instance: Optional[OffenseChain] = None


def get_offense_chain() -> OffenseChain:
    """
    Returns a module-level singleton OffenseChain instance.
    Initialises on first call, reuses on subsequent calls.

    Usage in FastAPI routers:
        chain = get_offense_chain()
        result = await chain.identify(query=request.query, language=request.language)
    """
    global _offense_chain_instance
    if _offense_chain_instance is None:
        _offense_chain_instance = OffenseChain()
    return _offense_chain_instance