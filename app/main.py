"""
app/main.py
------------
Streamlit entry point for the Lumbini ICT Q&A Chatbot.

Run with:
    streamlit run app/main.py

Flow:
    1. Initialize DB schema (idempotent) and session state.
    2. If no valid session exists, render the login form and
       authenticate against `admin_info` via the auth layer.
    3. Once authenticated, guard every rerun with the session
       middleware, render the adaptive greeting + chat UI, and log
       every turn to `conversation_logs`.
"""

from __future__ import annotations

import logging

import streamlit as st

from auth import auth_manager, middleware
from database import queries
from database.db_setup import initialize_database
from app import state_manager, ui_components

logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="Lumbini ICT Q&A Chatbot",
    page_icon="🎓",
    layout="centered",
)


def bootstrap() -> None:
    """One-time app bootstrap: ensure DB schema exists and state is ready."""
    try:
        initialize_database()
    except Exception:
        logger.exception("Fatal: could not initialize database.")
        st.error("The application could not connect to its database. Please contact support.")
        st.stop()

    state_manager.init_state()


def guard_session() -> bool:
    """
    Re-validate the session token on every Streamlit rerun.

    Returns:
        True if the current session is valid and the user should see
        the chat UI; False if the login form should be shown instead.
    """
    session_id = st.session_state.get("session_id")
    if not session_id:
        return False

    try:
        admin = middleware.validate_session(session_id)
        st.session_state["admin"] = admin  # keep profile fresh
        return True
    except middleware.SessionError as exc:
        logger.info("Session guard rejected request: %s", exc)
        state_manager.clear_session()
        st.session_state["login_error"] = str(exc)
        return False


def handle_login_view() -> None:
    """Render and process the sign-in / registration tabs."""
    ui_components.inject_custom_css()
    ui_components.render_auth_screen()

    if st.session_state.get("login_error"):
        st.error(st.session_state["login_error"])
    if st.session_state.get("register_error"):
        st.error(st.session_state["register_error"])
    if st.session_state.get("register_success"):
        st.success(st.session_state["register_success"])
        st.session_state["register_success"] = None

    tab_signin, tab_register = st.tabs(["Sign in", "Register"])

    with tab_signin:
        email, password, submitted = ui_components.render_login_form()
        if submitted:
            if not email or not password:
                st.session_state["login_error"] = "Please enter both email and password."
                st.rerun()

            try:
                admin = auth_manager.authenticate(email, password)
                session_id = middleware.issue_session(admin)
                state_manager.set_authenticated_session(session_id, admin)
                st.rerun()
            except auth_manager.AuthError as exc:
                st.session_state["login_error"] = str(exc)
                st.rerun()

    with tab_register:
        full_name, reg_email, reg_password, reg_submitted = ui_components.render_register_form()
        if reg_submitted:
            if not full_name or not reg_email or not reg_password:
                st.session_state["register_error"] = "Please fill in all fields."
                st.rerun()

            try:
                auth_manager.register_admin(full_name, reg_email, reg_password, role="staff")
                st.session_state["register_error"] = None
                st.session_state["register_success"] = "Account created! You can now sign in."
                st.rerun()
            except auth_manager.AuthError as exc:
                st.session_state["register_error"] = str(exc)
                st.rerun()


def handle_chat_view() -> None:
    """Render the authenticated chat interface."""
    ui_components.inject_custom_css()
    admin = state_manager.get_current_admin()
    if admin is None:
        # Defensive fallback; guard_session() should prevent reaching here.
        state_manager.clear_session()
        st.rerun()
        return

    ui_components.render_chat_header(admin)
    ui_components.render_history_sidebar(admin)
    ui_components.render_document_upload_panel(admin.role)

    if st.session_state.get("_logout_clicked"):
        middleware.logout(st.session_state.get("session_id"))
        state_manager.clear_session()
        st.rerun()
        return

    ui_components.render_chat_history()

    user_message = st.chat_input("Ask about programs, faculty, or administration...")
    if user_message:
        conversation_id = state_manager.get_conversation_id()

        state_manager.append_turn("user", user_message)
        try:
            queries.log_conversation_turn(
                admin.admin_id, conversation_id, "user", user_message
            )
        except Exception:
            logger.exception("Failed to persist user turn to conversation_logs.")

        response = ui_components.render_knowledge_search_results(user_message)

        state_manager.append_turn("assistant", response)
        try:
            queries.log_conversation_turn(
                admin.admin_id, conversation_id, "assistant", response
            )
        except Exception:
            logger.exception("Failed to persist assistant turn to conversation_logs.")

        st.rerun()


def main() -> None:
    """Application entry point."""
    bootstrap()

    if guard_session():
        handle_chat_view()
    else:
        handle_login_view()


if __name__ == "__main__":
    main()
