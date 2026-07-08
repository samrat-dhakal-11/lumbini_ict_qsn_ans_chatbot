"""
database/queries.py
--------------------
All SQL access for the application goes through this module.
Every statement is parameterized (never string-interpolated) to
eliminate SQL injection risk.
"""

from __future__ import annotations

import logging
import sqlite3
from typing import List, Optional

from database.db_setup import get_connection
from database.models import (
    AdminUser,
    ConversationLogEntry,
    KnowledgeBaseEntry,
    SessionRecord,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# admin_info queries
# ---------------------------------------------------------------------------

def create_admin(
    full_name: str, email: str, password_hash: str, role: str = "staff"
) -> int:
    """
    Insert a new admin user.

    Args:
        full_name: Display name.
        email: Unique, pre-validated email address.
        password_hash: Bcrypt hash string (already hashed by auth layer).
        role: One of 'super_admin', 'admin', 'staff'.

    Returns:
        The new admin_id.

    Raises:
        sqlite3.IntegrityError: If the email already exists.
    """
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO admin_info (full_name, email, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            (full_name, email, password_hash, role),
        )
        return cursor.lastrowid


def get_admin_by_email(email: str) -> Optional[AdminUser]:
    """Fetch a single admin by email, or None if not found."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM admin_info WHERE email = ?", (email,)
        ).fetchone()
        return AdminUser.from_row(row) if row else None


def get_admin_by_id(admin_id: int) -> Optional[AdminUser]:
    """Fetch a single admin by primary key, or None if not found."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM admin_info WHERE admin_id = ?", (admin_id,)
        ).fetchone()
        return AdminUser.from_row(row) if row else None


def increment_failed_attempts(admin_id: int) -> None:
    """Increment the failed_attempts counter for rate-limiting/lockout logic."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE admin_info
            SET failed_attempts = failed_attempts + 1,
                updated_at = datetime('now')
            WHERE admin_id = ?
            """,
            (admin_id,),
        )


def reset_failed_attempts(admin_id: int) -> None:
    """Reset failed_attempts to 0 after a successful login."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE admin_info
            SET failed_attempts = 0, locked_until = NULL, updated_at = datetime('now')
            WHERE admin_id = ?
            """,
            (admin_id,),
        )


def set_lockout(admin_id: int, locked_until_iso: str) -> None:
    """Set a lockout timestamp on an admin account after repeated failures."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE admin_info
            SET locked_until = ?, updated_at = datetime('now')
            WHERE admin_id = ?
            """,
            (locked_until_iso, admin_id),
        )


# ---------------------------------------------------------------------------
# sessions queries
# ---------------------------------------------------------------------------

def create_session(session_id: str, admin_id: int, expires_at_iso: str) -> None:
    """Persist a new server-side session record."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO sessions (session_id, admin_id, expires_at)
            VALUES (?, ?, ?)
            """,
            (session_id, admin_id, expires_at_iso),
        )


def get_session(session_id: str) -> Optional[SessionRecord]:
    """Fetch a session record by its opaque token."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
        return SessionRecord.from_row(row) if row else None


def revoke_session(session_id: str) -> None:
    """Mark a session as revoked (used on logout)."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE sessions SET revoked = 1 WHERE session_id = ?", (session_id,)
        )


# ---------------------------------------------------------------------------
# conversation_logs queries
# ---------------------------------------------------------------------------

def log_conversation_turn(
    admin_id: int, conversation_id: str, role: str, message: str
) -> None:
    """
    Append a single chat turn to the telemetry log.

    Args:
        admin_id: The authenticated user this turn belongs to.
        conversation_id: Groups turns into a single chat session.
        role: 'user', 'assistant', or 'system'.
        message: The raw text content of the turn.
    """
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO conversation_logs (admin_id, conversation_id, role, message)
            VALUES (?, ?, ?, ?)
            """,
            (admin_id, conversation_id, role, message),
        )


def get_conversation_history(
    conversation_id: str, limit: int = 200
) -> List[ConversationLogEntry]:
    """Retrieve turns for a given conversation, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM conversation_logs
            WHERE conversation_id = ?
            ORDER BY log_id ASC
            LIMIT ?
            """,
            (conversation_id, limit),
        ).fetchall()
        return [ConversationLogEntry.from_row(r) for r in rows]


def get_conversation_summaries(admin_id: int, limit: int = 50) -> List[dict]:
    """
    List this admin's past conversations, most recent first, each
    summarized by its first user message (used as a title) and the
    timestamp of its last turn.

    Args:
        admin_id: The authenticated user whose conversations to list.
        limit: Maximum number of conversations to return.

    Returns:
        A list of dicts: {conversation_id, title, last_message_at, turn_count}.
    """
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                conversation_id,
                MIN(CASE WHEN role = 'user' THEN message END) AS first_user_message,
                MAX(created_at) AS last_message_at,
                COUNT(*) AS turn_count
            FROM conversation_logs
            WHERE admin_id = ?
            GROUP BY conversation_id
            ORDER BY last_message_at DESC
            LIMIT ?
            """,
            (admin_id, limit),
        ).fetchall()

        summaries = []
        for row in rows:
            title = (row["first_user_message"] or "New conversation").strip()
            if len(title) > 48:
                title = title[:45] + "..."
            summaries.append(
                {
                    "conversation_id": row["conversation_id"],
                    "title": title,
                    "last_message_at": row["last_message_at"],
                    "turn_count": row["turn_count"],
                }
            )
        return summaries


# ---------------------------------------------------------------------------
# knowledge_base queries
# ---------------------------------------------------------------------------

def upsert_knowledge_entry(
    category: str, title: str, content: str, source_url: Optional[str] = None
) -> int:
    """Insert a normalized knowledge base entry produced by the data pipeline."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO knowledge_base (category, title, content, source_url)
            VALUES (?, ?, ?, ?)
            """,
            (category, title, content, source_url),
        )
        return cursor.lastrowid


def search_knowledge_base(keyword: str, limit: int = 10) -> List[KnowledgeBaseEntry]:
    """
    Simple keyword search over title/content (LIKE-based).

    For production-scale semantic search, this should be swapped for an
    embeddings-backed vector store, but LIKE search is a reasonable,
    dependency-free baseline for an institutional FAQ corpus.
    """
    pattern = f"%{keyword}%"
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM knowledge_base
            WHERE title LIKE ? OR content LIKE ?
            ORDER BY scraped_at DESC
            LIMIT ?
            """,
            (pattern, pattern, limit),
        ).fetchall()
        return [KnowledgeBaseEntry.from_row(r) for r in rows]
