"""
app/llm_engine.py
--------------------
Retrieval-augmented answer generation for the chatbot.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional

from config.settings import settings
from database import queries
from database.models import KnowledgeBaseEntry

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are the official Q&A assistant for Lumbini International College "
    "of Information Technology (LICT). Answer ONLY using the CONTEXT "
    "provided below (local knowledge base and/or web search results). "
    "If the context does not contain the answer, say you don't have that "
    "information yet and suggest the user check https://lict.edu.np/ or "
    "contact the college directly. Be concise, factual, and friendly. "
    "Never invent programs, fees, dates, or staff names that are not in "
    "the context."
)


@dataclass
class WebResult:
    """A single Tavily web search result."""
    title: str
    url: str
    snippet: str


def _search_local_kb(question: str, limit: int = 5) -> List[KnowledgeBaseEntry]:
    """Retrieve locally stored knowledge base entries relevant to the question."""
    try:
        return queries.search_knowledge_base(question, limit=limit)
    except Exception:  # noqa: BLE001
        logger.exception("Local knowledge base search failed.")
        return []


def _search_web(question: str, max_results: int = 4) -> List[WebResult]:
    """Query Tavily for live web results."""
    if not settings.TAVILY_API_KEY:
        logger.warning("TAVILY_API_KEY not set. Web search disabled.")
        return []

    try:
        from tavily import TavilyClient

        client = TavilyClient(api_key=settings.TAVILY_API_KEY)
        response = client.search(
            query=f"{question} site:lict.edu.np",
            max_results=max_results,
            search_depth="basic",
        )
        results = response.get("results", [])

        # If site-scoped search is empty, retry without site restriction
        if not results:
            response = client.search(query=question, max_results=max_results)
            results = response.get("results", [])

        return [
            WebResult(
                title=r.get("title", "Untitled"),
                url=r.get("url", ""),
                snippet=r.get("content", "")[:500],
            )
            for r in results
        ]
    except Exception:  # noqa: BLE001
        logger.exception("Tavily web search failed.")
        return []


def _build_context_block(
    kb_entries: List[KnowledgeBaseEntry], web_results: List[WebResult]
) -> str:
    """Assemble retrieved context into a single prompt-ready text block."""
    parts: List[str] = []

    if kb_entries:
        parts.append("### Local Knowledge Base")
        for e in kb_entries:
            parts.append(f"- [{e.category}] {e.title}: {e.content[:400]}")

    if web_results:
        parts.append("\n### Live Web Search (lict.edu.np)")
        for w in web_results:
            parts.append(f"- {w.title} ({w.url}): {w.snippet}")

    if not parts:
        parts.append("No relevant context was found in the knowledge base or web search.")

    return "\n".join(parts)


def _call_groq(system_prompt: str, user_prompt: str) -> str:
    """Call Groq's chat completions endpoint."""
    if not settings.GROQ_API_KEY:
        raise RuntimeError(
            "GROQ_API_KEY is not configured. Set it in your .env file."
        )

    from groq import Groq

    client = Groq(api_key=settings.GROQ_API_KEY)
    completion = client.chat.completions.create(
        model=settings.GROQ_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,
        max_completion_tokens=600,
    )
    return completion.choices[0].message.content


def generate_answer(question: str) -> str:
    """
    Full RAG pipeline: retrieve context, then generate a grounded answer.
    """
    # Check if API keys are configured
    if not settings.GROQ_API_KEY:
        return (
            "⚠️ The AI model is not configured. Please set the GROQ_API_KEY in your .env file. "
            "Until then, I can only provide basic information. Please contact support."
        )
    
    # Check if knowledge base has entries
    try:
        from database.db_setup import get_connection
        with get_connection() as conn:
            count = conn.execute("SELECT COUNT(*) FROM knowledge_base").fetchone()[0]
            if count == 0:
                return (
                    "📚 The knowledge base is currently empty. Please run the scraper to populate it. "
                    "Run: python scripts/run_scraper.py"
                )
    except Exception:
        pass  # Continue anyway
    
    kb_entries = _search_local_kb(question)
    
    # Only search web if local results are thin
    web_results = _search_web(question) if len(kb_entries) < 2 else []

    context_block = _build_context_block(kb_entries, web_results)
    user_prompt = f"CONTEXT:\n{context_block}\n\nQUESTION: {question}"

    try:
        return _call_groq(SYSTEM_PROMPT, user_prompt)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Groq generation failed; falling back to context summary.")
        if kb_entries or web_results:
            return 
                