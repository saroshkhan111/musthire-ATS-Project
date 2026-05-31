import os
import sys

# Project root (api folder) so imports and .env resolve correctly
_script_dir = os.path.dirname(os.path.abspath(__file__))
_api_dir = os.path.dirname(_script_dir)
sys.path.insert(0, _api_dir)

# Load .env from api folder or parent so DB_* are available before db.postgresql is used
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_api_dir, ".env"))
    load_dotenv(os.path.join(os.path.dirname(_api_dir), ".env"))
except ImportError:
    pass  # rely on core.config env_file if dotenv not installed

import psycopg2
from db.postgresql import DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME

# Idempotent: only insert for candidates that don't already have a row in mh_candidate_resumes
MIGRATION_QUERY = """
INSERT INTO mh_candidate_resumes (
    id,
    candidate_id,
    resume_url,
    is_primary,
    created_at
)
SELECT
    uuid_generate_v4(),
    c.id,
    c.resume_url,
    TRUE,
    COALESCE(c.updated_at, c.created_at)
FROM mh_candidates c
WHERE c.resume_url IS NOT NULL
  AND TRIM(c.resume_url) != ''
  AND NOT EXISTS (
      SELECT 1 FROM mh_candidate_resumes r
      WHERE r.candidate_id = c.id
  );
"""


def run_migration():
    conn = psycopg2.connect(
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
    )
    cursor = conn.cursor()

    try:
        cursor.execute(MIGRATION_QUERY)
        conn.commit()
        print("Resume migration completed successfully")

    except Exception as e:
        conn.rollback()
        print("Migration failed:", e)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_migration()