"""
config/settings.py
-------------------
Centralized configuration loader for the Lumbini ICT Q&A Chatbot.
"""

from __future__ import annotations

import os
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

# Per spec, the .env file lives TWO levels above the project root:
#   .../helloo_there/.env
ENV_PATH: Path = PROJECT_ROOT.parent.parent / ".env"


def _load_env_file(env_path: Path) -> bool:
    """Load environment variables from the given .env path."""
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)
        logger.info("Loaded environment configuration from %s", env_path)
        return True

    logger.warning(
        "No .env file found at %s. Falling back to process environment variables.",
        env_path,
    )
    return False


_ENV_LOADED = _load_env_file(ENV_PATH)


def _get_env(key: str, default: Optional[str] = None) -> str:
    """Fetch an environment variable with a default fallback."""
    value = os.getenv(key, default)
    if value is None:
        logger.warning(f"Environment variable '{key}' not set, using default.")
        return ""
    return value


def _get_bool(key: str, default: bool = False) -> bool:
    """Parse a boolean-like environment variable."""
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(key: str, default: int) -> int:
    """Parse an integer environment variable."""
    raw = os.getenv(key)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("Invalid int for %s=%r, using default=%s", key, raw, default)
        return default


@dataclass(frozen=True)
class Settings:
    """Immutable settings object."""

    # --- Paths -------------------------------------------------------
    project_root: Path = field(default_factory=lambda: PROJECT_ROOT)
    env_path: Path = field(default_factory=lambda: ENV_PATH)

    # --- Database ------------------------------------------------------
    DB_PATH: str = field(
        default_factory=lambda: _get_env(
            "DB_PATH", str(PROJECT_ROOT / "database" / "lumbini_ict.db")
        )
    )

    # --- Auth / Sessions -------------------------------------------------
    SESSION_SECRET: str = field(
        default_factory=lambda: _get_env("SESSION_SECRET", "dev-insecure-secret-change-me")
    )
    SESSION_TTL_MINUTES: int = field(
        default_factory=lambda: _get_int("SESSION_TTL_MINUTES", 60)
    )
    BCRYPT_ROUNDS: int = field(
        default_factory=lambda: _get_int("BCRYPT_ROUNDS", 12)
    )

    # --- Scraper target --------------------------------------------------
    SCRAPE_BASE_URL: str = field(
        default_factory=lambda: _get_env("SCRAPE_BASE_URL", "https://lict.edu.np/")
    )
    SELENIUM_DRIVER_PATH: Optional[str] = field(
        default_factory=lambda: _get_env("SELENIUM_DRIVER_PATH", None)
    )
    SELENIUM_HEADLESS: bool = field(
        default_factory=lambda: _get_bool("SELENIUM_HEADLESS", True)
    )
    SCRAPE_OUTPUT_DIR: str = field(
        default_factory=lambda: _get_env(
            "SCRAPE_OUTPUT_DIR", str(PROJECT_ROOT / "data_pipeline" / "output")
        )
    )

    # --- LLM / RAG providers --------------------------------------------
    GROQ_API_KEY: Optional[str] = field(
        default_factory=lambda: _get_env("GROQ_API_KEY", None)
    )
    GROQ_MODEL: str = field(
        default_factory=lambda: _get_env("GROQ_MODEL", "llama-3.3-70b-versatile")
    )
    TAVILY_API_KEY: Optional[str] = field(
        default_factory=lambda: _get_env("TAVILY_API_KEY", None)
    )
    LLAMA_CLOUD_API_KEY: Optional[str] = field(
        default_factory=lambda: _get_env("LLAMA_CLOUD_API_KEY", None)
    )

    # --- App metadata ------------------------------------------------
    APP_NAME: str = field(
        default_factory=lambda: _get_env("APP_NAME", "Lumbini ICT Q&A Chatbot")
    )
    LOG_LEVEL: str = field(
        default_factory=lambda: _get_env("LOG_LEVEL", "INFO")
    )
    ENV_LOADED_FROM_FILE: bool = field(default_factory=lambda: _ENV_LOADED)

    def validate_production(self) -> None:
        """Run stricter checks that should only be enforced in production."""
        if self.SESSION_SECRET == "dev-insecure-secret-change-me":
            raise RuntimeError(
                "SESSION_SECRET is using the insecure development default. "
                "Set a strong SESSION_SECRET in your .env file."
            )


# Module-level singleton
settings = Settings()

# Configure root logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)