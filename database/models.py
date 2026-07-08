"""
database/models.py
-------------------
Lightweight typed data classes mapping to database rows.

We deliberately avoid a heavyweight ORM (SQLAlchemy, etc.) per the
architecture's preference for a thin, auditable query layer directly
over `sqlite3`. These dataclasses exist purely for type safety and
readability when passing rows between the database and auth/app layers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class AdminUser:
    """Represents a row in `admin_info`."""

    admin_id: int
    full_name: str
    email: str
    password_hash: str
    role: str
    is_active: bool
    failed_attempts: int
    locked_until: Optional[str]
    created_at: str
    updated_at: str

    @staticmethod
    def from_row(row) -> "AdminUser":
        """Build an AdminUser from a sqlite3.Row."""
        return AdminUser(
            admin_id=row["admin_id"],
            full_name=row["full_name"],
            email=row["email"],
            password_hash=row["password_hash"],
            role=row["role"],
            is_active=bool(row["is_active"]),
            failed_attempts=row["failed_attempts"],
            locked_until=row["locked_until"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


@dataclass(frozen=True)
class SessionRecord:
    """Represents a row in `sessions`."""

    session_id: str
    admin_id: int
    created_at: str
    expires_at: str
    revoked: bool

    @staticmethod
    def from_row(row) -> "SessionRecord":
        return SessionRecord(
            session_id=row["session_id"],
            admin_id=row["admin_id"],
            created_at=row["created_at"],
            expires_at=row["expires_at"],
            revoked=bool(row["revoked"]),
        )


@dataclass(frozen=True)
class ConversationLogEntry:
    """Represents a row in `conversation_logs`."""

    log_id: int
    admin_id: int
    conversation_id: str
    role: str
    message: str
    created_at: str

    @staticmethod
    def from_row(row) -> "ConversationLogEntry":
        return ConversationLogEntry(
            log_id=row["log_id"],
            admin_id=row["admin_id"],
            conversation_id=row["conversation_id"],
            role=row["role"],
            message=row["message"],
            created_at=row["created_at"],
        )


@dataclass(frozen=True)
class KnowledgeBaseEntry:
    """Represents a row in `knowledge_base`."""

    kb_id: int
    category: str
    title: str
    content: str
    source_url: Optional[str]
    scraped_at: str

    @staticmethod
    def from_row(row) -> "KnowledgeBaseEntry":
        return KnowledgeBaseEntry(
            kb_id=row["kb_id"],
            category=row["category"],
            title=row["title"],
            content=row["content"],
            source_url=row["source_url"],
            scraped_at=row["scraped_at"],
        )
