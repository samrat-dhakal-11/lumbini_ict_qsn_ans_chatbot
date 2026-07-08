-- =====================================================================
-- Lumbini ICT Q&A Chatbot — Database Schema
-- Target: SQLite 3
-- =====================================================================

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- admin_info: authenticated administrators / staff who can access the
-- chatbot's management or authenticated chat interface.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS admin_info (
    admin_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name       TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,          -- bcrypt hash (includes salt)
    role            TEXT NOT NULL DEFAULT 'staff'
                        CHECK (role IN ('super_admin', 'admin', 'staff')),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT,                    -- ISO8601 timestamp, nullable
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_admin_info_email ON admin_info (email);

-- ---------------------------------------------------------------------
-- sessions: server-side session guard records (defense-in-depth on top
-- of Streamlit's own session_state, since session_state does not
-- survive process restarts and is not shared across workers).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sessions (
    session_id   TEXT PRIMARY KEY,           -- opaque random token
    admin_id     INTEGER NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at   TEXT NOT NULL,
    revoked      INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0, 1)),
    FOREIGN KEY (admin_id) REFERENCES admin_info (admin_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sessions_admin_id ON sessions (admin_id);

-- ---------------------------------------------------------------------
-- conversation_logs: telemetry for every chat turn, linked to the
-- authenticated user (admin_id) who was logged in during the exchange.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS conversation_logs (
    log_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id        INTEGER NOT NULL,
    conversation_id TEXT NOT NULL,            -- groups turns into one chat session
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    message         TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (admin_id) REFERENCES admin_info (admin_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_conv_logs_admin_id ON conversation_logs (admin_id);
CREATE INDEX IF NOT EXISTS idx_conv_logs_conversation_id ON conversation_logs (conversation_id);

-- ---------------------------------------------------------------------
-- knowledge_base: normalized store for the scraped/transformed content
-- from lict.edu.np, used to ground chatbot answers.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_base (
    kb_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    category     TEXT NOT NULL CHECK (category IN ('program', 'faculty', 'administration', 'general')),
    title        TEXT NOT NULL,
    content      TEXT NOT NULL,
    source_url   TEXT,
    scraped_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_kb_category ON knowledge_base (category);
