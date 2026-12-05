"""
Vakalat AI — Law Tutor RAG Chain
=================================
Core AI pipeline for Sprint 2.2 (Law Explainer AI).
Retrieves relevant legal text from ChromaDB (with exact section-number & Act matching)
and generates structured study notes based on optional tag modifiers:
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

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from ..config import GEMINI_MODEL, GOOGLE_API_KEY
from ..models.offense import CitationDetail
from ..models.tutor import TutorExplainResponse
from ..prompts.tutor_prompts import get_tutor_human_message, get_tutor_system_prompt
from ..services.law_mapper import lookup_law_mapping, resolve_legacy_to_new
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

ACT_ALIASES = [
    ("bharatiya nagarik suraksha", "BNSS"),
    ("bnss", "BNSS"),
    ("bharatiya sakshya", "BNSA"),
    ("bnsa", "BNSA"),
    ("bharatiya nyaya sanhita", "BNS"),
    ("bns", "BNS"),
    ("information technology", "IT ACT"),
    ("it act", "IT ACT"),
    ("pocso", "POCSO ACT"),
    ("ndps", "NDPS ACT"),
    ("motor vehicle", "Motor Vehicle ACT"),
    ("arms act", "ARMS ACT"),
    ("dowry", "Dowry Prohibition ACT"),
    ("domestic violence", "Protection Of Women From Domestic Violence Act, 2005"),
    ("cgst", "CGST Act"),
    ("income tax", "Income Tax Act"),
    ("companies act", "Companies Act"),
    ("constitution", "Constitution Of India"),
    ("consumer protection", "Consumer Protection Act"),
    ("copyright", "Copyright Act"),
    ("data protection", "Digital Personal Data Protection Act"),
]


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

    @staticmethod
    def _extract_section_and_act(query: str) -> tuple[str, Optional[str]]:
        """
        Extracts explicit section number (e.g. '304') and Act name (e.g. 'BNS') from query.
        """
        sec_match = re.search(
            r"(?:section|sec\.?|s\.?|धारा)\s*(\d+[a-zA-Z]*)",
            query,
            re.IGNORECASE,
        )
        requested_section = sec_match.group(1) if sec_match else ""

        q_lower = query.lower()
        inferred_act = None
        for keyword, act_val in ACT_ALIASES:
            if re.search(rf"\b{re.escape(keyword)}\b", q_lower):
                inferred_act = act_val
                break

        return requested_section, inferred_act

    def _exact_section_lookup(
        self,
        section_num: str,
        act_name: Optional[str] = None,
    ) -> list[Document]:
        """
        Performs exact substring matching in ChromaDB for a requested section number
        so vector similarity never confuses e.g. Section 304 with Section 117.
        """
        if not section_num:
            return []

        col = self.vector_service.get_vector_store()._collection
        where_clause = {"act_name": act_name} if act_name else None
        patterns = [f"{section_num}.", f"Section {section_num}", f"{section_num} ("]

        found_docs: list[Document] = []
        seen_texts: set[str] = set()

        for pattern in patterns:
            try:
                kwargs = {
                    "where_document": {"$contains": pattern},
                    "limit": 4,
                    "include": ["documents", "metadatas"],
                }
                if where_clause:
                    kwargs["where"] = where_clause
                res = col.get(**kwargs)
                for doc_text, meta in zip(res.get("documents") or [], res.get("metadatas") or []):
                    if doc_text and doc_text not in seen_texts:
                        seen_texts.add(doc_text)
                        found_docs.append(Document(page_content=doc_text, metadata=meta or {}))
            except Exception as e:
                logger.warning(f"Exact section lookup failed for pattern '{pattern}': {e}")

            if len(found_docs) >= 3:
                break

        return found_docs

    def _retrieve_context(
        self,
        query: str,
        k: int = DEFAULT_TOP_K,
        act_name: Optional[str] = None,
        requested_section: str = "",
    ) -> tuple[str, list]:
        exact_docs = self._exact_section_lookup(requested_section, act_name=act_name)

        filter_dict = {"act_name": act_name} if act_name else None
        sim_docs = self.vector_service.similarity_search(
            query=query,
            k=k,
            filter_dict=filter_dict,
        )

        # Merge exact section matches first, then fill with semantic matches
        merged_docs: list[Document] = []
        seen = set()
        for doc in exact_docs + sim_docs:
            key = doc.page_content[:120]
            if key not in seen:
                seen.add(key)
                merged_docs.append(doc)
            if len(merged_docs) >= k:
                break

        if not merged_docs:
            return "No specific legal text found in database.", []

        chunks = []
        for idx, doc in enumerate(merged_docs, 1):
            meta = doc.metadata or {}
            act = meta.get("act_name", "Unknown Act")
            page = meta.get("pages") or meta.get("page") or "N/A"
            chunks.append(f"[{idx}] {act} (Pages {page}):\n{doc.page_content}")

        return "\n\n".join(chunks), merged_docs

    @staticmethod
    def _extract_citations(raw_docs: list) -> list[str]:
        citations = []
        seen = set()
        for doc in raw_docs:
            meta = doc.metadata or {}
            act = meta.get("act_name", "Unknown Act")
            page = meta.get("pages") or meta.get("page") or "N/A"
            label = f"{act} (Pages {page})"
            if label not in seen:
                seen.add(label)
                citations.append(label)
        return citations

    @staticmethod
    def _build_citation_details(raw_docs: list) -> list[CitationDetail]:
        details = []
        seen = set()
        for doc in raw_docs:
            meta = doc.metadata or {}
            act = str(meta.get("act_name", "Unknown Act"))
            pages = str(meta.get("pages") or meta.get("page") or "N/A")
            label = f"{act} (Pages {pages})"
            excerpt = (doc.page_content or "").strip()
            key = (label, excerpt[:80])
            if excerpt and key not in seen:
                seen.add(key)
                details.append(
                    CitationDetail(
                        label=label,
                        act_name=act,
                        pages=pages,
                        excerpt=excerpt,
                    )
                )
        return details

    @staticmethod
    def _parse_json_response(raw_text: str) -> dict:
        cleaned = raw_text.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        return json.loads(cleaned)

    async def _to_english_query(self, query: str) -> str:
        try:
            prompt = (
                "Translate this legal question to concise English keywords for Indian law search. "
                "Return ONLY the English text.\n\n" + query
            )
            resp = await self.llm.ainvoke([HumanMessage(content=prompt)])
            text = (
                "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in resp.content)
                if isinstance(resp.content, list)
                else str(resp.content)
            ).strip()
            return text or query
        except Exception:
            return query

    async def explain(
        self,
        query: str,
        act_name: Optional[str] = None,
        language: str = "en",
        include_audio: bool = True,
    ) -> TutorExplainResponse:
        """
        Parses optional tag modifier from query, maps legacy IPC/CrPC/IEA references
        to BNS/BNSS/BNSA if needed, retrieves relevant legal provisions
        (prioritizing exact section match), and generates the requested format.
        """
        clean_query, mode = self._parse_query_tag(query)
        requested_section, inferred_act = self._extract_section_and_act(clean_query)
        effective_act = act_name or inferred_act

        # Old Law <-> New Law Mapper resolution (e.g. IPC 420 -> BNS 318)
        legacy_entry = resolve_legacy_to_new(clean_query)
        search_query = clean_query
        if legacy_entry:
            effective_act = act_name or legacy_entry.new_act
            requested_section = re.sub(r"\(.*?\)", "", legacy_entry.new_section).strip()
            search_query = f"{clean_query} ({legacy_entry.new_label}: {legacy_entry.title})"
        elif any(ord(c) > 127 for c in clean_query) or language in ("hi", "hinglish"):
            search_query = await self._to_english_query(clean_query)

        logger.info(
            f"TutorChain.explain | mode={mode} | section={requested_section or 'none'} "
            f"| act={effective_act or 'all'} | query='{clean_query[:60]}'"
        )

        context_str, raw_docs = self._retrieve_context(
            query=search_query,
            k=DEFAULT_TOP_K,
            act_name=effective_act,
            requested_section=requested_section,
        )

        messages = [
            SystemMessage(content=get_tutor_system_prompt(language=language, mode=mode)),
            get_tutor_human_message(
                query=clean_query,
                context=context_str,
                requested_section=requested_section,
            ),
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

        if data.get("is_legal_topic") is False or data.get("act_name") == "None":
            msg = data.get(
                "message",
                "This question is not related to this model. Vakalat AI Law Tutor only answers questions about Indian laws, Acts, sections, and legal concepts.",
            )
            return TutorExplainResponse(
                mode="out_of_scope",
                topic=data.get("topic", "Out of Scope — Not a Legal Question"),
                act_name="None",
                new_law_section=None,
                old_law_equivalent=None,
                summary=msg,
                source_citations=[],
                citation_details=[],
                audio_url=None,
            )

        if legacy_entry:
            new_sec_label = legacy_entry.new_label
            old_equiv = f"{legacy_entry.old_label} ({legacy_entry.title})"
        else:
            new_sec_label = (
                f"{effective_act} Section {requested_section}"
                if effective_act and requested_section
                else data.get("new_law_section")
            )
            old_equiv = data.get("old_law_equivalent")
            if not old_equiv and requested_section and effective_act in ("BNS", "BNSS", "BNSA"):
                mapped = lookup_law_mapping(act=effective_act, section=requested_section)
                if mapped:
                    old_equiv = f"{mapped[0]['old_label']} ({mapped[0]['title']})"

        result = TutorExplainResponse(
            mode=mode,
            topic=data.get("topic", clean_query),
            act_name=data.get("act_name", effective_act or "Indian Law"),
            new_law_section=new_sec_label,
            old_law_equivalent=old_equiv,
            summary=data.get("summary") if mode == "summary" else None,
            points=data.get("points") if mode == "points" else None,
            full_explanation=data.get("full_explanation") if mode == "full" else None,
            keywords=data.get("keywords") if mode == "full" else None,
            official_quotes=data.get("official_quotes") if mode in ("full", "quotes") else None,
            punishment_and_bail=data.get("punishment_and_bail") if mode in ("full", "punishment") else None,
            real_world_example=data.get("real_world_example") if mode in ("full", "example") else None,
            source_citations=self._extract_citations(raw_docs),
            citation_details=self._build_citation_details(raw_docs),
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
