#!/usr/bin/env python3
"""
Migration: Remove HR-only permissions from candidate role

Removes the following permission codes from role_id=4 (candidate) in mh_role_permissions.
IDs are resolved at runtime from mh_permissions so hardcoded IDs are never wrong.

Codes removed:
  - interviews_schedule
  - interviews_view_all
  - interviews_update
  - applications_update_all

Safe to re-run: DELETE is a no-op if rows are already absent.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import psycopg2
from core.config import settings
from core.constants import RoleID


def log(msg):
    print(msg, flush=True)


CANDIDATE_ROLE_ID = RoleID.CANDIDATE

PERMISSION_CODES_TO_REMOVE = [
    "interviews_schedule",
    "interviews_view_all",
    "interviews_update",
    "applications_update_all",
]


def get_db_connection():
    return psycopg2.connect(
        dbname=settings.DB_NAME,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        host=settings.DB_HOST,
        port=settings.DB_PORT,
    )


def diagnose(cursor):
    """Show candidate role's full permission list and check this user's actual role_id."""
    log("\n--- DIAGNOSTIC ---")

    cursor.execute("SELECT id, name FROM mh_roles ORDER BY id")
    roles = cursor.fetchall()
    log(f"Roles in DB: {roles}")

    cursor.execute(
        """
        SELECT p.id, p.code
        FROM mh_role_permissions rp
        JOIN mh_permissions p ON p.id = rp.permission_id
        WHERE rp.role_id = %s
        ORDER BY p.code
        """,
        (CANDIDATE_ROLE_ID,),
    )
    perms = cursor.fetchall()
    log(f"All permissions currently on candidate role ({CANDIDATE_ROLE_ID}):")
    for pid, code in perms:
        log(f"  [{pid}] {code}")

    log("--- END DIAGNOSTIC ---\n")


def migrate():
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cursor:
                diagnose(cursor)

                # Resolve permission IDs from codes (don't rely on hardcoded IDs)
                cursor.execute(
                    "SELECT id, code FROM mh_permissions WHERE code = ANY(%s)",
                    (PERMISSION_CODES_TO_REMOVE,),
                )
                perm_rows = cursor.fetchall()
                if not perm_rows:
                    log("None of the target permission codes exist in mh_permissions. Nothing to do.")
                    return True

                perm_ids = [row[0] for row in perm_rows]
                log(f"Resolved permission IDs to remove: {[(r[0], r[1]) for r in perm_rows]}")

                # Check which of these are currently on the candidate role
                cursor.execute(
                    """
                    SELECT rp.permission_id, p.code
                    FROM mh_role_permissions rp
                    JOIN mh_permissions p ON p.id = rp.permission_id
                    WHERE rp.role_id = %s AND rp.permission_id = ANY(%s)
                    """,
                    (CANDIDATE_ROLE_ID, perm_ids),
                )
                existing = cursor.fetchall()

                if not existing:
                    log("None of the target permissions are assigned to the candidate role. Nothing to remove.")
                    return True

                log(f"Found {len(existing)} permission(s) to remove from candidate role:")
                for perm_id, code in existing:
                    log(f"  - [{perm_id}] {code}")

                cursor.execute(
                    "DELETE FROM mh_role_permissions WHERE role_id = %s AND permission_id = ANY(%s)",
                    (CANDIDATE_ROLE_ID, perm_ids),
                )
                deleted = cursor.rowcount
                conn.commit()

                log(f"Removed {deleted} permission row(s) from candidate role successfully.")
                return True

    except Exception as e:
        log(f"Migration failed: {e}")
        return False


if __name__ == "__main__":
    log("=" * 55)
    log("Migration: Remove HR-only permissions from candidate")
    log("=" * 55)

    success = migrate()

    if success:
        log("Migration completed successfully!")
    else:
        log("Migration failed!")

    sys.exit(0 if success else 1)
