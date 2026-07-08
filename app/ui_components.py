"""
app/ui_components.py
-----------------------
Reusable Streamlit UI rendering functions, kept separate from
app/main.py's control flow for readability and testability.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import streamlit as st

from database.models import AdminUser
from database import queries


def inject_custom_css() -> None:
    """Inject a ChatGPT-like clean aesthetic via custom CSS."""
    st.markdown(
        """
        <style>
        .main {
            max-width: 900px;
            margin: 0 auto;
        }
        .chat-bubble-user {
            background-color: #DCF2FF;
            border-radius: 14px;
            padding: 10px 16px;
            margin: 6px 0;
            max-width: 80%;
            margin-left: auto;
            text-align: right;
        }
        .chat-bubble-assistant {
            background-color: #F3F4F6;
            border-radius: 14px;
            padding: 10px 16px;
            margin: 6px 0;
            max-width: 80%;
            margin-right: auto;
            text-align: left;
        }
        .app-header {
            font-size: 1.6rem;
            font-weight: 700;
            padding-bottom: 0.2rem;
        }
        .app-subheader {
            color: #6B7280;
            font-size: 0.95rem;
            padding-bottom: 1rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_login_form() -> tuple[Optional[str], Optional[str], bool]:
    """
    Render the sign-in tab of the auth screen.

    Returns:
        (email, password, submitted) — submitted is True only on the
        exact render where the form's submit button was pressed.
    """
    with st.form("login_form", clear_on_submit=False):
        email = st.text_input("Email", placeholder="you@lict.edu.np", key="login_email")
        password = st.text_input("Password", type="password", key="login_password")
        submitted = st.form_submit_button("Sign in")

    return email, password, submitted


def render_register_form() -> tuple[Optional[str], Optional[str], Optional[str], bool]:
    """
    Render the registration tab of the auth screen.

    New accounts are created with role='staff' (chat access only — no
    document-upload rights, which are reserved for 'admin'/'super_admin'
    and granted manually by an existing admin).

    Returns:
        (full_name, email, password, submitted).
    """
    st.caption("Create a new staff account. An existing admin can upgrade your role later.")
    with st.form("register_form", clear_on_submit=False):
        full_name = st.text_input("Full name", key="register_name")
        email = st.text_input("Email", placeholder="you@lict.edu.np", key="register_email")
        password = st.text_input(
            "Password",
            type="password",
            key="register_password",
            help="At least 8 characters, with letters and digits.",
        )
        confirm_password = st.text_input("Confirm password", type="password", key="register_confirm")
        submitted = st.form_submit_button("Create account")

    if submitted and password != confirm_password:
        st.error("Passwords do not match.")
        submitted = False  # block the caller from proceeding with mismatched passwords

    return full_name, email, password, submitted


def render_auth_screen() -> None:
    """Render the app header shared by both the sign-in and register tabs."""
    st.markdown('<div class="app-header">🎓 Lumbini ICT Q&A Chatbot</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="app-subheader">Sign in or create an account to continue.</div>',
        unsafe_allow_html=True,
    )


def adaptive_greeting(admin: AdminUser) -> str:
    """
    Build a time-of-day and profile-aware greeting.

    Args:
        admin: The authenticated user.

    Returns:
        A friendly greeting string, e.g. "Good morning, Pratiksha 👋".
    """
    hour = datetime.now().hour
    if hour < 12:
        time_greeting = "Good morning"
    elif hour < 17:
        time_greeting = "Good afternoon"
    else:
        time_greeting = "Good evening"

    first_name = admin.full_name.split(" ")[0] if admin.full_name else "there"
    return f"{time_greeting}, {first_name} 👋"


def render_chat_header(admin: AdminUser) -> None:
    """Render the top-of-chat greeting and sign-out control."""
    col1, col2 = st.columns([5, 1])
    with col1:
        st.markdown(f"### {adaptive_greeting(admin)}")
        st.caption(f"Signed in as {admin.email} · Role: {admin.role}")
    with col2:
        st.session_state["_logout_clicked"] = st.button("Sign out")


def render_chat_history() -> None:
    """Render all turns currently stored in session state."""
    from app.state_manager import get_history

    for turn in get_history():
        css_class = "chat-bubble-user" if turn.role == "user" else "chat-bubble-assistant"
        label = "🧑 You" if turn.role == "user" else "🤖 Assistant"
        st.markdown(
            f'<div class="{css_class}"><b>{label}:</b><br>{turn.content}</div>',
            unsafe_allow_html=True,
        )


def render_knowledge_search_results(keyword: str) -> str:
    """
    Generate a grounded chatbot answer for the user's question.

    Delegates to `app.llm_engine.generate_answer`, which retrieves
    context from the local knowledge base (and Tavily web search when
    configured) and generates the final response with Groq's Llama
    models. Falls back gracefully if no LLM provider is configured.

    Args:
        keyword: The user's raw chat message.

    Returns:
        A response string to display as the assistant's reply.
    """
    from app.llm_engine import generate_answer

    return generate_answer(keyword)


def render_history_sidebar(admin: AdminUser) -> None:
    """
    Render a sidebar panel listing this admin's past conversations,
    pulled from `conversation_logs`. Selecting one loads its full
    turn history back into the active chat view; "New chat" starts
    a fresh conversation without deleting any saved history.

    Args:
        admin: The currently authenticated user.
    """
    from app import state_manager

    with st.sidebar:
        st.markdown("### 🕘 Chat history")

        if st.button("➕ New chat", use_container_width=True):
            state_manager.start_new_conversation()
            st.rerun()

        summaries = queries.get_conversation_summaries(admin.admin_id, limit=50)
        if not summaries:
            st.caption("No past conversations yet.")
            return

        active_id = st.session_state.get("conversation_id")
        for s in summaries:
            is_active = s["conversation_id"] == active_id
            label = f"{'💬 ' if is_active else ''}{s['title']}"
            if st.button(label, key=f"history_{s['conversation_id']}", use_container_width=True):
                turns = queries.get_conversation_history(s["conversation_id"])
                chat_turns = [
                    state_manager.ChatTurn(role=t.role, content=t.message) for t in turns
                ]
                state_manager.load_conversation(s["conversation_id"], chat_turns)
                st.rerun()
            st.caption(f"{s['last_message_at']} · {s['turn_count']} turns")


def render_document_upload_panel(admin_role: str) -> None:
    """
    Render a sidebar panel that lets admins/staff upload documents
    (PDFs, DOCX, PPTX, etc.) which are parsed via LlamaParse and loaded
    into the `knowledge_base` table.

    Args:
        admin_role: The current user's role; only 'admin' and
            'super_admin' see this panel (staff have chat-only access).
    """
    if admin_role not in {"admin", "super_admin"}:
        return

    from data_pipeline.document_parser import ingest_document_to_kb, DocumentParsingError
    from pathlib import Path
    import tempfile

    with st.sidebar:
        st.markdown("### 📄 Add a document to the knowledge base")
        category = st.selectbox(
            "Category", ["general", "program", "faculty", "administration"]
        )
        uploaded = st.file_uploader(
            "Upload PDF / DOCX / PPTX", type=["pdf", "docx", "pptx", "txt"]
        )
        if uploaded and st.button("Parse & ingest"):
            with st.spinner("Parsing document with LlamaParse..."):
                try:
                    with tempfile.NamedTemporaryFile(
                        delete=False, suffix=Path(uploaded.name).suffix
                    ) as tmp:
                        tmp.write(uploaded.getbuffer())
                        tmp_path = tmp.name

                    count = ingest_document_to_kb(
                        tmp_path, category=category, title_prefix=uploaded.name
                    )
                    st.success(f"Ingested {count} section(s) from {uploaded.name}.")
                except DocumentParsingError as exc:
                    st.error(str(exc))
