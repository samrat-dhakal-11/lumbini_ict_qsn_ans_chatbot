"""
auth/middleware.py
--------------------
Session-guard middleware.

This layer issues, validates, and revokes opaque session tokens backed
by the `sessions` table, providing a guard in front of the Streamlit
chat interface (`app/main.py`). Streamlit's own `st.session_state` is
per-browser-tab and per-process, so we back it with a persisted
session record to support expiry, revocation (logout), and auditability.
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from config.settings import settings
from database import queries
from database.models import AdminUser, SessionRecord

logger = logging.getLogger(__name__)


class SessionError(Exception):
    """Raised when a session is missing, expired, or revoked."""


def issue_session(admin: AdminUser) -> str:
    """
    Create and persist a new session for an authenticated admin.

    Args:
        admin: The admin user who just successfully authenticated.

    Returns:
        The opaque session_id token to store in the client's
        `st.session_state`.
    """
    session_id = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.SESSION_TTL_MINUTES
    )
    queries.create_session(session_id, admin.admin_id, expires_at.isoformat())
    logger.info("Session issued for admin_id=%s", admin.admin_id)
    return session_id


def validate_session(session_id: Optional[str]) -> AdminUser:
    """
    Verify a session token is present, unexpired, and unrevoked, and
    resolve it to the owning AdminUser.

    Args:
        session_id: Token retrieved from `st.session_state`.

    Returns:
        The AdminUser associated with a valid session.

    Raises:
        SessionError: If the token is missing, unknown, expired, or revoked.
    """
    if not session_id:
        raise SessionError("No active session. Please log in.")

    record: Optional[SessionRecord] = queries.get_session(session_id)
    if record is None:
        raise SessionError("Session not found. Please log in again.")

    if record.revoked:
        raise SessionError("Session has been revoked. Please log in again.")

    expires_at_dt = datetime.fromisoformat(record.expires_at)
    if expires_at_dt.tzinfo is None:
        expires_at_dt = expires_at_dt.replace(tzinfo=timezone.utc)

    if datetime.now(timezone.utc) > expires_at_dt:
        raise SessionError("Session expired. Please log in again.")

    admin = queries.get_admin_by_id(record.admin_id)
    if admin is None or not admin.is_active:
        raise SessionError("Account no longer active. Please contact an administrator.")

    return admin


def logout(session_id: Optional[str]) -> None:
    """
    Revoke a session token, effectively logging the user out.

    Safe to call even if session_id is None/invalid.
    """
    if session_id:
        queries.revoke_session(session_id)
        logger.info("Session revoked: %s...", session_id[:8])
