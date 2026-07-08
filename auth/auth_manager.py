"""
auth/auth_manager.py
---------------------
Core identity management: registration and credential verification.

Security measures implemented:
    * Passwords are never stored or compared in plaintext.
    * bcrypt (via the `bcrypt` package) generates a per-user salt
      automatically and stores it embedded in the hash.
    * Email format is enforced via `auth.validators.is_valid_email`.
    * Basic brute-force mitigation: failed attempts are counted and the
      account is temporarily locked after too many failures.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt

from config.settings import settings
from database import queries
from database.models import AdminUser
from auth.validators import is_valid_email, is_valid_password

logger = logging.getLogger(__name__)

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


class AuthError(Exception):
    """Raised for any authentication/registration failure with a safe message."""


def hash_password(plaintext_password: str) -> str:
    """
    Hash a plaintext password with bcrypt (salted automatically).

    Args:
        plaintext_password: The user's raw password.

    Returns:
        A UTF-8 decoded bcrypt hash string safe to store in SQLite.
    """
    salt = bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS)
    hashed = bcrypt.hashpw(plaintext_password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plaintext_password: str, password_hash: str) -> bool:
    """
    Verify a plaintext password against a stored bcrypt hash.

    Args:
        plaintext_password: The password supplied at login time.
        password_hash: The stored bcrypt hash (includes salt).

    Returns:
        True if the password matches, False otherwise. Never raises on
        a mismatched hash format — returns False instead, and logs.
    """
    try:
        return bcrypt.checkpw(
            plaintext_password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        logger.exception("Malformed password hash encountered during verification.")
        return False


def register_admin(full_name: str, email: str, plaintext_password: str, role: str = "staff") -> AdminUser:
    """
    Register a new admin/staff account.

    Args:
        full_name: Display name of the admin.
        email: Must match the institutional email regex.
        plaintext_password: Raw password; will be hashed before storage.
        role: One of 'super_admin', 'admin', 'staff'.

    Returns:
        The newly created AdminUser.

    Raises:
        AuthError: If validation fails or the email is already registered.
    """
    email = email.strip().lower()

    if not is_valid_email(email):
        raise AuthError("Invalid email format.")

    valid_pw, reason = is_valid_password(plaintext_password)
    if not valid_pw:
        raise AuthError(reason)

    if queries.get_admin_by_email(email) is not None:
        raise AuthError("An account with this email already exists.")

    password_hash = hash_password(plaintext_password)

    try:
        admin_id = queries.create_admin(full_name.strip(), email, password_hash, role)
    except Exception as exc:  # noqa: BLE001 - surface as a safe AuthError
        logger.exception("Failed to create admin account.")
        raise AuthError("Could not create account due to a server error.") from exc

    admin = queries.get_admin_by_id(admin_id)
    if admin is None:
        raise AuthError("Account creation failed unexpectedly.")
    return admin


def authenticate(email: str, plaintext_password: str) -> AdminUser:
    """
    Verify credentials against the admin_info table.

    Implements a simple lockout policy: after MAX_FAILED_ATTEMPTS
    consecutive failures, the account is locked for LOCKOUT_MINUTES.

    Args:
        email: Candidate login email.
        plaintext_password: Candidate login password.

    Returns:
        The authenticated AdminUser.

    Raises:
        AuthError: On any invalid credential, inactive account, or
        lockout condition. Messages are intentionally generic to avoid
        leaking which field (email vs password) was wrong.
    """
    email = email.strip().lower()
    generic_error = "Invalid email or password."

    admin = queries.get_admin_by_email(email)
    if admin is None:
        logger.info("Login attempt for unknown email.")
        raise AuthError(generic_error)

    if not admin.is_active:
        raise AuthError("This account has been deactivated. Contact an administrator.")

    if admin.locked_until:
        locked_until_dt = datetime.fromisoformat(admin.locked_until)
        if locked_until_dt.tzinfo is None:
            locked_until_dt = locked_until_dt.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) < locked_until_dt:
            raise AuthError(
                f"Account temporarily locked due to repeated failed attempts. "
                f"Try again after {admin.locked_until} UTC."
            )

    if not verify_password(plaintext_password, admin.password_hash):
        queries.increment_failed_attempts(admin.admin_id)
        if admin.failed_attempts + 1 >= MAX_FAILED_ATTEMPTS:
            locked_until = datetime.now(timezone.utc) + timedelta(minutes=LOCKOUT_MINUTES)
            queries.set_lockout(admin.admin_id, locked_until.isoformat())
            logger.warning("Admin account %s locked after repeated failures.", admin.email)
        raise AuthError(generic_error)

    queries.reset_failed_attempts(admin.admin_id)
    # Re-fetch to reflect the reset counters/lock state.
    refreshed = queries.get_admin_by_id(admin.admin_id)
    return refreshed if refreshed else admin
