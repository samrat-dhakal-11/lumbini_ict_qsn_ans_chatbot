"""
data_pipeline/document_parser.py
-----------------------------------
Ingests uploaded documents (PDFs, DOCX, PPTX, etc.) into the local
`knowledge_base` table using LlamaParse for high-quality extraction.

This complements the web scraper: the scraper covers what's published
on lict.edu.np, while this module lets an admin manually upload things
like course PDFs, notices, or scanned circulars that never appear as
clean HTML.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

from config.settings import settings
from database import queries

logger = logging.getLogger(__name__)


class DocumentParsingError(Exception):
    """Raised when LlamaParse is unavailable or a document fails to parse."""


def _get_parser():
    """
    Lazily construct a LlamaParse client.

    Raises:
        DocumentParsingError: If LLAMA_CLOUD_API_KEY is not configured.
    """
    if not settings.LLAMA_CLOUD_API_KEY:
        raise DocumentParsingError(
            "LLAMA_CLOUD_API_KEY is not configured. Set it in your .env "
            "file to enable document parsing."
        )

    from llama_parse import LlamaParse

    return LlamaParse(
        api_key=settings.LLAMA_CLOUD_API_KEY,
        result_type="markdown",
        verbose=False,
    )


def parse_document(file_path: str) -> List[str]:
    """
    Parse a single document into a list of markdown page/section strings.

    Args:
        file_path: Absolute path to a local file (PDF, DOCX, PPTX, etc.).

    Returns:
        A list of extracted text blocks (one per parsed page/section).

    Raises:
        DocumentParsingError: On misconfiguration or parsing failure.
    """
    path = Path(file_path)
    if not path.exists():
        raise DocumentParsingError(f"File not found: {file_path}")

    try:
        parser = _get_parser()
        documents = parser.load_data(str(path))
        return [doc.text for doc in documents if getattr(doc, "text", "").strip()]
    except DocumentParsingError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("LlamaParse failed for %s", file_path)
        raise DocumentParsingError(f"Failed to parse {path.name}: {exc}") from exc


def ingest_document_to_kb(
    file_path: str,
    category: str = "general",
    title_prefix: Optional[str] = None,
) -> int:
    """
    Parse a document and persist each extracted section as a
    `knowledge_base` row.

    Args:
        file_path: Absolute path to the uploaded file.
        category: One of 'program', 'faculty', 'administration', 'general'.
        title_prefix: Optional label prefix (defaults to the filename).

    Returns:
        Number of knowledge_base rows inserted.

    Raises:
        DocumentParsingError: If parsing fails outright.
    """
    path = Path(file_path)
    prefix = title_prefix or path.stem

    sections = parse_document(file_path)
    if not sections:
        logger.warning("No extractable text found in %s", file_path)
        return 0

    inserted = 0
    for i, section_text in enumerate(sections, start=1):
        title = f"{prefix} (section {i})" if len(sections) > 1 else prefix
        try:
            queries.upsert_knowledge_entry(
                category=category,
                title=title,
                content=section_text,
                source_url=f"upload://{path.name}",
            )
            inserted += 1
        except Exception:  # noqa: BLE001
            logger.exception("Failed to persist parsed section %d of %s", i, file_path)

    logger.info("Ingested %d section(s) from %s into knowledge_base.", inserted, path.name)
    return inserted
