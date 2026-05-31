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

ALTER_QUERY = """
ALTER TABLE mh_applications
ADD COLUMN IF NOT EXISTS candidate_resume_id UUID
REFERENCES mh_candidate_resumes(id)
ON DELETE SET NULL;
"""

INDEX_QUERY = """
CREATE INDEX IF NOT EXISTS idx_mh_applications_candidate_resume_id
ON mh_applications (candidate_resume_id);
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
        cursor.execute(ALTER_QUERY)
        cursor.execute(INDEX_QUERY)
        conn.commit()
        print("Migration completed successfully")

    except Exception as e:
        conn.rollback()
        print("Migration failed:", e)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_migration()