"""
database/db_setup.py
---------------------
Connection management and schema initialization for the SQLite database.

Responsibilities:
    * Provide a single, safe way to obtain SQLite connections
      (row-factory configured, foreign keys enabled).
    * Apply schema.sql idempotently at startup.
    * Never construct SQL via string formatting — all queries elsewhere
      in the codebase must use parameterized statements.
"""

from __future__ import annotations

import sqlite3
import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from config.settings import settings

logger = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def _ensure_db_directory(db_path: str) -> None:
    """Ensure the parent directory of the SQLite file exists."""
    Path(db_path).resolve().parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """
    Context-managed SQLite connection.

    Yields:
        sqlite3.Connection: configured with row_factory=sqlite3.Row and
        foreign_keys enforcement turned on.

    Raises:
        sqlite3.Error: propagated after logging, so callers can decide
        how to handle DB-layer failures.
    """
    _ensure_db_directory(settings.DB_PATH)
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(settings.DB_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except sqlite3.Error:
        if conn is not None:
            conn.rollback()
        logger.exception("Database error occurred; transaction rolled back.")
        raise
    finally:
        if conn is not None:
            conn.close()


def initialize_database() -> None:
    """
    Apply schema.sql to the configured database file.

    This is idempotent: schema.sql uses `CREATE TABLE IF NOT EXISTS`
    and `CREATE INDEX IF NOT EXISTS`, so calling this at every app
    startup is safe.

    Raises:
        FileNotFoundError: If schema.sql is missing.
        sqlite3.Error: If the schema fails to apply.
    """
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema file not found at {SCHEMA_PATH}")

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    with get_connection() as conn:
        conn.executescript(schema_sql)

    logger.info("Database initialized/verified at %s", settings.DB_PATH)


if __name__ == "__main__":
    # Allows: `python -m database.db_setup` to bootstrap the DB manually.
    initialize_database()
