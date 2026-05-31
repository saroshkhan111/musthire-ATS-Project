# modules/jobs/models.py
from typing import Optional
from .schemas import JobType, JobStatus

# Keep only what CRUD uses at runtime
JOB_STATUSES = ['active', 'inactive', 'closed', 'draft']

# ============================================================
# JOB CATEGORIES TABLE
# ============================================================
CREATE_JOB_CATEGORIES_TABLE = """
CREATE TABLE IF NOT EXISTS mh_job_categories (
    id SERIAL PRIMARY KEY,
    slug VARCHAR(255) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    created_by VARCHAR(36) NOT NULL,
    updated_by VARCHAR(36),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

INSERT_JOB_CATEGORY = """
INSERT INTO mh_job_categories (slug, name, description, created_by)
VALUES (%s, %s, %s, %s)
RETURNING id, slug, name, description;
"""

GET_JOB_CATEGORIES = """
SELECT id, slug, name, description, created_at, updated_at
FROM mh_job_categories
ORDER BY name ASC;
"""

GET_JOB_CATEGORY_BY_ID = """
SELECT id, slug, name, description, created_at, updated_at
FROM mh_job_categories
WHERE id = %s;
"""

UPDATE_JOB_CATEGORY = """
UPDATE mh_job_categories
SET name = %s, description = %s, slug = %s, updated_by = %s, updated_at = CURRENT_TIMESTAMP
WHERE id = %s
RETURNING id, slug, name, description;
"""

DELETE_JOB_CATEGORY = "DELETE FROM mh_job_categories WHERE id = %s;"

# ============================================================
# SQL DDL + Queries for Jobs (UUID PK + dept FK)
# ============================================================

CREATE_JOBS_TABLE = """
CREATE TABLE IF NOT EXISTS mh_jobs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    responsibilities TEXT[],
    benefits TEXT[],
    required_skills TEXT[],
    education_requirements TEXT,

    -- Foreign key relation to mh_departments
    department_id INTEGER REFERENCES mh_departments(id) ON DELETE SET NULL,

    -- Foreign key relation to mh_job_categories
    category_id INTEGER REFERENCES mh_job_categories(id) ON DELETE SET NULL,

    location VARCHAR(255) NOT NULL,

    job_type VARCHAR(20) NOT NULL DEFAULT 'full_time',

    experience_level VARCHAR(20) NOT NULL DEFAULT 'entry',

    salary_min INTEGER,
    salary_max INTEGER,
    salary_currency VARCHAR(3) DEFAULT 'USD',

    status VARCHAR(20) NOT NULL DEFAULT 'active',

    work_mode VARCHAR(50),
    application_deadline TIMESTAMP,
    max_applications INTEGER,
    is_featured BOOLEAN,
    posted_date TIMESTAMP,
    hired_date TIMESTAMP, 
    created_by VARCHAR(36) NOT NULL,
    updated_by VARCHAR(36),
    ai_interview_questions JSONB,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT mh_jobs_job_type_check CHECK (job_type IN ('full_time', 'part_time', 'contract', 'internship', 'temporary')),
    CONSTRAINT mh_jobs_experience_level_check CHECK (experience_level IN ('entry', 'mid', 'senior', 'lead', 'executive')),
    CONSTRAINT mh_jobs_status_check CHECK (status IN ('active', 'inactive', 'closed'))
);

CREATE INDEX IF NOT EXISTS idx_mh_jobs_title         ON mh_jobs (title);
CREATE INDEX IF NOT EXISTS idx_mh_jobs_department    ON mh_jobs (department_id);
CREATE INDEX IF NOT EXISTS idx_mh_jobs_department_id ON mh_jobs (department_id);
CREATE INDEX IF NOT EXISTS idx_mh_jobs_location      ON mh_jobs (location);
CREATE INDEX IF NOT EXISTS idx_mh_jobs_status        ON mh_jobs (status);
CREATE INDEX IF NOT EXISTS idx_mh_jobs_created_at    ON mh_jobs (created_at);
"""

INSERT_JOB_QUERY = """
INSERT INTO mh_jobs (
    title,
    description,
    responsibilities,
    benefits,
    required_skills,
    education_requirements,
    department_id,
    category_id,
    location,
    job_type,
    experience_level,
    salary_min,
    salary_max,
    salary_currency,
    status,
    work_mode,
    application_deadline,
    max_applications,
    is_featured,
    ai_interview_questions,
    created_by,
    updated_by
) VALUES (
    %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s, %s, %s
)
RETURNING id;
"""

# excluding AI question pool from this API
GET_JOB_BY_ID_QUERY = """
SELECT
    j.salary_min, j.salary_max, j.work_mode, j.application_deadline, j.max_applications, j.created_at, j.updated_at, j.department_id, j.id, j.category_id, j.is_featured, j.posted_date, j.hired_date, j.description, j.responsibilities, j.benefits, j.required_skills, j.education_requirements, j.location, j.job_type, j.experience_level, j.updated_by, j.title, j.salary_currency, j.status, j.created_by,
    u1.username AS created_by,
    u2.username AS updated_by,
    CASE
        WHEN d.id IS NULL THEN NULL
        ELSE json_build_object(
            'id', d.id,
            'name', d.name,
            'description', d.description
        )
    END AS department,
    CASE
        WHEN c.id IS NULL THEN NULL
        ELSE json_build_object(
            'id', c.id,
            'name', c.name,
            'description', c.description
        )
    END AS category
FROM mh_jobs j
LEFT JOIN mh_departments d ON d.id = j.department_id
LEFT JOIN mh_job_categories c ON c.id = j.category_id
LEFT JOIN mh_users u1 ON u1.id = j.updated_by::uuid
LEFT JOIN mh_users u2 ON u2.id = j.updated_by::uuid
WHERE j.id = %s;

"""



# GET_JOBS_QUERY = """
# SELECT
#   j.*,
#   CASE
#     WHEN d.id IS NULL THEN NULL
#     ELSE json_build_object(
#       'id', d.id,
#       'name', d.name,
#       'description', d.description
#     )
#   END AS department,
#   CASE
#     WHEN c.id IS NULL THEN NULL
#     ELSE json_build_object(
#       'id', c.id,
#       'name', c.name,
#       'description', c.description
#     )
#   END AS category

# FROM mh_jobs j
# LEFT JOIN mh_departments   d ON d.id = j.department_id
# LEFT JOIN mh_job_categories c ON c.id = j.category_id
# WHERE 1=1
# {filter_string}
# ORDER BY j.created_at DESC
# LIMIT {limit} OFFSET {skip};
# """

GET_JOBS_QUERY = """
SELECT
  j.id,
  j.title,
  j.description,
  j.responsibilities,
  j.benefits,
  j.required_skills,
  j.education_requirements,
  j.location,
  j.job_type,
  j.experience_level,
  j.salary_min,
  j.salary_max,
  j.salary_currency,
  j.status,
  j.work_mode,
  j.application_deadline,
  j.max_applications,
  j.created_by,
  j.updated_by,
  j.created_at,
  j.updated_at,
  j.department_id,
  j.category_id,
  j.is_featured,
  j.posted_date,
  j.hired_date,

  CASE
    WHEN d.id IS NULL THEN NULL
    ELSE json_build_object(
      'id', d.id,
      'name', d.name,
      'description', d.description
    )
  END AS department,

  CASE
    WHEN c.id IS NULL THEN NULL
    ELSE json_build_object(
      'id', c.id,
      'name', c.name,
      'description', c.description
    )
  END AS category

FROM mh_jobs j
LEFT JOIN mh_departments d ON d.id = j.department_id
LEFT JOIN mh_job_categories c ON c.id = j.category_id
WHERE 1=1
{filter_string}
ORDER BY j.created_at DESC
LIMIT {limit} OFFSET {skip};
"""






    # is_trending = %s,
UPDATE_JOB_QUERY = """
UPDATE mh_jobs SET
    title = %s,
    description = %s,
    responsibilities = %s,
    benefits = %s,
    required_skills = %s,
    education_requirements = %s,
    department_id = %s,
    category_id = %s,
    location = %s,
    job_type = %s,
    experience_level = %s,
    salary_min = %s,
    salary_max = %s,
    salary_currency = %s,
    status = %s,
    work_mode = %s,
    application_deadline = %s,
    max_applications = %s,
    is_featured = %s,
    updated_by = %s,
    updated_at = CURRENT_TIMESTAMP
WHERE id = %s;
"""





DELETE_JOB_QUERY = "DELETE FROM mh_jobs WHERE id = %s;"

GET_JOBS_BY_STATUS_QUERY = """
SELECT
  j.salary_min, j.salary_max, j.work_mode, j.application_deadline, j.max_applications, j.created_at, j.updated_at, j.department_id, j.id, j.category_id, j.is_featured, j.posted_date, j.hired_date, j.description, j.responsibilities, j.benefits, j.required_skills, j.education_requirements, j.location, j.job_type, j.experience_level, j.updated_by, j.title, j.salary_currency, j.status, j.created_by,
  d.name        AS department_name,
  d.description AS department_description
FROM mh_jobs j
LEFT JOIN mh_departments d ON d.id = j.department_id
WHERE j.status = %s
ORDER BY j.created_at DESC;
"""

UPDATE_JOB_STATUS_QUERY = """
UPDATE mh_jobs SET
    status = %s,
    updated_by = %s,
    updated_at = CURRENT_TIMESTAMP
WHERE id = %s; 
"""


SEARCH_JOBS_QUERY = """
SELECT
    j.id,
    j.title,
    j.description,
    j.responsibilities,
    j.benefits,
    j.required_skills,
    j.education_requirements,
    j.location,
    j.job_type,
    j.experience_level,
    j.salary_min,
    j.salary_max,
    j.salary_currency,
    j.status,
    j.work_mode,
    j.application_deadline,
    j.max_applications,
    j.created_at,
    j.updated_at,
    j.department_id,
    j.category_id,
    j.is_featured,
    j.posted_date,
    j.hired_date,
    u1.username AS created_by,
    u2.username AS updated_by,

    CASE
        WHEN d.id IS NULL THEN NULL
        ELSE json_build_object(
            'id', d.id,
            'name', d.name,
            'description', d.description
        )
    END AS department,

    CASE
        WHEN c.id IS NULL THEN NULL
        ELSE json_build_object(
            'id', c.id,
            'name', c.name,
            'description', c.description
        )
    END AS category,

    COUNT(*) OVER() AS total_count   

FROM mh_jobs j
LEFT JOIN mh_departments d ON d.id = j.department_id
LEFT JOIN mh_job_categories c ON c.id = j.category_id
LEFT JOIN mh_users u1 ON u1.id = j.created_by::uuid
LEFT JOIN mh_users u2 ON u2.id = j.created_by::uuid

WHERE 1=1
{filter_string}

ORDER BY j.created_at DESC
LIMIT {limit} OFFSET {skip};
"""








def build_job_filters(search=None, job_type=None, job_status=None, is_featured=None, skip=0, limit=10, count_only=False):
    filters = []
    params = []

    if search:
        s = f"%{search.strip()}%"
        filters.append("""
            AND (
                j.title ILIKE %s
                OR j.description ILIKE %s
                OR array_to_string(j.responsibilities, ' ') ILIKE %s
            )
        """)
        params.extend([s, s, s])

    if job_type:
        filters.append(" AND j.job_type = %s")
        params.append(str(job_type.value) if hasattr(job_type, "value") else str(job_type))

    if job_status:
        filters.append(" AND j.status = %s")
        params.append(str(job_status.value) if hasattr(job_status, "value") else str(job_status))

    if is_featured is not None:
        filters.append(" AND j.is_featured = %s")
        params.append(is_featured)

    if count_only:
        query = f"""
            SELECT COUNT(*) AS count
            FROM mh_jobs j
            WHERE 1=1
            {' '.join(filters)}
        """
    else:
        limit = int(limit or 10)
        skip = int(skip or 0)
        query = SEARCH_JOBS_QUERY.format(
            filter_string=' '.join(filters),
            limit=limit,
            skip=skip
        )

    return query, params


GET_AI_INTERVIEW_QUESTIONS_QUERY = """
SELECT ai_interview_questions FROM mh_jobs WHERE id = %s::uuid;
"""

UPDATE_AI_INTERVIEW_QUESTIONS_QUERY = """
UPDATE mh_jobs SET ai_interview_questions = %s, updated_by = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s;
"""

JOBS_TITLE = """
select title from mh_jobs where status = 'active'
"""