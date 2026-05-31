"""
Standalone database migration script.
------------------------------------
Run this file to create all database tables manually.

Usage:
    python dependencies/migrate.py
"""

import logging
import os
import sys
import psycopg2

log = logging.getLogger(__name__)

#Add the parent directory so Python can import modules properly
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

#Import DB credentials from postgressql.py
from db.postgresql import DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME

#Import all CREATE TABLE queries
from modules.applications.models import CREATE_APPLICATION_TABLE
from modules.auth.models import CREATE_USER_TABLE
from modules.candidate.models import (
    CREATE_CANDIDATE_TABLE,
    CREATE_CANDIDATE_RESUMES_TABLE
)
from modules.categories.models import CREATE_CATEGORY_TABLE
from modules.departments.models import CREATE_DEPARTMENTS_TABLE
from modules.jobs.models import CREATE_JOBS_TABLE


def get_db_connection():
    """Connect to  using credentials from postgressql.py."""
    return psycopg2.connect(
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
    )



def run_migrations():
    """Execute all CREATE TABLE statements."""
    conn = None
    cursor = None
    try:
        log.info("Connecting to PostgreSQL")
        conn = get_db_connection()
        cursor = conn.cursor()
        log.info("Connected successfully")

        # Enable required extensions
        cursor.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";')
        log.info("Extension uuid-ossp verified or created")

        # List of all CREATE TABLE queries
        tables = [
            CREATE_USER_TABLE,
            CREATE_CATEGORY_TABLE,
            CREATE_DEPARTMENTS_TABLE,
            CREATE_JOBS_TABLE,
            CREATE_CANDIDATE_TABLE,
            CREATE_APPLICATION_TABLE,
            CREATE_CANDIDATE_RESUMES_TABLE,
        ]

        log.info("Starting table migrations (%s statements)", len(tables))

        for query in tables:
            label = query.split("(")[0].strip()
            log.debug("Executing DDL: %s", label[:120])
            cursor.execute(query)

        conn.commit()
        log.info("Migration completed successfully; tables created or verified")

    except Exception:
        log.exception("Migration failed")

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()
        log.info("Database connection closed")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    run_migrations()

CREATE_USER_TABLE="""
CREATE TABLE IF NOT EXISTS mh_users (
id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
username VARCHAR(50) NOT NULL,
email VARCHAR(50) NOT NULL UNIQUE,
password VARCHAR(255) NOT NULL,
is_profile_complete BOOLEAN DEFAULT FALSE,
is_active BOOLEAN DEFAULT TRUE,
is_email_verified BOOLEAN DEFAULT FALSE,
created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
role_id INT REFERENCES mh_roles(id)
);
"""

CREATE_PERMISSSION_TABLE="""
CREATE TABLE mh_permissions (
    id SERIAL PRIMARY KEY,
    module_name VARCHAR(100) NOT NULL,
    action VARCHAR(100) NOT NULL,
    code VARCHAR(150) UNIQUE NOT NULL 
);
"""

CREATE_ROLE_TABLE="""
CREATE TABLE mh_roles (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) UNIQUE NOT NULL,  
    description TEXT
);
"""

CREATE_ROLE_PERMISSION_TABLE="""
CREATE TABLE mh_role_permissions (
    id SERIAL PRIMARY KEY,
    role_id INT REFERENCES mh_roles(id) ON DELETE CASCADE,
    permission_id INT REFERENCES mh_permissions(id) ON DELETE CASCADE
);
"""



