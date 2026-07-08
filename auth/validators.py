"""
auth/validators.py
-------------------
Input validation helpers for the auth layer.
"""

from __future__ import annotations

import re

# Required by spec: standard RFC-5322-ish practical email pattern.
EMAIL_REGEX = re.compile(
    r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
)

# Baseline password strength policy: >=8 chars, at least one letter and digit.
PASSWORD_MIN_LENGTH = 8


def is_valid_email(email: str) -> bool:
    """
    Validate an email address against the required institutional pattern.

    Args:
        email: Candidate email string.

    Returns:
        True if the email matches the required regex, False otherwise.
    """
    if not email or not isinstance(email, str):
        return False
    return bool(EMAIL_REGEX.match(email.strip()))


def is_valid_password(password: str) -> tuple[bool, str]:
    """
    Validate password strength before hashing.

    Args:
        password: Plaintext candidate password.

    Returns:
        (is_valid, reason) — reason is empty string when valid.
    """
    if not password or len(password) < PASSWORD_MIN_LENGTH:
        return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
    if not re.search(r"[A-Za-z]", password):
        return False, "Password must contain at least one letter."
    if not re.search(r"\d", password):
        return False, "Password must contain at least one digit."
    return True, ""
