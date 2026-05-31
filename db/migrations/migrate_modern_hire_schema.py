#!/usr/bin/env python3
"""
Modern Hire System - Database Migration Script

Author: Sarosh Khan
Version: 4.0.0

Each step is designed for safe re-runs: existing tables/columns/indexes and seed rows
are skipped; only missing objects are applied. Use --report to inspect gaps, --steps to
run a subset (ensure dependencies exist). See --list-steps and STEP_ALIASES.
"""

import argparse
import sys
import json
import psycopg2
import bcrypt
from pathlib import Path
from datetime import datetime
from typing import Callable, List, Optional, Tuple

def hash_password(password: str) -> str:
    """Hash password with bcrypt. Bcrypt automatically handles 72-byte limit."""
    salt = bcrypt.gensalt(rounds=12)
    hashed_password = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed_password.decode('utf-8')

# Project root setup
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.config import settings
from dependencies.logger import Logger

# Import CREATE queries from existing models
from modules.auth.models import (
    CREATE_USER_TABLE,
    CREATE_ROLE_TABLE,
    CREATE_PERMISSSION_TABLE,
    CREATE_ROLE_PERMISSION_TABLE
)
from modules.departments.models import CREATE_DEPARTMENTS_TABLE
from modules.jobs.models import CREATE_JOBS_TABLE
from modules.categories.models import CREATE_CATEGORY_TABLE
from modules.candidate.models import (
    CREATE_CANDIDATE_TABLE,
    CREATE_CANDIDATES_STATUS_HISTORY_TABLE,
    CREATE_HR_STATUS_VIEW,
    CREATE_APP_STATUS_TYPE,
    CREATE_CANDIDATE_RESUMES_TABLE,
)
from modules.applications.models import (
    CREATE_APPLICATION_TABLE,
    CREATE_APP_STATUS,
    CREATE_RECRUITMENT_ANALYTICS_VIEW
)
from modules.interviews.models import (
    CREATE_INTERVIEW_TABLE,
    CREATE_INTERVIEW_REMARKS_TABLE,
    CREATE_INTERVIEW_STATUS_HISTORY_TABLE
)
from modules.ai_interview.models import (
    CREATE_AI_INTERVIEW_QUESTIONS_TABLE,
    CREATE_AI_INTERVIEW_QA1_TABLE,
    CREATE_AI_INTERVIEW_ANSWERS_TABLE
)

# Import ID generators from existing models
from modules.applications.models import generate_application_id
from modules.candidate.models import generate_candidate_id

# Logger
logger = Logger(name="DBMigration", level="INFO")

# Paths
DEFAULT_DATA_FILE = Path(__file__).parent / "default_data.json"
DEFAULT_ID_FILE = Path(__file__).parent / "id_data.json"

# Hold pipeline status — must match default_data.json id 18; applied only in migrate_hold_status()
HOLD_STATUS_ID = 18
HOLD_STATUS_LABEL = "Hold"
HOLD_STATUS_DESCRIPTION = "Application on hold by HR"

# =============================================================================
# DATABASE CONNECTION - Uses existing settings from core.config
# =============================================================================

def get_postgres_connection():
    """Connect to postgres database for admin operations."""
    return psycopg2.connect(
        dbname='postgres',
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        host=settings.DB_HOST,
        port=settings.DB_PORT
    )


def get_db_connection():
    """Connect to target database using settings from .env file."""
    return psycopg2.connect(
        dbname=settings.DB_NAME,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        host=settings.DB_HOST,
        port=settings.DB_PORT
    )


# =============================================================================
# DATABASE CREATION
# =============================================================================

def create_database_if_not_exists() -> bool:
    """Create database if not exists. Only needs DB_NAME from .env"""
    try:
        conn = get_postgres_connection()
        conn.autocommit = True
        cursor = conn.cursor()
        
        cursor.execute(f"SELECT 1 FROM pg_database WHERE datname = '{settings.DB_NAME}'")
        
        if cursor.fetchone():
            logger.info(f"Database '{settings.DB_NAME}' already exists")
        else:
            cursor.execute(f"CREATE DATABASE {settings.DB_NAME}")
            logger.info(f"Database '{settings.DB_NAME}' created")
        
        cursor.close()
        conn.close()
        return True
        
    except Exception as e:
        logger.error(f"Database creation failed: {e}")
        return False


def load_id_data() -> dict:
    """Load user seed data from id_data.json safely."""
    if DEFAULT_ID_FILE.exists():
        content = DEFAULT_ID_FILE.read_text(encoding="utf-8").strip()
        if not content:
            logger.warning("id_data.json is empty")
            return {}
        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            logger.error(f"id_data.json is invalid JSON: {e}")
            return {}
    logger.warning("id_data.json not found")
    return {}


# Default users fallback
DEFAULT_USERS = [
    {
        "username": "test_ca",
        "email": "test_ca@musthire.com",
        "role": "candidate",
        "password": "Must1234",
        "role_id": 4
    },
    {
        "username": "test_hr",
        "email": "test_hr@musthire.com",
        "role": "hr",
        "password": "Must1234",
        "role_id": 2
    },
    {
        "username": "test_ad",
        "email": "test_ad@musthire.com",
        "role": "admin",
        "password": "Must1234",
        "role_id": 1
    },
    {
        "username": "test_ma",
        "email": "test_ma@musthire.com",
        "role": "manager",
        "password": "Must1234",
        "role_id": 3
    }
]


def insert_default_users() -> bool:
    """Insert default users safely, using JSON if present, fallback to hardcoded DEFAULT_USERS."""
    try:
        users = DEFAULT_USERS  # fallback
        if DEFAULT_ID_FILE.exists():
            try:
                data = json.loads(DEFAULT_ID_FILE.read_text(encoding="utf-8").strip())
                users = data.get("users", DEFAULT_USERS)
            except json.JSONDecodeError as e:
                logger.warning(f"id_data.json invalid, using hardcoded users: {e}")

        conn = get_db_connection()
        cursor = conn.cursor()

        for user in users:
            if not user.get("role_id"):
                logger.warning(f"Missing role_id for {user['username']} – skipped")
                continue

            cursor.execute("""
                INSERT INTO mh_users (
                    username, email, password, role_id, is_active, is_email_verified
                ) VALUES (%s, %s, %s, %s, TRUE, TRUE)
                ON CONFLICT (email) DO NOTHING
            """, (
                user["username"],
                user["email"],
                hash_password(user["password"]),
                user["role_id"]
            ))

            logger.info(f"User '{user['username']}' ensured (role_id={user['role_id']})")

        conn.commit()
        cursor.close()
        conn.close()
        return True

    except Exception as e:
        logger.error(f"User seeding failed: {e}")
        return False



# =============================================================================
# SCHEMA CREATION - Loop-based execution using imported queries
# =============================================================================

# Table definitions in dependency order
TABLES = [
    ("extensions", """
        CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
        CREATE EXTENSION IF NOT EXISTS "pgcrypto";
    """),
    ("mh_schema_migration_log", """
        CREATE TABLE IF NOT EXISTS mh_schema_migration_log (
            step_name VARCHAR(200) PRIMARY KEY,
            last_run_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            last_ok BOOLEAN NOT NULL DEFAULT TRUE,
            note TEXT
        );
    """),
    # Create app_status ENUM type first (needed for mh_candidates_status_history)
    ("app_status_type", CREATE_APP_STATUS_TYPE),
    ("mh_roles", CREATE_ROLE_TABLE),
    ("mh_permissions", CREATE_PERMISSSION_TABLE),
    ("mh_role_permissions", CREATE_ROLE_PERMISSION_TABLE),
    ("mh_users", CREATE_USER_TABLE),
    ("mh_departments", CREATE_DEPARTMENTS_TABLE),
    ("mh_job_categories", CREATE_CATEGORY_TABLE),
    ("mh_jobs", CREATE_JOBS_TABLE),
    ("mh_candidates", CREATE_CANDIDATE_TABLE),
    ("mh_candidate_resumes", CREATE_CANDIDATE_RESUMES_TABLE),
    ("mh_status", """
        CREATE TABLE IF NOT EXISTS mh_status (
            id SERIAL PRIMARY KEY,
            status VARCHAR(60) NOT NULL,
            description TEXT
        );
    """),
    ("mh_applications", CREATE_APPLICATION_TABLE),
    ("mh_app_status", CREATE_APP_STATUS),
    ("mh_interviews", CREATE_INTERVIEW_TABLE),
    ("mh_interview_remarks", CREATE_INTERVIEW_REMARKS_TABLE),
    ("mh_interview_status_history", CREATE_INTERVIEW_STATUS_HISTORY_TABLE),
    ("ai_interview_answers", CREATE_AI_INTERVIEW_ANSWERS_TABLE),
    # Legacy table for candidates_status_history FK
    ("applicants", """
        CREATE TABLE IF NOT EXISTS applicants (
            id SERIAL PRIMARY KEY,
            "userId" INTEGER NOT NULL,
            linkedin TEXT NOT NULL,
            resume TEXT,
            skills TEXT[],
            title TEXT NOT NULL,
            summary TEXT NOT NULL,
            languages TEXT[],
            created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
            job_id INTEGER
        );
    """),
    ("mh_candidates_status_history", CREATE_CANDIDATES_STATUS_HISTORY_TABLE),
]


def table_exists(cursor, table_name: str) -> bool:
    """Check if table exists in database."""
    cursor.execute("""
        SELECT EXISTS (
            SELECT 1 FROM information_schema.tables 
            WHERE table_schema = 'public' AND table_name = %s
        )
    """, (table_name,))
    return cursor.fetchone()[0]


def create_tables() -> bool:
    """Create all tables using loop-based execution."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        for table_name, query in TABLES:
            if table_name == "extensions":
                cursor.execute(query)
                logger.info("Extensions created")
            elif not table_exists(cursor, table_name):
                cursor.execute(query)
                logger.info(f"Table '{table_name}' created")
            else:
                logger.info(f"Table '{table_name}' exists - skipped")
        
        conn.commit()
        cursor.close()
        conn.close()
        return True
        
    except Exception as e:
        logger.error(f"Table creation failed: {e}")
        return False


# =============================================================================
# INDEXES
# =============================================================================

INDEXES = [
    # Users indexes
    "CREATE INDEX IF NOT EXISTS idx_mh_users_email ON mh_users(email)",
    "CREATE INDEX IF NOT EXISTS idx_mh_users_is_active ON mh_users(is_active)",
    "CREATE INDEX IF NOT EXISTS idx_mh_users_role_id ON mh_users(role_id)",
    
    # Jobs indexes
    "CREATE INDEX IF NOT EXISTS idx_mh_jobs_title ON mh_jobs(title)",
    "CREATE INDEX IF NOT EXISTS idx_mh_jobs_department ON mh_jobs(department_id)",
    "CREATE INDEX IF NOT EXISTS idx_mh_jobs_department_id ON mh_jobs(department_id)",
    "CREATE INDEX IF NOT EXISTS idx_mh_jobs_location ON mh_jobs(location)",
    "CREATE INDEX IF NOT EXISTS idx_mh_jobs_status ON mh_jobs(status)",
    "CREATE INDEX IF NOT EXISTS idx_mh_jobs_created_at ON mh_jobs(created_at)",
    
    # Departments indexes
    "CREATE INDEX IF NOT EXISTS idx_mh_departments_name ON mh_departments(name)",
    
    # Candidates indexes
    "CREATE INDEX IF NOT EXISTS idx_mh_candidates_email ON mh_candidates(email)",
    "CREATE INDEX IF NOT EXISTS idx_mh_candidates_user_id ON mh_candidates(user_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_candidates_user ON mh_candidates(user_id)",
    
    # Applications indexes
    "CREATE INDEX IF NOT EXISTS idx_mh_applications_applied_at ON mh_applications(applied_at)",
    "CREATE INDEX IF NOT EXISTS idx_mh_applications_candidate_id ON mh_applications(candidate_id)",
    "CREATE INDEX IF NOT EXISTS idx_mh_applications_created ON mh_applications(created_at)",
    "CREATE INDEX IF NOT EXISTS idx_mh_applications_job ON mh_applications(job_id)",
    "CREATE INDEX IF NOT EXISTS idx_mh_applications_job_id ON mh_applications(job_id)",
    "CREATE INDEX IF NOT EXISTS idx_mh_applications_status_id ON mh_applications(status_id)",
    
    # App status indexes
    "CREATE INDEX IF NOT EXISTS idx_mh_app_status_app_id ON mh_app_status(app_id)",
    
    # Interviews indexes
    "CREATE INDEX IF NOT EXISTS idx_interviews_date ON mh_interviews(interview_date)",
    "CREATE INDEX IF NOT EXISTS idx_interviews_hr ON mh_interviews(hr_id)",
    "CREATE INDEX IF NOT EXISTS idx_interviews_status ON mh_interviews(status)",
    "CREATE INDEX IF NOT EXISTS idx_mh_interviews_application_id ON mh_interviews(application_id)",
    "CREATE INDEX IF NOT EXISTS idx_mh_interviews_status ON mh_interviews(status)",
    
    # Interview remarks indexes
    "CREATE INDEX IF NOT EXISTS idx_mh_interview_remarks_interview_id ON mh_interview_remarks(interview_id)",
    "CREATE INDEX IF NOT EXISTS idx_remarks_interview_id ON mh_interview_remarks(interview_id)",
    
    # Interview status history indexes
    "CREATE INDEX IF NOT EXISTS idx_interview_status_history_created_at ON mh_interview_status_history(created_at)",
    "CREATE INDEX IF NOT EXISTS idx_interview_status_history_interview_created ON mh_interview_status_history(interview_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_interview_status_history_interview_id ON mh_interview_status_history(interview_id)",
    
    # Candidates status history indexes
    "CREATE INDEX IF NOT EXISTS idx_ash_applicant_id ON mh_candidates_status_history(applicant_id)",
    "CREATE INDEX IF NOT EXISTS idx_ash_created_at ON mh_candidates_status_history(created_at)",
    "CREATE INDEX IF NOT EXISTS idx_ash_status ON mh_candidates_status_history(status)",
    
    # AI Interview answers indexes
    "CREATE INDEX IF NOT EXISTS idx_ai_interview_answers_application_id ON ai_interview_answers(application_id)",
    "CREATE INDEX IF NOT EXISTS idx_ai_interview_answers_interview_id ON ai_interview_answers(interview_id)",
]


def create_indexes() -> bool:
    """Create indexes using loop."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        for index_sql in INDEXES:
            cursor.execute(index_sql)
        
        conn.commit()
        cursor.close()
        conn.close()
        logger.info(f"{len(INDEXES)} indexes created")
        return True
        
    except Exception as e:
        logger.error(f"Index creation failed: {e}")
        return False


# =============================================================================
# SCHEMA ALTERATIONS - For adding new columns to existing tables
# =============================================================================

ALTERATIONS = [
    ("mh_candidate_resumes", "name", "VARCHAR (255)"),
    ("mh_candidate_resumes", "target_job_title", "VARCHAR (255)"),
    ("mh_candidate_resumes", "share_resume_url", "VARCHAR(2048)"),

    ("mh_candidate_resumes", "is_deleted", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("mh_candidate_resumes", "deleted_at", "TIMESTAMP"),
]



def column_exists(cursor, table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table."""
    cursor.execute("""
        SELECT EXISTS (
            SELECT 1 FROM information_schema.columns 
            WHERE table_schema = 'public' 
            AND table_name = %s 
            AND column_name = %s
        )
    """, (table_name, column_name))
    return cursor.fetchone()[0]


def apply_alterations() -> bool:
    """Apply schema alterations (add new columns to existing tables)."""
    if not ALTERATIONS:
        logger.info("No alterations to apply")
        return True
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        applied = 0
        skipped = 0
        
        for table_name, column_name, column_definition in ALTERATIONS:
            if column_exists(cursor, table_name, column_name):
                logger.info(f"Column '{table_name}.{column_name}' already exists - skipped")
                skipped += 1
            else:
                alter_sql = f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}"
                cursor.execute(alter_sql)
                logger.info(f"Column '{table_name}.{column_name}' added")
                applied += 1
        
        conn.commit()
        cursor.close()
        conn.close()
        logger.info(f"Alterations: {applied} applied, {skipped} skipped")
        return True
        
    except Exception as e:
        logger.error(f"Alteration failed: {e}")
        return False


# =============================================================================
# VIEWS
# =============================================================================

VIEWS = [
    ("mh_hr_status", CREATE_HR_STATUS_VIEW),
    ("recruitment_analytics", CREATE_RECRUITMENT_ANALYTICS_VIEW),
]


def create_views() -> bool:
    """Create views using loop."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        for view_name, view_sql in VIEWS:
            cursor.execute(view_sql)
            logger.info(f"View '{view_name}' created")
        
        conn.commit()
        cursor.close()
        conn.close()
        return True
        
    except Exception as e:
        logger.error(f"View creation failed: {e}")
        return False


# =============================================================================
# DEFAULT DATA - Load from JSON file
# =============================================================================

def load_default_data() -> dict:
    """Load default data from JSON file."""
    if DEFAULT_DATA_FILE.exists():
        with open(DEFAULT_DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def _merge_permission_row_with_same_code(cursor, seed_id: int, code: str) -> None:
    """
    If mh_permissions has this code on another id, move role links to seed_id and delete
    the duplicate row so ON CONFLICT (id) upserts do not violate mh_permissions_code_key.
    """
    cursor.execute(
        """
        SELECT id FROM mh_permissions
        WHERE code = %s AND id <> %s
        """,
        (code, seed_id),
    )
    row = cursor.fetchone()
    if not row:
        return
    other_id = row[0]
    cursor.execute(
        """
        INSERT INTO mh_role_permissions (role_id, permission_id)
        SELECT role_id, %s
        FROM mh_role_permissions
        WHERE permission_id = %s
        ON CONFLICT (role_id, permission_id) DO NOTHING
        """,
        (seed_id, other_id),
    )
    cursor.execute(
        "DELETE FROM mh_role_permissions WHERE permission_id = %s",
        (other_id,),
    )
    cursor.execute("DELETE FROM mh_permissions WHERE id = %s", (other_id,))


def insert_default_data() -> bool:
    """Insert default data from JSON only where rows are missing (NOT EXISTS), safe to re-run."""
    try:
        data = load_default_data()
        if not data:
            logger.warning("No default data found")
            return True
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Roles — insert only if this id is not already present
        if 'roles' in data:
            for role in data['roles']:
                cursor.execute(
                    """
                    INSERT INTO mh_roles (id, name, description)
                    SELECT %s, %s, %s
                    WHERE NOT EXISTS (SELECT 1 FROM mh_roles r WHERE r.id = %s)
                    """,
                    (role['id'], role['name'], role['description'], role['id']),
                )
            cursor.execute("SELECT setval('mh_roles_id_seq', COALESCE((SELECT MAX(id) FROM mh_roles), 1))")
            logger.info(f"{len(data['roles'])} roles processed (skipped if already present)")
        
        # Statuses — insert only if this id is not already present (Hold id=18 is handled only in migrate_hold_status)
        if 'statuses' in data:
            n_status = 0
            for status in data['statuses']:
                if status["id"] == HOLD_STATUS_ID:
                    continue
                cursor.execute(
                    """
                    INSERT INTO mh_status (id, status, description)
                    SELECT %s, %s, %s
                    WHERE NOT EXISTS (SELECT 1 FROM mh_status s WHERE s.id = %s)
                    """,
                    (status['id'], status['status'], status['description'], status['id']),
                )
                n_status += 1
            cursor.execute("SELECT setval('mh_status_id_seq', COALESCE((SELECT MAX(id) FROM mh_status), 1))")
            logger.info(
                f"{n_status} statuses processed from JSON (skipped if already present; Hold id={HOLD_STATUS_ID} is a separate step)"
            )
        
        # Permissions — upsert by id; merge duplicate codes first (same code, wrong id)
        if 'permissions' in data:
            for perm in sorted(data["permissions"], key=lambda p: p["id"]):
                _merge_permission_row_with_same_code(
                    cursor, perm["id"], perm["code"]
                )
                cursor.execute(
                    """
                    INSERT INTO mh_permissions (id, module_name, action, code)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        module_name = EXCLUDED.module_name,
                        action = EXCLUDED.action,
                        code = EXCLUDED.code
                    """,
                    (
                        perm['id'],
                        perm['module_name'],
                        perm['action'],
                        perm['code'],
                    ),
                )
            cursor.execute(
                "SELECT setval('mh_permissions_id_seq', COALESCE((SELECT MAX(id) FROM mh_permissions), 1))"
            )
            logger.info(f"{len(data['permissions'])} permissions processed (upsert by id, duplicate codes merged)")
        
        # Role-Permissions — link only if that (role_id, permission_id) pair does not exist
        if 'role_permissions' in data:
            code_by_seed_perm_id = {p["id"]: p["code"] for p in data.get("permissions", [])}
            for rp in data['role_permissions']:
                seed_pid = rp["permission_id"]
                code = code_by_seed_perm_id.get(seed_pid)
                if code:
                    cursor.execute(
                        """
                        INSERT INTO mh_role_permissions (role_id, permission_id)
                        SELECT %s, p.id
                        FROM mh_permissions p
                        WHERE p.code = %s
                          AND NOT EXISTS (
                              SELECT 1 FROM mh_role_permissions x
                              WHERE x.role_id = %s AND x.permission_id = p.id
                          )
                        """,
                        (rp["role_id"], code, rp["role_id"]),
                    )
                else:
                    cursor.execute(
                        """
                        INSERT INTO mh_role_permissions (role_id, permission_id)
                        SELECT %s, %s
                        WHERE NOT EXISTS (
                            SELECT 1 FROM mh_role_permissions rp
                            WHERE rp.role_id = %s AND rp.permission_id = %s
                        )
                        """,
                        (rp["role_id"], seed_pid, rp["role_id"], seed_pid),
                    )
            logger.info(f"{len(data['role_permissions'])} role-permissions processed (skipped if link exists)")
        
        conn.commit()
        cursor.close()
        conn.close()
        return True
        
    except Exception as e:
        logger.error(f"Default data insertion failed: {e}")
        return False


# =============================================================================
# TRIGGERS
# =============================================================================

def create_triggers() -> bool:
    """Create update timestamp triggers."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Create trigger function for updated_at
        cursor.execute("""
            CREATE OR REPLACE FUNCTION update_updated_at_column()
            RETURNS TRIGGER AS $$
            BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
            $$ LANGUAGE plpgsql;
        """)
        
        # Tables that need updated_at trigger with their trigger names
        trigger_tables = [
            ('mh_users', 'set_timestamp_mh_users'),
            ('mh_jobs', 'set_timestamp_mh_jobs'),
            ('mh_candidates', 'set_timestamp_mh_candidates'),
            ('mh_applications', 'set_timestamp_mh_applications'),
            ('mh_interviews', 'trg_set_updated_at_interviews'),
            ('mh_departments', 'trg_mh_departments_updated_at'),
        ]
        
        for table, trigger_name in trigger_tables:
            cursor.execute(f"""
                DO $$ BEGIN 
                    CREATE TRIGGER {trigger_name}
                    BEFORE UPDATE ON {table}
                    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
                EXCEPTION WHEN duplicate_object THEN NULL; END $$;
            """)
        
        # Create trigger function for updating hired_date when status changes to hired
        cursor.execute("""
            CREATE OR REPLACE FUNCTION update_hired_date()
            RETURNS TRIGGER AS $$
            BEGIN
                IF NEW.status_id = 12 THEN
                    UPDATE mh_jobs SET hired_date = NOW() 
                    WHERE id = (SELECT job_id FROM mh_applications WHERE id = NEW.app_id);
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;
        """)
        
        # Create trigger for hired_date update
        cursor.execute("""
            DO $$ BEGIN 
                CREATE TRIGGER trigger_update_hired_date
                AFTER INSERT ON mh_app_status
                FOR EACH ROW EXECUTE FUNCTION update_hired_date();
            EXCEPTION WHEN duplicate_object THEN NULL; END $$;
        """)
        
        conn.commit()
        cursor.close()
        conn.close()
        logger.info(f"{len(trigger_tables) + 1} triggers created")
        return True
        
    except Exception as e:
        logger.error(f"Trigger creation failed: {e}")
        return False


# =============================================================================
# ADDITIONAL DATA MIGRATIONS (SCRIPTS)
# =============================================================================
# Resume backfill (scripts/migrate_resumes_to_candidate_resumes.py) is not run
# as part of this pipeline; run that script manually if needed.


def migrate_candidates_create_all_permission() -> bool:
    """
    Ensure mh_permissions contains candidates_create_all (insert only if missing).
    Grant to admin/hr/manager only when that role-permission link is missing.

    Removes this permission from the candidate role if it was assigned by mistake.
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO mh_permissions (module_name, action, code)
            SELECT 'candidates', 'create_all', 'candidates_create_all'
            WHERE NOT EXISTS (
                SELECT 1 FROM mh_permissions WHERE code = 'candidates_create_all'
            );
            """
        )
        cursor.execute(
            """
            DELETE FROM mh_role_permissions rp
            USING mh_permissions p, mh_roles r
            WHERE rp.permission_id = p.id
              AND r.id = rp.role_id
              AND p.code = 'candidates_create_all'
              AND LOWER(r.name) = 'candidate';
            """
        )
        cursor.execute(
            """
            INSERT INTO mh_role_permissions (role_id, permission_id)
            SELECT r.id, p.id
            FROM mh_roles r
            CROSS JOIN mh_permissions p
            WHERE p.code = 'candidates_create_all'
              AND LOWER(r.name) IN ('admin', 'hr', 'manager')
              AND NOT EXISTS (
                  SELECT 1 FROM mh_role_permissions x
                  WHERE x.role_id = r.id AND x.permission_id = p.id
              );
            """
        )
        conn.commit()
        cursor.close()
        conn.close()
        logger.info("candidates_create_all permission migration completed")
        return True
    except Exception as e:
        logger.error(f"candidates_create_all permission migration failed: {e}")
        return False


# Application pipeline status; must match default_data.json id 18
HOLD_STATUS_ID = 18
HOLD_STATUS_LABEL = "Hold"
HOLD_STATUS_DESCRIPTION = "Application on hold by HR"


def migrate_hold_status() -> bool:
    """
    Ensure mh_status has Hold (id=18). Rows in mh_app_status reference status_id here.
    Idempotent: insert if missing; upsert label/description to match seed.
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO mh_status (id, status, description)
            VALUES (%s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                status = EXCLUDED.status,
                description = EXCLUDED.description
            """,
            (HOLD_STATUS_ID, HOLD_STATUS_LABEL, HOLD_STATUS_DESCRIPTION),
        )
        cursor.execute(
            "SELECT setval('mh_status_id_seq', COALESCE((SELECT MAX(id) FROM mh_status), 1))"
        )
        conn.commit()
        cursor.close()
        conn.close()
        logger.info(f"Hold status (mh_status id={HOLD_STATUS_ID}) ensured")
        return True
    except Exception as e:
        logger.error(f"Hold status migration failed: {e}")
        return False


def run_candidate_resume_id_migration() -> bool:
    """
    Run the candidate_resume_id column/index migration from
    scripts/migrate_add_candidate_resume_id.py.
    """
    try:
        from scripts.migrate_add_candidate_resume_id import (  # type: ignore
            run_migration as run_candidate_resume_id,
        )
        run_candidate_resume_id()
        logger.info("Candidate resume id migration completed")
        return True
    except Exception as e:
        logger.error(f"Candidate resume id migration failed: {e}")
        return False


def migrate_backfill_share_resume_urls() -> bool:
    """
    One-time gap-fill: set mh_candidate_resumes.share_resume_url where NULL.
    Idempotent — only rows still NULL are updated. Uses modules.utils.resum.
    """
    try:
        from modules.utils.resum import (
            backfill_null_share_resume_urls,
            column_exists,
            table_exists,
        )

        conn = get_db_connection()
        cursor = conn.cursor()
        if not table_exists(cursor, "mh_candidate_resumes"):
            cursor.close()
            conn.close()
            logger.info("Backfill share_resume_url skipped: mh_candidate_resumes missing")
            return True
        if not column_exists(cursor, "mh_candidate_resumes", "share_resume_url"):
            cursor.close()
            conn.close()
            logger.info("Backfill share_resume_url skipped: column share_resume_url missing")
            return True
        cursor.close()
        conn.close()

        conn = get_db_connection()
        backfill_null_share_resume_urls(conn)
        conn.close()
        return True
    except Exception as e:
        logger.error(f"Backfill share_resume_url failed: {e}")
        return False


# =============================================================================
# MIGRATION ORCHESTRATION (gap-fill steps + logging)
# =============================================================================

# Short CLI aliases -> canonical step titles from get_migration_steps()
STEP_ALIASES = {
    "database": "Database Creation",
    "tables": "Table Creation",
    "alter": "Schema Alterations",
    "alterations": "Schema Alterations",
    "indexes": "Index Creation",
    "triggers": "Trigger Creation",
    "views": "View Creation",
    "default-data": "Default Data",
    "default_data": "Default Data",
    "hold": "Hold status (mh_status)",
    "hold-status": "Hold status (mh_status)",
    "candidates-create-all": "Candidates Create All Permission",
    "candidates_create_all": "Candidates Create All Permission",
    "users": "Default Users",
    "resume-id": "Candidate Resume Id Migration",
    "resume_id": "Candidate Resume Id Migration",
    "share-resume-url": "Backfill share_resume_url",
    "share_resume_url": "Backfill share_resume_url",
    "share-url": "Backfill share_resume_url",
}


def log_migration_step_result(step_name: str, ok: bool, note: Optional[str] = None) -> None:
    """Record step outcome in mh_schema_migration_log when that table exists."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'mh_schema_migration_log'
            )
            """
        )
        if not cursor.fetchone()[0]:
            cursor.close()
            conn.close()
            return
        cursor.execute(
            """
            INSERT INTO mh_schema_migration_log (step_name, last_run_at, last_ok, note)
            VALUES (%s, NOW(), %s, %s)
            ON CONFLICT (step_name) DO UPDATE SET
                last_run_at = EXCLUDED.last_run_at,
                last_ok = EXCLUDED.last_ok,
                note = EXCLUDED.note
            """,
            (step_name, ok, note),
        )
        conn.commit()
        cursor.close()
        conn.close()
    except Exception as e:
        logger.warning(f"Could not write migration log for '{step_name}': {e}")


def resolve_step_filters(
    filters: List[str], all_steps: List[Tuple[str, Callable[[], bool]]]
) -> Optional[List[Tuple[str, Callable[[], bool]]]]:
    """Map user-provided step names/aliases to an ordered subset of all_steps."""
    title_order = [t for t, _ in all_steps]
    by_title = {t: fn for t, fn in all_steps}
    title_set = set(by_title.keys())
    resolved_order: List[str] = []
    for raw in filters:
        key = raw.strip()
        if not key:
            continue
        low = key.lower()
        if low in STEP_ALIASES:
            canonical = STEP_ALIASES[low]
        elif key in title_set:
            canonical = key
        else:
            canonical = None
            for t in title_set:
                tl = t.lower()
                if tl == low or tl.replace(" ", "-") == low:
                    canonical = t
                    break
        if not canonical or canonical not in by_title:
            logger.error(f"Unknown migration step: {raw!r}. Use --list-steps.")
            return None
        if canonical not in resolved_order:
            resolved_order.append(canonical)
    return [(t, by_title[t]) for t in title_order if t in resolved_order]


def print_migration_gap_report() -> bool:
    """Read-only report: missing tables and candidates_create_all permission state."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        logger.info("--- Gap report (read-only) ---")
        missing_tables: List[str] = []
        for table_name, _ in TABLES:
            if table_name == "extensions":
                continue
            if not table_exists(cursor, table_name):
                missing_tables.append(table_name)
        if missing_tables:
            logger.info(f"Missing tables: {', '.join(missing_tables)}")
        else:
            logger.info("All registered tables present.")

        cursor.execute(
            "SELECT EXISTS (SELECT 1 FROM mh_permissions WHERE code = 'candidates_create_all')"
        )
        if cursor.fetchone()[0]:
            cursor.execute(
                """
                SELECT r.name
                FROM mh_role_permissions rp
                JOIN mh_permissions p ON p.id = rp.permission_id
                JOIN mh_roles r ON r.id = rp.role_id
                WHERE p.code = 'candidates_create_all'
                ORDER BY r.name
                """
            )
            roles = [row[0] for row in cursor.fetchall()]
            logger.info(f"candidates_create_all -> roles: {roles}")
        else:
            logger.info("Permission candidates_create_all: MISSING from mh_permissions")

        cursor.close()
        conn.close()
        logger.info("--- End gap report ---")
        return True
    except Exception as e:
        logger.error(f"Gap report failed (is the database reachable?): {e}")
        return False


def get_migration_steps() -> List[Tuple[str, Callable[[], bool]]]:
    """Ordered migration steps. Each step is idempotent / gap-fill where applicable."""
    return [
        ("Database Creation", create_database_if_not_exists),
        ("Table Creation", create_tables),
        ("Schema Alterations", apply_alterations),
        ("Index Creation", create_indexes),
        ("Trigger Creation", create_triggers),
        ("View Creation", create_views),
        ("Default Data", insert_default_data),
        ("Hold status (mh_status)", migrate_hold_status),
        ("Candidates Create All Permission", migrate_candidates_create_all_permission),
        ("Default Users", insert_default_users),
        ("Candidate Resume Id Migration", run_candidate_resume_id_migration),
        ("Backfill share_resume_url", migrate_backfill_share_resume_urls),
    ]


def migration_database_reports_up_to_date(
    steps: List[Tuple[str, Callable[[], bool]]],
) -> bool:
    """
    Return True if mh_schema_migration_log has last_ok for every current step
    and Hold (mh_status) row is present. Used to skip a full re-run when deploy reuses an already-migrated DB.
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'mh_schema_migration_log'
            )
            """
        )
        if not cursor.fetchone()[0]:
            cursor.close()
            conn.close()
            return False
        for step_name, _ in steps:
            cursor.execute(
                """
                SELECT last_ok FROM mh_schema_migration_log
                WHERE step_name = %s
                """,
                (step_name,),
            )
            row = cursor.fetchone()
            if row is None or not row[0]:
                cursor.close()
                conn.close()
                return False
        cursor.execute(
            """
            SELECT 1 FROM mh_status
            WHERE id = %s AND LOWER(TRIM(status)) = LOWER(%s)
            """,
            (HOLD_STATUS_ID, HOLD_STATUS_LABEL),
        )
        if cursor.fetchone() is None:
            cursor.close()
            conn.close()
            return False
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        logger.info(f"Migration preflight: database not considered up to date ({e})")
        return False


def run_migration(
    step_filters: Optional[List[str]] = None,
    *,
    incremental: bool = False,
) -> bool:
    """
    Run database migration. Each step applies only missing schema/data where supported:
    - tables: skip if exist
    - columns: add only if missing
    - indexes/triggers: IF NOT EXISTS / duplicate-safe
    - default data: ON CONFLICT DO NOTHING
    - permission migration: ON CONFLICT + repair
    """
    start_time = datetime.now()

    logger.info("=" * 60)
    logger.info("MODERN HIRE DATABASE MIGRATION (gap-fill safe re-runs)")
    logger.info(f"Database: {settings.DB_NAME}")
    logger.info(f"Host: {settings.DB_HOST}:{settings.DB_PORT}")
    if incremental:
        logger.info("Mode: incremental (same steps; each step fills gaps only)")
    if step_filters:
        logger.info(f"Steps filter: {step_filters}")
    logger.info("=" * 60)

    all_steps = get_migration_steps()
    steps = all_steps
    if step_filters:
        resolved = resolve_step_filters(step_filters, all_steps)
        if resolved is None:
            return False
        steps = resolved
    elif not settings.MIGRATION_RUN_SHARE_RESUME_BACKFILL:
        steps = [
            (t, f)
            for t, f in all_steps
            if t != "Backfill share_resume_url"
        ]
        logger.info(
            "Skipping Backfill share_resume_url (MIGRATION_RUN_SHARE_RESUME_BACKFILL=false); "
            "run manually: python -m db.migrations.migrate_modern_hire_schema --steps share-resume-url"
        )

    if (
        settings.MIGRATION_SKIP_WHEN_UP_TO_DATE
        and not step_filters
        and migration_database_reports_up_to_date(steps)
    ):
        logger.info(
            f"Database migration skipped: all logged steps succeeded and Hold status (mh_status id={HOLD_STATUS_ID}) is present."
        )
        # Share-resume backfill is idempotent (NULL rows only). Skipping the full
        # migration must not skip this, or new resumes never get URLs until schema changes.
        if settings.MIGRATION_RUN_SHARE_RESUME_BACKFILL:
            logger.info(
                "Running idempotent Backfill share_resume_url (still runs when migration is skipped)..."
            )
            ok = migrate_backfill_share_resume_urls()
            log_migration_step_result("Backfill share_resume_url", ok, note="after_skip")
            if not ok:
                return False
        return True

    for step_name, step_func in steps:
        logger.info(f"\n>> {step_name}...")
        ok = step_func()
        log_migration_step_result(step_name, ok)
        if not ok:
            logger.error(f"Migration failed at: {step_name}")
            return False

    duration = (datetime.now() - start_time).total_seconds()

    logger.info("\n" + "=" * 60)
    logger.info("MIGRATION COMPLETED SUCCESSFULLY!")
    logger.info(f"Duration: {duration:.2f}s")
    logger.info("=" * 60)

    return True


def _list_step_names() -> None:
    for title, _ in get_migration_steps():
        logger.info(f"  - {title}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Modern Hire DB migration. Steps are safe to re-run (gap-fill)."
    )
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Log incremental mode (behavior matches default: each step only adds missing objects)",
    )
    parser.add_argument(
        "--steps",
        nargs="+",
        metavar="STEP",
        help="Run only these steps (full title, or alias: see --list-steps)",
    )
    parser.add_argument(
        "--list-steps",
        action="store_true",
        help="Print canonical step names and exit",
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="Print gap report (missing tables / permission) and exit",
    )
    args = parser.parse_args()

    if args.list_steps:
        logger.info("Migration steps (use with --steps):")
        _list_step_names()
        logger.info("Aliases: " + ", ".join(f"{k} -> {v}" for k, v in sorted(STEP_ALIASES.items())))
        sys.exit(0)

    if args.report:
        ok = print_migration_gap_report()
        sys.exit(0 if ok else 1)

    success = run_migration(step_filters=args.steps, incremental=args.incremental)
    sys.exit(0 if success else 1)
