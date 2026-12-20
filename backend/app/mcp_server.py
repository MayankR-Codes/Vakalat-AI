"""Read-only Vakalat research tools. Run with python -m backend.app.mcp_server."""
import logging
import re
from functools import lru_cache

from anyio import to_thread
from langchain_core.documents import Document
from mcp.server.fastmcp import FastMCP

from .services.law_mapper import lookup_law_mapping
from .services.vector_store import VectorStoreService

server = FastMCP("Vakalat legal research")
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _store() -> VectorStoreService:
    return VectorStoreService()


def _exact_section_lookup(
    store: VectorStoreService,
    section_num: str,
    act_name: str | None = None,
) -> list[Document]:
    """
    Performs exact substring matching in ChromaDB for a requested section number
    so vector similarity never confuses e.g. Section 304 with Section 117.
    """
    if not section_num:
        return []

    col = store.get_vector_store()._collection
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


def _search(query: str, act_name: str, section: str) -> dict[str, list[dict[str, str]]]:
    if not query.strip() or len(query) > 4000:
        raise ValueError("Supply a search query between 1 and 4000 characters.")
    if section and not re.fullmatch(r"[0-9]{1,5}[a-zA-Z]?", section):
        raise ValueError("Supply a base section number, for example 318 or 65B.")
    store = _store()
    exact = _exact_section_lookup(store, section, act_name or None)
    similar = store.similarity_search(query, k=5, filter_dict={"act_name": act_name} if act_name else None)
    passages = []
    seen = set()
    for doc in exact + similar:
        if doc.page_content in seen:
            continue
        seen.add(doc.page_content)
        passages.append({
            "text": doc.page_content,
            "act_name": doc.metadata.get("act_name", "Unknown Act"),
            "pages": str(doc.metadata.get("pages") or doc.metadata.get("page") or "N/A"),
        })
        if len(passages) == 5:
            break
    return {"passages": passages}


@server.tool()
async def search_acts(query: str, act_name: str = "", section: str = "") -> dict[str, list[dict[str, str]]]:
    """Search the indexed Indian Acts for source passages and pages. Use English keywords.
    Optionally filter by indexed Act name (e.g. BNS) and prioritize a base section number."""
    return await to_thread.run_sync(_search, query, act_name.strip(), section.strip())


@server.tool()
def map_law_section(act: str, section: str) -> dict[str, list[dict[str, str]]]:
    """Find old and new section labels in the curated IPC/CrPC/IEA to BNS/BNSS/BNSA mapping."""
    return {"mappings": lookup_law_mapping(act=act, section=section)}


if __name__ == "__main__":
    # Load native embedding libraries before the stdio reader starts on Windows.
    _store().get_vector_store()
    server.run(transport="stdio")
