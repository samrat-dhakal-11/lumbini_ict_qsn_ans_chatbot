"""
app/state_manager.py
----------------------
Encapsulates all `st.session_state` interactions so the rest of the UI
code never touches raw session_state keys directly. This keeps state
management centralized and testable.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import List, Optional

import streamlit as st

from database.models import AdminUser


@dataclass
class ChatTurn:
    """A single rendered chat turn."""

    role: str  # 'user' | 'assistant'
    content: str


STATE_KEYS = {
    "session_id": None,
    "admin": None,
    "conversation_id": None,
    "chat_history": [],
    "login_error": None,
    "register_error": None,
    "register_success": None,
}


def init_state() -> None:
    """Initialize all required session_state keys on first run."""
    for key, default in STATE_KEYS.items():
        if key not in st.session_state:
            # Use a fresh mutable default per session, not a shared reference.
            st.session_state[key] = [] if isinstance(default, list) else default


def is_authenticated() -> bool:
    """Return True if a resolved AdminUser is currently attached to state."""
    return st.session_state.get("admin") is not None


def get_current_admin() -> Optional[AdminUser]:
    """Return the currently authenticated AdminUser, if any."""
    return st.session_state.get("admin")


def set_authenticated_session(session_id: str, admin: AdminUser) -> None:
    """Store a validated session token + admin profile, and start a new chat."""
    st.session_state["session_id"] = session_id
    st.session_state["admin"] = admin
    st.session_state["conversation_id"] = str(uuid.uuid4())
    st.session_state["chat_history"] = []
    st.session_state["login_error"] = None


def clear_session() -> None:
    """Wipe all session state on logout."""
    for key, default in STATE_KEYS.items():
        st.session_state[key] = [] if isinstance(default, list) else default


def get_conversation_id() -> str:
    """Return the active conversation_id, creating one if missing."""
    if not st.session_state.get("conversation_id"):
        st.session_state["conversation_id"] = str(uuid.uuid4())
    return st.session_state["conversation_id"]


def append_turn(role: str, content: str) -> None:
    """Append a turn to the in-memory chat history for rendering."""
    history: List[ChatTurn] = st.session_state["chat_history"]
    history.append(ChatTurn(role=role, content=content))


def get_history() -> List[ChatTurn]:
    """Return the current in-memory chat history."""
    return st.session_state.get("chat_history", [])


def start_new_conversation() -> None:
    """Reset to a fresh, empty conversation (does not delete past history in the DB)."""
    st.session_state["conversation_id"] = str(uuid.uuid4())
    st.session_state["chat_history"] = []


def load_conversation(conversation_id: str, turns: List["ChatTurn"]) -> None:
    """
    Switch the active conversation to a previously saved one.

    Args:
        conversation_id: The conversation_id to make active.
        turns: Chat turns (already converted to ChatTurn) to display,
            typically loaded from `conversation_logs` via
            `database.queries.get_conversation_history`.
    """
    st.session_state["conversation_id"] = conversation_id
    st.session_state["chat_history"] = turns
