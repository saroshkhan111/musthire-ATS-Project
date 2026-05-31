"""
Shared helpers for mh_candidate_resumes.share_resume_url (public resume-secure links).
"""

from __future__ import annotations

from typing import Any, Dict

from core.config import settings
from dependencies.logger import Logger

logger = Logger(name="ResumeShareURL", level="INFO")


def build_share_resume_url(user_id: str, resume_id: str) -> str:
    """Public URL for GET /candidates/resume-secure/{user_id}?resume_id=..."""
    base = (settings.BACKEND_URL or "http://localhost:8000").rstrip("/")
    return f"{base}/candidates/resume-secure/{user_id}?resume_id={resume_id}"


def table_exists(cursor: Any, table_name: str) -> bool:
    cursor.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = %s
        )
        """,
        (table_name,),
    )
    return bool(cursor.fetchone()[0])


def column_exists(cursor: Any, table_name: str, column_name: str) -> bool:
    cursor.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = %s
              AND column_name = %s
        )
        """,
        (table_name, column_name),
    )
    return bool(cursor.fetchone()[0])


def backfill_null_share_resume_urls(conn: Any) -> Dict[str, int]:
    """
    Set share_resume_url for rows where it is NULL.

    Joins mh_candidates for user_id. Idempotent: rows already filled are skipped.

    Args:
        conn: Open psycopg2 connection. Commits when done; does not close ``conn``.

    Returns:
        ``{"updated": n, "skipped": m}`` — skipped = missing user_id or resume id.
    """
    cursor = conn.cursor()
    updated = 0
    skipped = 0

    cursor.execute(
        """
        SELECT r.id, c.user_id
        FROM mh_candidate_resumes r
        INNER JOIN mh_candidates c ON c.id = r.candidate_id
        WHERE r.share_resume_url IS NULL
        """
    )
    rows = cursor.fetchall()

    for row in rows:
        resume_id, user_id = row[0], row[1]
        if not user_id or not resume_id:
            skipped += 1
            continue
        uid = str(user_id).strip()
        rid = str(resume_id).strip()
        if not uid or not rid:
            skipped += 1
            continue
        url = build_share_resume_url(uid, rid)
        cursor.execute(
            """
            UPDATE mh_candidate_resumes
            SET share_resume_url = %s
            WHERE id = %s AND share_resume_url IS NULL
            """,
            (url, resume_id),
        )
        if cursor.rowcount:
            updated += 1

    conn.commit()
    cursor.close()
    logger.info(
        f"share_resume_url backfill: updated={updated}, skipped={skipped}, rows_with_null={len(rows)}"
    )
    return {"updated": updated, "skipped": skipped}


if __name__ == "__main__":
    """Run from repo ``api/``: ``python -m modules.utils.resum``."""
    import sys

    from db.migrations.migrate_modern_hire_schema import migrate_backfill_share_resume_urls

    raise SystemExit(0 if migrate_backfill_share_resume_urls() else 1)
