import uuid
from typing import Optional

CREATE_APPLICATION_TABLE = """
CREATE TABLE IF NOT EXISTS mh_applications (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL,
    user_id UUID REFERENCES mh_users(id) ON DELETE CASCADE,
    status_id INTEGER NOT NULL DEFAULT 1,
    cover_letter TEXT,
    notes TEXT,
    score INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    applied_at TIMESTAMP DEFAULT NOW(),
    progress INTEGER,
    priority VARCHAR(10) DEFAULT 'Medium',
    recruiter_id UUID,
    match_level VARCHAR(50),
    matching_skills JSONB,
    missing_skills JSONB,
    recommendation TEXT,
    candidate_id UUID NOT NULL REFERENCES mh_candidates(id) ON DELETE CASCADE,
    candidate_resume_id UUID REFERENCES mh_candidate_resumes(id) ON DELETE SET NULL,
    CONSTRAINT mh_applications_priority_check CHECK (priority IN ('High', 'Medium', 'Low'))
);

CREATE INDEX IF NOT EXISTS idx_mh_applications_applied_at ON mh_applications (applied_at);
CREATE INDEX IF NOT EXISTS idx_mh_applications_candidate_id ON mh_applications (candidate_id);
CREATE INDEX IF NOT EXISTS idx_mh_applications_created ON mh_applications (created_at);
CREATE INDEX IF NOT EXISTS idx_mh_applications_job ON mh_applications (job_id);
CREATE INDEX IF NOT EXISTS idx_mh_applications_job_id ON mh_applications (job_id);
CREATE INDEX IF NOT EXISTS idx_mh_applications_status_id ON mh_applications (status_id);
CREATE INDEX IF NOT EXISTS idx_mh_applications_resume_id ON mh_applications (candidate_resume_id);
"""

# Each row is a status event; status_id references mh_status (seed includes id 18 = Hold).
CREATE_APP_STATUS="""
CREATE TABLE IF NOT EXISTS public.mh_app_status
(
    id uuid NOT NULL DEFAULT uuid_generate_v4(),
    app_id uuid NOT NULL,
    status_id INTEGER NOT NULL,
    remarks text,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    created_by uuid NOT NULL,
    CONSTRAINT mh_app_status_pkey PRIMARY KEY (id),
    CONSTRAINT fk_app FOREIGN KEY (app_id)
        REFERENCES public.mh_applications (id) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_mh_app_status_app_id ON mh_app_status (app_id);
"""

# Update application's current status (mh_applications.status_id)
UPDATE_APPLICATION_STATUS_QUERY = """
UPDATE mh_applications
SET status_id = %s, updated_at = CURRENT_TIMESTAMP
WHERE id = %s
RETURNING *;
"""

UPDATE_APPLICATION_STATUS_FOR_OWNER_QUERY = """
UPDATE mh_applications
SET status_id = %s, updated_at = CURRENT_TIMESTAMP
WHERE id = %s::uuid AND user_id = %s::uuid
RETURNING *;
"""

# Update a single row in mh_app_status by id and app_id (application_id)
UPDATE_APP_STATUS_SQL = """
UPDATE mh_app_status
SET status_id = COALESCE(%s, status_id),
    remarks = COALESCE(%s, remarks)
WHERE id = %s::uuid
RETURNING id, app_id, status_id, remarks, created_at, created_by;
"""

# Same as UPDATE_APP_STATUS_SQL but only affects the row if the linked application belongs to user_id.
UPDATE_APP_STATUS_FOR_OWNER_SQL = """
UPDATE mh_app_status s
SET status_id = COALESCE(%s, s.status_id),
    remarks = COALESCE(%s, s.remarks)
FROM mh_applications a
WHERE s.id = %s::uuid
  AND s.app_id = a.id
  AND a.user_id = %s::uuid
RETURNING s.id, s.app_id, s.status_id, s.remarks, s.created_at, s.created_by;
"""

# Used when UPDATE_APP_STATUS_FOR_OWNER_SQL affects 0 rows: distinguish 403 vs 404 / edge cases.
APP_STATUS_OWNERSHIP_FOR_USER_SQL = """
SELECT 1 AS ok
FROM mh_app_status s
INNER JOIN mh_applications a ON a.id = s.app_id
WHERE s.id = %s::uuid AND a.user_id = %s::uuid
LIMIT 1;
"""

# Check mh_app_status row by id only (for clearer 404 when app_id doesn't match)
GET_APP_STATUS_BY_ID_SQL = """
SELECT id, app_id FROM mh_app_status WHERE id = %s::uuid;
"""

INSERT_APPLICATION_QUERY = """
INSERT INTO mh_applications (
    id,
    job_id,
    user_id,
    candidate_id,
    candidate_resume_id,
    status_id,
    cover_letter,
    score,
    match_level,
    matching_skills,
    missing_skills,
    recommendation
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
RETURNING *;
"""

# Application list query with resume fallback logic
# IMPORTANT: candidate_resume_id may reference a soft-deleted resume (is_deleted=TRUE).
# We intentionally do NOT filter by is_deleted here to preserve historical application data.
# The COALESCE provides:
# 1. Exact resume used at application time (via candidate_resume_id)
# 2. Current primary resume as fallback
# 3. Legacy resume_url field as final fallback
GET_APPLICATIONS_QUERY = """
SELECT
    a.*,
    s.status AS application_status,
    s.description AS status_description,

    json_build_object(
        'id', c.id,
        'user_id', c.user_id,
        'first_name', c.first_name,
        'last_name', c.last_name,
        'email', u.email,
        'phone', c.phone,
        'address', c.address,
        'resume_url', COALESCE(
            (SELECT r.resume_url FROM mh_candidate_resumes r WHERE r.id = a.candidate_resume_id LIMIT 1),
            (SELECT r2.resume_url FROM mh_candidate_resumes r2 WHERE r2.candidate_id = a.candidate_id AND r2.is_primary = TRUE AND r2.is_deleted = FALSE LIMIT 1),
            c.resume_url
        ),
        'skills', c.skills,
        'stack', c.stack,
        'linkedin_url', c.linkedin_url,
        'summary', c.summary,
        'expected_salary', c.expected_salary,
        'last_education', c.last_education,
        'joining_availability', c.joining_availability,
        'created_at', c.created_at,
        'updated_at', c.updated_at
    ) AS candidate,

    json_build_object(
        'id', j.id,
        'title', j.title,
        'description', j.description,
        'responsibilities', j.responsibilities,
        'benefits', j.benefits,
        'required_skills', j.required_skills,
        'department_id', j.department_id,
        'location', j.location,
        'job_type', j.job_type,
        'experience_level', j.experience_level,
        'salary_min', j.salary_min,
        'salary_max', j.salary_max,
        'salary_currency', j.salary_currency,
        'status', j.status,
        'work_mode', j.work_mode,
        'application_deadline', j.application_deadline,
        'max_applications', j.max_applications,
        'created_by', j.created_by,
        'updated_by', j.updated_by,
        'created_at', j.created_at,
        'updated_at', j.updated_at
    ) AS job,

    COUNT(*) OVER() AS total_count

FROM mh_applications a
LEFT JOIN mh_status s ON a.status_id = s.id
LEFT JOIN mh_jobs j ON a.job_id = j.id
LEFT JOIN mh_users u ON a.user_id = u.id
LEFT JOIN mh_candidates c ON u.id = c.user_id

{filters}

ORDER BY a.created_at DESC, a.score DESC
LIMIT %s OFFSET %s
"""

# Application detail query
# LEFT JOIN on candidate_resume_id allows deleted resumes to be retrieved for historical context
GET_APPLICATION_BY_ID_QUERY = """
SELECT 
    a.*, 
    u.*, 
    c.user_id, c.metadata, c.created_at, c.updated_at, c.is_deleted, c.years_experience, c.id, c.stack, c.skills, c.linkedin_url, c.summary, c.last_education, c.joining_availability, c.expected_salary, c.first_name, c.last_name, c.email, c.phone, c.address, c.current_position,
    j.salary_min, j.salary_max, j.work_mode, j.application_deadline, j.max_applications, j.created_at, j.updated_at, j.department_id, j.id, j.category_id, j.is_featured, j.posted_date, j.hired_date, j.description, j.responsibilities, j.benefits, j.required_skills, j.education_requirements, j.location, j.job_type, j.experience_level, j.updated_by, j.title, j.salary_currency, j.status, j.created_by, 
    i.*,
    s.*,    
    i.id,
    j.description,
    cr.resume_url,
    cr.share_resume_url as resume_url_secured
FROM mh_applications a
LEFT JOIN mh_users u ON a.user_id = u.id
LEFT JOIN mh_candidates c ON u.id = c.user_id
LEFT JOIN mh_status s on a.status_id = s.id
LEFT JOIN mh_jobs j ON a.job_id = j.id::uuid
LEFT JOIN mh_interviews i ON i.application_id = a.id
LEFT JOIN mh_candidate_resumes cr ON cr.id = a.candidate_resume_id
WHERE a.id = %s 
"""

UPDATE_APPLICATION_QUERY = """
UPDATE mh_applications SET 
    status_id = %s,
    cover_letter = %s,
    priority = %s,
    recruiter_id= %s,
    updated_at = CURRENT_TIMESTAMP
WHERE id = %s
RETURNING *;
"""

# Minimal columns for merge logic in update_application (avoids heavy JOIN select).
GET_APPLICATION_UPDATE_FIELDS_BY_ID = """
SELECT status_id, cover_letter, priority
FROM mh_applications
WHERE id = %s
"""

GET_APPLICATION_UPDATE_FIELDS_BY_ID_FOR_USER = """
SELECT status_id, cover_letter, priority
FROM mh_applications
WHERE id = %s AND user_id = %s
"""

APPLICATION_EXISTS_BY_ID = """
SELECT id FROM mh_applications WHERE id = %s LIMIT 1
"""

UPDATE_APPLICATION_FOR_OWNER_QUERY = """
UPDATE mh_applications SET 
    status_id = %s,
    cover_letter = %s,
    priority = %s,
    recruiter_id= %s,
    updated_at = CURRENT_TIMESTAMP
WHERE id = %s AND user_id = %s
RETURNING *;
"""

# Delete Application Query
DELETE_APPLICATION_QUERY = """
DELETE FROM mh_applications WHERE id = %s
"""

GET_APPLICATIONS_BY_CANDIDATE_QUERY = """
SELECT *
FROM mh_applications a
LEFT JOIN mh_jobs j ON a.job_id = j.id::uuid
LEFT JOIN mh_users u ON a.user_id = u.id
LEFT JOIN mh_candidates c ON u.id = c.user_id
ORDER BY a.created_at DESC
"""

# Get Applications by Job ID Query
GET_APPLICATIONS_BY_JOB_QUERY = """
SELECT *
FROM mh_applications a
LEFT JOIN mh_jobs j ON a.job_id = j.id::uuid
LEFT JOIN mh_users u ON a.user_id = u.id
LEFT JOIN mh_candidates c ON u.id = c.user_id
WHERE a.job_id = %s
ORDER BY a.created_at DESC
"""

# Get Applications by Candidate ID Query
GET_APPLICATIONS_BY_CANDIDATE_QUERY = """
SELECT *
FROM mh_applications a
LEFT JOIN mh_jobs j ON a.job_id = j.id::uuid
LEFT JOIN mh_users u ON a.user_id = u.id
LEFT JOIN mh_candidates c ON u.id = c.user_id
WHERE a.user_id = %s
ORDER BY a.created_at DESC
"""

# Count Applications Query
COUNT_APPLICATIONS_QUERY = """
SELECT COUNT(*) FROM mh_applications
"""

STATUS_FOR_APPLICATION="""
SELECT * FROM mh_status
"""

CREATE_STATUS_TABLE="""
CREATE TABLE IF NOT EXISTS mh_status (
    id SERIAL PRIMARY KEY,
    status VARCHAR(60) NOT NULL,
    description TEXT
);"""

INSERT_STATUS_DATA="""
INSERT INTO mh_status (status, description) VALUES
('Application Received', 'The application has been received by the system'),
('Under Review', 'The application is currently under review by HR or hiring team'),
('Shortlisted', 'The candidate has been shortlisted for further consideration'),
('Interview Scheduled', 'An interview has been scheduled with the candidate'),
('Evaluation Pending', 'Interview evaluation or assessment is pending'),
('Selected / Recommended', 'The candidate has been selected or recommended for next step'),
('Offer Extended', 'A job offer has been extended to the candidate'),
('Offer Accepted', 'The candidate has accepted the job offer'),
('Contract Sent', 'The employment contract has been sent to the candidate'),
('Contract Signed', 'The candidate has signed the contract'),
('Onboarding in Progress', 'The candidate is in the onboarding process'),
('Hired', 'The candidate has officially been hired');
"""

GET_STATUS_DATA="""
SELECT id, status FROM mh_status
"""

GET_APPLICATIONS_COUNT_FROM = """
FROM mh_applications a
LEFT JOIN mh_status s ON a.status_id = s.id
LEFT JOIN mh_jobs j ON a.job_id = j.id::uuid
LEFT JOIN mh_users u ON a.user_id = u.id
LEFT JOIN mh_candidates c ON u.id = c.user_id
"""

# ==========================================================

def build_application_filters(
    status: Optional[str] = None,
    score: Optional[int] = None,
    search: Optional[str] = None,
    user_id: Optional[int] = None,
    job_title: Optional[str] = None
) -> tuple[str, list]:
    """
    Build WHERE clause filters for application queries.
    Maintains LEFT JOIN behavior while filtering out soft-deleted candidates.
    """
    filters = ["WHERE 1=1"]
    params = []

    # Preserve LEFT JOIN behavior: allow NULL candidates but filter out soft-deleted ones
    filters.append("AND (c.is_deleted = 0 OR c.id IS NULL)")

    if user_id is not None:
        filters.append("AND a.user_id = %s")
        params.append(user_id)

    # DB-driven status filtering (case-insensitive)
    if status:
        filters.append("AND s.status ILIKE %s")
        params.append(status)

    if score is not None:
        filters.append("AND a.score >= %s")
        params.append(score)

    if job_title:
        filters.append("AND j.title ILIKE %s")
        params.append(f"%{job_title}%")

    if search:
        filters.append("""
            AND (
                c.first_name ILIKE %s OR
                c.last_name ILIKE %s OR
                u.email ILIKE %s OR
                j.title ILIKE %s OR
                j.description ILIKE %s OR
                LOWER(CONCAT(c.first_name, ' ', c.last_name)) LIKE LOWER(%s)
            )
        """)
        params.extend([f"%{search}%"] * 6)

    return " ".join(filters), params


# =====================================================================
def generate_application_id() -> str:
    """Generate a unique application ID using UUID4."""
    return str(uuid.uuid4())


# =====================================================================
# Application Status Tracking (mh_app_status)
# =====================================================================

# Add remark
ADD_REMARK_SQL = """
INSERT INTO mh_app_status (app_id, status_id, remarks, created_by)
VALUES (%s, %s, %s, %s)
RETURNING 
    id,
    app_id,
    status_id,
    remarks,
    created_at,
    created_by;
"""

# Insert status row only if the application belongs to enforce_owner_user_id
ADD_REMARK_FOR_OWNER_SQL = """
INSERT INTO mh_app_status (app_id, status_id, remarks, created_by)
SELECT a.id, %s, %s, %s
FROM mh_applications a
WHERE a.id = %s::uuid AND a.user_id = %s::uuid
RETURNING
    id,
    app_id,
    status_id,
    remarks,
    created_at,
    created_by;
"""

# Get remarks with status details
GET_REMARKS_SQL = """
SELECT 
    a.id, 
    a.app_id, 
    a.remarks AS remark, 
    s.status AS status, 
    a.created_at, 
    a.created_by
FROM mh_app_status AS a
INNER JOIN mh_status AS s ON s.id = a.status_id
WHERE a.app_id = %s
ORDER BY a.created_at ASC;
"""

GET_ALL_INTERVIEW_BY_APPLICATION_ID = """
SELECT *
FROM mh_interviews
WHERE application_id = %(application_id)s
"""

# =====================================================================
# Application View Queries (Complete Data with Timeline)
# =====================================================================

# Application view with complete candidate data and timeline
# Resume resolution logic preserves historical context even for deleted resumes
GET_APPLICATION_VIEW_QUERY = """
SELECT 
    a.id as application_id,
    a.created_at as applied_at,
    a.score,
    a.cover_letter,
    a.priority,
    a.match_level,
    a.matching_skills,
    a.missing_skills,
    a.recommendation,
    
    -- Current Status
    s.id as status_id,
    s.status as current_status,
    
    -- Candidate Info
    c.id as candidate_id,
    c.first_name,
    c.last_name,
    CONCAT(c.first_name, ' ', c.last_name) as candidate_name,
    c.phone,
    c.address,
    COALESCE(
        (SELECT r.resume_url FROM mh_candidate_resumes r WHERE r.id = a.candidate_resume_id LIMIT 1),
        (SELECT r2.resume_url FROM mh_candidate_resumes r2 WHERE r2.candidate_id = a.candidate_id AND r2.is_primary = TRUE AND r2.is_deleted = FALSE LIMIT 1),
        c.resume_url
    ) as resume_url,
    c.skills,
    c.stack,
    c.linkedin_url,
    c.summary,
    c.expected_salary,
    c.last_education,
    c.joining_availability,
    c.years_experience,
    u.email as candidate_email,
    
    -- Job Info
    j.id as job_id,
    j.title as job_title,
    j.description as job_description,
    j.location as job_location,
    j.job_type,
    j.experience_level,
    j.salary_min,
    j.salary_max,
    j.salary_currency

FROM mh_applications a
LEFT JOIN mh_status s ON a.status_id = s.id
LEFT JOIN mh_candidates c ON a.candidate_id = c.id
LEFT JOIN mh_users u ON a.user_id = u.id
LEFT JOIN mh_jobs j ON a.job_id = j.id::uuid
WHERE a.id = %s
"""

# Get status timeline for application
GET_APPLICATION_TIMELINE_QUERY = """
SELECT 
    ast.id,
    ast.remarks as remark,
    ast.created_at,
    s.status,
    CONCAT(u.first_name, ' ', u.last_name) as updated_by
FROM mh_app_status ast
LEFT JOIN mh_status s ON ast.status_id = s.id
LEFT JOIN mh_users u ON ast.created_by = u.id
WHERE ast.app_id = %s
ORDER BY ast.created_at ASC
"""

# =====================================================================
# AI Scoring & Reprocessing
# =====================================================================

def build_list_applications_for_score_reprocess_query(
    only_pending_match: bool,
    include_created_after: bool,
) -> str:
    """
    Build query to list applications needing AI score reprocessing.
    
    Args:
        only_pending_match: Only include apps with match_level='pending'
        include_created_after: Filter by creation time (requires hours param)
        
    Returns:
        SQL query string (bind hours param if include_created_after=True)
    """
    pending_clause = (
        "AND TRIM(LOWER(COALESCE(a.match_level, ''))) = 'pending'"
        if only_pending_match
        else ""
    )
    time_clause = (
        "AND COALESCE(a.applied_at, a.created_at, a.updated_at) >= NOW() - (%s * INTERVAL '1 hour')"
        if include_created_after
        else ""
    )
    return f"""
SELECT
    a.id,
    a.job_id,
    a.candidate_id,
    a.candidate_resume_id
FROM mh_applications a
WHERE COALESCE(a.score, 0) = 0
  {pending_clause}
  {time_clause}
ORDER BY COALESCE(a.applied_at, a.created_at, a.updated_at) ASC NULLS LAST;
"""

UPDATE_APPLICATION_AI_SCORE_FIELDS_QUERY = """
UPDATE mh_applications
SET
    score = %s,
    match_level = %s,
    matching_skills = %s::jsonb,
    missing_skills = %s::jsonb,
    recommendation = %s,
    updated_at = CURRENT_TIMESTAMP
WHERE id = %s::uuid
RETURNING id;
"""

# ============================================================
# RECRUITMENT ANALYTICS VIEW
# ============================================================
CREATE_RECRUITMENT_ANALYTICS_VIEW = """
CREATE OR REPLACE VIEW recruitment_analytics AS
WITH latest_app_status AS (
    SELECT DISTINCT ON (mh_app_status.app_id) 
        mh_app_status.app_id,
        mh_app_status.status_id,
        mh_app_status.created_at
    FROM mh_app_status
    ORDER BY mh_app_status.app_id, mh_app_status.created_at DESC
)
SELECT 
    j.id AS job_id,
    j.title AS role,
    j.created_at AS requisition_request_date,
    j.hired_date AS date_filled,
    CASE
        WHEN j.hired_date IS NOT NULL THEN 
            EXTRACT(day FROM (j.hired_date::timestamp with time zone - j.created_at))::integer
        ELSE NULL::integer
    END AS time_to_fill_days,
    count(DISTINCT CASE WHEN las.status_id = 7 THEN a.id ELSE NULL::uuid END) AS total_offer_made,
    count(DISTINCT CASE WHEN las.status_id = 12 THEN a.id ELSE NULL::uuid END) AS total_hired,
    count(DISTINCT CASE WHEN las.status_id = 8 THEN a.id ELSE NULL::uuid END) AS offer_accepted,
    count(DISTINCT CASE WHEN las.status_id = 16 THEN a.id ELSE NULL::uuid END) AS offer_rejected,
    j.status AS tags
FROM mh_jobs j
LEFT JOIN mh_applications a ON j.id = a.job_id
LEFT JOIN latest_app_status las ON a.id = las.app_id
GROUP BY j.id, j.title, j.created_at, j.hired_date, j.status
ORDER BY j.created_at DESC;
"""

GET_RECRUITMENT_ANALYTICS = """
SELECT * FROM recruitment_analytics;
"""

GET_RECRUITMENT_ANALYTICS_BY_JOB = """
SELECT * FROM recruitment_analytics WHERE job_id = %s;
"""