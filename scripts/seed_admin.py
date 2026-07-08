"""
scripts/seed_admin.py
-----------------------
One-off CLI utility to create the first admin account, since the
login-guarded app has no self-serve signup flow by design.

Usage:
    python -m scripts.seed_admin
"""

from __future__ import annotations

import getpass
import sys

from database.db_setup import initialize_database
from auth.auth_manager import register_admin, AuthError


def main() -> None:
    initialize_database()

    print("=== Lumbini ICT Chatbot — Admin Seeder ===")
    full_name = input("Full name: ").strip()
    email = input("Email: ").strip()
    password = getpass.getpass("Password (min 8 chars, letters+digits): ")
    confirm = getpass.getpass("Confirm password: ")

    if password != confirm:
        print("Passwords do not match.", file=sys.stderr)
        sys.exit(1)

    try:
        admin = register_admin(full_name, email, password, role="super_admin")
    except AuthError as exc:
        print(f"Failed to create admin: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Admin account created: {admin.email} (id={admin.admin_id}, role={admin.role})")


if __name__ == "__main__":
    main()
