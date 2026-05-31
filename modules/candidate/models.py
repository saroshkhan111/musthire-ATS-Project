import uuid
from typing import Optional



CREATE_CANDIDATE_TABLE = """
CREATE TABLE IF NOT EXISTS mh_candidates (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES mh_users(id),    
    first_name VARCHAR(255) NOT NULL,
    last_name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    phone VARCHAR(50),
    address VARCHAR(255) NOT NULL,
    current_position VARCHAR(255) NOT NULL,
    years_experience VARCHAR(50) NOT NULL,
    stack TEXT[],
    skills TEXT[] NOT NULL,
    linkedin_url VARCHAR(255),
    summary TEXT,
    expected_salary VARCHAR(100),
    last_education TEXT,
    joining_availability VARCHAR(100),
    resume_url VARCHAR,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted INTEGER DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_mh_candidates_email ON mh_candidates (email);
CREATE INDEX IF NOT EXISTS idx_mh_candidates_user_id ON mh_candidates (user_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_candidates_user ON mh_candidates (user_id);
"""

# Insert Candidate Query
INSERT_CANDIDATE_QUERY = """
INSERT INTO mh_candidates (
    id,
    user_id,
    first_name,
    last_name,
    email,
    phone,
    address,
    current_position,
    years_experience,
    stack,
    skills,
    linkedin_url,
    summary,
    expected_salary,
    last_education,
    joining_availability,
    resume_url,
    metadata
) VALUES (%s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s,
    %s)
"""

UPLOAD_RESUME_QUERY = """
UPDATE mh_candidates SET resume_url = %s WHERE user_id = %s
"""

COUNT_CANDIDATES_QUERY = """
SELECT COUNT(*) FROM mh_candidates
"""
GET_CANDIDATE_BY_EMAIL_QUERY = """
SELECT * FROM mh_candidates WHERE email = %s
"""

GET_CANDIDATE_BY_USER_ID_QUERY = """
SELECT * FROM mh_candidates WHERE user_id = %s
"""


# Get Candidate by ID Query
GET_CANDIDATE_BY_ID_QUERY = """
SELECT c.*, u.email as user_email
FROM mh_candidates c
LEFT JOIN mh_users u ON c.user_id = u.id
WHERE c.id = %s
"""



GET_CANDIDATES_COUNT_QUERY="""
SELECT COUNT(*) as total
FROM mh_candidates c
WHERE 1=1 {query_string}
"""


GET_CANDIDATES_QUERY = """
SELECT 
    c.*, 
    u.email as user_email,
    COUNT(*) OVER() AS total_count
FROM mh_candidates c
LEFT JOIN mh_users u ON c.user_id = u.id
WHERE 1=1 {query_string}
ORDER BY c.created_at DESC
LIMIT %s OFFSET %s
"""



# Update Candidate Query
UPDATE_CANDIDATE_QUERY = """
UPDATE mh_candidates SET 
   first_name = %s,
    last_name = %s,
    email = %s,
    phone = %s,
    address = %s,
    current_position = %s,
    years_experience = %s,
    stack = %s,
    skills = %s,
    linkedin_url = %s,
    summary = %s,
    expected_salary = %s,
    last_education = %s,
    joining_availability = %s,
    resume_url = %s,
    metadata = %s,
    updated_at = CURRENT_TIMESTAMP
WHERE id = %s
"""

# Delete Candidate Query
DELETE_CANDIDATE_QUERY = """
DELETE FROM mh_candidates WHERE id = %s
"""

# Get Candidates by Job ID Query
GET_CANDIDATES_BY_JOB_QUERY = """
SELECT c.*, u.email as user_email
FROM mh_candidates c
LEFT JOIN mh_users u ON c.user_id = u.id
ORDER BY c.created_at DESC
"""

# Search Candidates Query
SEARCH_CANDIDATES_QUERY = """
SELECT c.*, u.email as user_email
FROM mh_candidates c
LEFT JOIN mh_users u ON c.user_id = u.id
WHERE (LOWER(c.first_name) LIKE LOWER(%s) OR LOWER(c.last_name) LIKE LOWER(%s) 
       OR LOWER(c.email) LIKE LOWER(%s) OR LOWER(c.summary) LIKE LOWER(%s))
ORDER BY c.created_at DESC
LIMIT %s OFFSET %s
"""
DELETE_RESUME_QUERY = """
UPDATE mh_candidates SET resume_url = NULL WHERE user_id = %s
"""



def build_candidate_filters(search: Optional[str] = None) -> tuple[str, list]:
    filters = []
    params = []

    filters.append("AND c.is_deleted = 0")

    if search:
        filters.append("""
        AND (
            LOWER(c.first_name) LIKE LOWER(%s)
            OR LOWER(c.last_name) LIKE LOWER(%s)
            OR LOWER(c.email) LIKE LOWER(%s)
            OR LOWER(c.summary) LIKE LOWER(%s)
            OR LOWER(array_to_string(c.stack, ' ')) LIKE LOWER(%s)
            OR LOWER(array_to_string(c.skills, ' ')) LIKE LOWER(%s)
            OR LOWER(c.current_position) LIKE LOWER(%s)
            OR LOWER(CONCAT(c.first_name, ' ', c.last_name)) LIKE LOWER(%s)
        )
        """)

        search_param = f"%{search}%"
        params.extend([search_param] * 8)

    return " ".join(filters), params



def generate_candidate_id() -> str:
    """Generate a unique candidate ID."""
    return str(uuid.uuid4())



UPDATE_USER_PROFILE_COMPLETE_QUERY = """
UPDATE MH_USERS 
SET is_profile_complete = TRUE 
WHERE id = %s
"""

# Migrate expected_salary column to VARCHAR if it was created as NUMERIC
MIGRATE_EXPECTED_SALARY_TO_VARCHAR = """
ALTER TABLE mh_candidates
ALTER COLUMN expected_salary TYPE VARCHAR(100) USING expected_salary::VARCHAR;
"""

GET_CANDIDATE_RESUME_QUERY = """
SELECT resume_url FROM mh_candidates WHERE user_id = %s
"""




SOFT_DELETE = """
UPDATE mh_candidates
SET is_deleted = 1
WHERE id = %s AND is_deleted = 0
"""


# ============================================================
# APP STATUS ENUM TYPE (for candidates_status_history)
# ============================================================
CREATE_APP_STATUS_TYPE = """
DO $$ BEGIN
    CREATE TYPE app_status AS ENUM (
        'applied',
        'screening',
        'interview',
        'offer',
        'hired',
        'rejected'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;
"""

# ============================================================
# CANDIDATES STATUS HISTORY TABLE
# ============================================================
CREATE_CANDIDATES_STATUS_HISTORY_TABLE = """
CREATE TABLE IF NOT EXISTS mh_candidates_status_history (
    id BIGSERIAL PRIMARY KEY,
    applicant_id INTEGER NOT NULL REFERENCES applicants(id) ON DELETE CASCADE,
    status app_status NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ash_applicant_id ON mh_candidates_status_history (applicant_id);
CREATE INDEX IF NOT EXISTS idx_ash_created_at ON mh_candidates_status_history (created_at);
CREATE INDEX IF NOT EXISTS idx_ash_status ON mh_candidates_status_history (status);
"""

# -----------------------------------------------------------------------------
# Multiple resumes per candidate (mh_candidate_resumes)
# -----------------------------------------------------------------------------

CREATE_CANDIDATE_RESUMES_TABLE = """
CREATE TABLE IF NOT EXISTS mh_candidate_resumes (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    candidate_id UUID NOT NULL REFERENCES mh_candidates(id) ON DELETE CASCADE,
    resume_url VARCHAR NOT NULL,
    name VARCHAR (255),
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at TIMESTAMP,
    target_job_title VARCHAR (255),
    share_resume_url VARCHAR(2048),
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    extracted_data JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX idx_one_primary_per_candidate
ON mh_candidate_resumes (candidate_id)
WHERE is_primary = TRUE;

CREATE INDEX IF NOT EXISTS idx_mh_candidate_resumes_candidate_id 
ON mh_candidate_resumes (candidate_id);

CREATE INDEX IF NOT EXISTS idx_mh_candidate_resumes_created_at 
ON mh_candidate_resumes (created_at);


CREATE INDEX IF NOT EXISTS idx_mh_candidate_resumes_active
ON mh_candidate_resumes (candidate_id, is_deleted)
"""

ADD_EXTRACTED_DATA_COLUMN = """
ALTER TABLE mh_candidate_resumes 
ADD COLUMN IF NOT EXISTS extracted_data JSONB;
"""

ADD_SHARE_RESUME_URL_COLUMN = """
ALTER TABLE mh_candidate_resumes
ADD COLUMN IF NOT EXISTS share_resume_url VARCHAR(2048);
"""

UPDATE_SHARE_RESUME_URL_QUERY = """
UPDATE mh_candidate_resumes
SET share_resume_url = %s
WHERE id = %s
RETURNING id, share_resume_url;
"""

INSERT_CANDIDATE_RESUME_QUERY = """
INSERT INTO mh_candidate_resumes (
    id, candidate_id, resume_url, is_primary, extracted_data, name, target_job_title, share_resume_url
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
RETURNING id, candidate_id, resume_url, is_primary, extracted_data, name, target_job_title, share_resume_url, created_at;
"""

GET_RESUMES_BY_CANDIDATE_QUERY = """
SELECT id, candidate_id, resume_url, is_primary, extracted_data, name,
       target_job_title, share_resume_url, created_at
FROM mh_candidate_resumes
WHERE candidate_id = %s
AND is_deleted = FALSE
ORDER BY is_primary DESC, created_at DESC;
"""

GET_PRIMARY_RESUME_QUERY = """
SELECT id, resume_url
FROM mh_candidate_resumes
WHERE candidate_id = %s AND is_primary = TRUE
AND is_deleted = FALSE
LIMIT 1;
"""

GET_RESUME_BY_ID_QUERY = """
SELECT id, candidate_id, resume_url, is_primary, extracted_data, name, target_job_title, created_at
FROM mh_candidate_resumes
WHERE id = %s AND candidate_id = %s
AND is_deleted = FALSE;
"""
UPDATE_CANDIDATE_RESUME_METADATA_QUERY = """
UPDATE mh_candidate_resumes
SET
   name = COALESCE(%s, name),
   target_job_title = COALESCE(%s, target_job_title)
WHERE id = %s
RETURNING id, candidate_id, resume_url, is_primary, extracted_data, name, target_job_title, created_at;
"""


GET_RESUME_EXTRACTED_DATA_QUERY = """
SELECT r.id, r.candidate_id, r.resume_url, r.extracted_data, r.created_at,
       c.user_id
FROM mh_candidate_resumes r
JOIN mh_candidates c ON r.candidate_id = c.id
WHERE r.id = %s
AND r.is_deleted = FALSE;
"""

SET_PRIMARY_RESUME_QUERY_OFF = """
UPDATE mh_candidate_resumes
SET is_primary = FALSE
WHERE candidate_id = %s;
"""

SET_PRIMARY_RESUME_QUERY_ON = """
UPDATE mh_candidate_resumes
SET is_primary = TRUE
WHERE id = %s 
  AND candidate_id = %s 
  AND is_deleted = FALSE;
"""

DELETE_CANDIDATE_RESUME_QUERY = """
UPDATE mh_candidate_resumes
SET is_deleted = TRUE,
    deleted_at = CURRENT_TIMESTAMP,
    is_primary = FALSE
WHERE id = %s
  AND candidate_id = %s
  AND is_deleted = FALSE;
"""

COUNT_RESUMES_BY_CANDIDATE_QUERY = """
SELECT COUNT(*)
FROM mh_candidate_resumes
WHERE candidate_id = %s
AND is_deleted = FALSE;
"""

RESUME_USED_IN_APPLICATION_QUERY = """
SELECT 1
FROM mh_applications
WHERE candidate_resume_id = %s
LIMIT 1;
"""

INSERT_CANDIDATES_STATUS_HISTORY = """
INSERT INTO mh_candidates_status_history (applicant_id, status)
VALUES (%s, %s)
RETURNING id, applicant_id, status, created_at;
"""

GET_CANDIDATES_STATUS_HISTORY = """
SELECT id, applicant_id, status, created_at
FROM mh_candidates_status_history
WHERE applicant_id = %s
ORDER BY created_at ASC;
"""


# ============================================================
# HR STATUS VIEW (not a table - it's a view based on candidates_status_history)
# ============================================================
CREATE_HR_STATUS_VIEW = """
CREATE OR REPLACE VIEW mh_hr_status AS
WITH ranked AS (
    SELECT applicant_id, status, created_at,
           ROW_NUMBER() OVER (PARTITION BY applicant_id ORDER BY created_at DESC) AS rn
    FROM mh_candidates_status_history
)
SELECT applicant_id, status, created_at AS status_at
FROM ranked WHERE rn = 1;
"""

GET_HR_STATUS = """
SELECT applicant_id, status, status_at
FROM mh_hr_status
WHERE applicant_id = %s
ORDER BY status_at DESC;
"""