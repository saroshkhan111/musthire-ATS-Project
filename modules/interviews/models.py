"""
SQL queries for interview operations.
All database queries are centralized here for maintainability.
"""


CREATE_INTERVIEW_TABLE = """
CREATE TABLE IF NOT EXISTS mh_interviews (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    hr_id UUID NOT NULL REFERENCES mh_users(id) ON DELETE CASCADE,
    interview_date TIMESTAMPTZ NOT NULL,
    duration INTEGER NOT NULL DEFAULT 30,
    meeting_link TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    notes TEXT,
    responded_at TIMESTAMPTZ,
    responded_by VARCHAR(50),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    hr_remarks TEXT,
    interview_type VARCHAR(20),
    application_id UUID,
    ai_interview BOOLEAN DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_interviews_date ON mh_interviews (interview_date);
CREATE INDEX IF NOT EXISTS idx_interviews_hr ON mh_interviews (hr_id);
CREATE INDEX IF NOT EXISTS idx_interviews_status ON mh_interviews (status);
CREATE INDEX IF NOT EXISTS idx_mh_interviews_application_id ON mh_interviews (application_id);
CREATE INDEX IF NOT EXISTS idx_mh_interviews_status ON mh_interviews (status);
"""

CREATE_INTERVIEW_REMARKS_TABLE = """
CREATE TABLE IF NOT EXISTS mh_interview_remarks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    interview_id UUID NOT NULL REFERENCES mh_interviews(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    user_role VARCHAR(50),
    remark TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(255)
);

CREATE INDEX IF NOT EXISTS idx_mh_interview_remarks_interview_id ON mh_interview_remarks (interview_id);
CREATE INDEX IF NOT EXISTS idx_remarks_interview_id ON mh_interview_remarks (interview_id);
"""

CREATE_INTERVIEW_STATUS_HISTORY_TABLE = """
CREATE TABLE IF NOT EXISTS mh_interview_status_history (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    interview_id UUID NOT NULL REFERENCES mh_interviews(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL,
    remarks TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    created_by UUID NOT NULL REFERENCES mh_users(id)
);

CREATE INDEX IF NOT EXISTS idx_interview_status_history_created_at ON mh_interview_status_history (created_at);
CREATE INDEX IF NOT EXISTS idx_interview_status_history_interview_created ON mh_interview_status_history (interview_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_interview_status_history_interview_id ON mh_interview_status_history (interview_id);
"""


INTERVIEW_SCHEDULED_STATUS_SQL = """
INSERT INTO mh_app_status (app_id, status_id, remarks, created_by)
VALUES (%s, %s, %s, %s)
RETURNING
    id,
    app_id,
    status_id,
    remarks,
    created_at,
    created_by
"""


CREATE_SQL = """
INSERT INTO public.mh_interviews (
    id, hr_id, interview_date, duration, meeting_link, status, responded_at, responded_by, created_at, updated_at, hr_remarks, notes, application_id, interview_type
) VALUES (
    %(id)s, %(hr_id)s, %(interview_date)s, %(duration)s, %(meeting_link)s, %(status)s, %(responded_at)s, %(responded_by)s, %(created_at)s, %(updated_at)s, %(hr_remarks)s, %(notes)s, %(application_id)s, %(interview_type)s
)
RETURNING id, hr_id, interview_date, duration, meeting_link, status, responded_at, responded_by, created_at, updated_at, hr_remarks, notes, application_id, interview_type
"""


# Get single interview
GET_ONE_SQL = "SELECT * FROM public.mh_interviews WHERE id = %(id)s;"

# Accept interview
ACCEPT_SQL = """
UPDATE public.mh_interviews
SET status = 'accepted', responded_by = 'candidate', responded_at = NOW()
WHERE id = %(id)s
RETURNING id, status, responded_by, responded_at;
"""

# Decline interview
DECLINE_SQL = """
UPDATE public.mh_interviews
SET status = 'declined', responded_by = 'candidate', responded_at = NOW()
WHERE id = %(id)s
RETURNING id, status, responded_by, responded_at;
"""


LIST_FOR_HR_SQL = """
SELECT
    concat(c.first_name, ' ', c.last_name) AS name,
    j.title,
    i.id,
    i.hr_id,
    i.interview_date,
    i.duration,
    i.meeting_link,
    i.status,
    i.notes,
    i.responded_at,
    i.responded_by,
    i.created_at,
    i.updated_at,
    i.hr_remarks,
    i.interview_type,
    i.application_id,
    u.username AS hr_name
    
FROM mh_interviews AS i
LEFT JOIN mh_applications AS a ON i.application_id = a.id
LEFT JOIN mh_jobs AS j ON a.job_id = j.id
LEFT JOIN mh_candidates AS c ON a.candidate_id = c.id
LEFT JOIN mh_users AS u ON i.hr_id = u.id
WHERE (%(hr_id)s IS NULL OR i.hr_id = %(hr_id)s::uuid)
  AND (%(date)s IS NULL OR DATE(i.interview_date) = %(date)s)
  AND (%(status)s IS NULL OR i.status = %(status)s)
  AND (%(interview_type)s IS NULL OR i.interview_type = %(interview_type)s)
  AND (%(hr_name_pattern)s IS NULL OR u.username ILIKE %(hr_name_pattern)s)
ORDER BY i.created_at DESC
LIMIT %(limit)s OFFSET %(offset)s
"""



# Update interview
UPDATE_SQL = """
UPDATE public.mh_interviews
SET
    interview_date = COALESCE(%(interview_date)s, interview_date),
    duration = COALESCE(%(duration)s, duration),
    meeting_link = COALESCE(%(meeting_link)s, meeting_link),
    status = COALESCE(%(status)s, status),
    hr_remarks = COALESCE(%(hr_remarks)s, hr_remarks),
    interview_type = COALESCE(%(interview_type)s, interview_type),
    updated_at = NOW()
WHERE id = %(id)s
RETURNING id, hr_id, interview_date, duration, meeting_link, status, responded_at, responded_by, created_at, updated_at, hr_remarks, application_id, interview_type;
"""

# Delete interview
DELETE_SQL = """
DELETE FROM public.mh_interviews
WHERE id = %(id)s
RETURNING id;
"""

# Add remark
ADD_REMARK_SQL = """
INSERT INTO public.mh_interviews (id, hr_id, interview_date, duration, meeting_link, status, notes, responded_at, responded_by, created_at, updated_at, hr_remarks, application_id, interview_type)
VALUES (%(id)s, %(hr_id)s, %(interview_date)s, %(duration)s, %(meeting_link)s, %(status)s, %(notes)s, NOW(), 'hr', NOW(), NOW(), %(hr_remarks)s, %(application_id)s, %(interview_type)s)
RETURNING id, hr_id, interview_date, duration, meeting_link, status, notes, responded_at, responded_by, created_at, updated_at, hr_remarks, application_id, interview_type;
"""

# Get remarks
GET_INTERVIEW_BY_ID = """
SELECT * FROM public.mh_interviews
WHERE id = %(id)s
"""

# Interview remarks queries
interview_remarks_insert = """
INSERT INTO public.mh_interview_remarks 
(interview_id, user_id, user_role, remark, created_at, status)
VALUES (
    %(interview_id)s,
    %(user_id)s,
    %(user_role)s,
    %(remark)s,
    NOW(),
    %(status)s
)
RETURNING *;
"""

interview_remarks_get_by_interview = """
SELECT *
FROM public.mh_interview_remarks
WHERE interview_id = %(interview_id)s
ORDER BY created_at DESC;
"""

# Update interview status only
UPDATE_STATUS_SQL = """
UPDATE public.mh_interviews
SET
    status = %(status)s,
    updated_at = NOW()
WHERE id = %(id)s
RETURNING id, hr_id, interview_date, duration, meeting_link, status, responded_at, responded_by, created_at, updated_at, hr_remarks, application_id, interview_type;
"""




INSERT_INTERVIEW_STATUS_HISTORY = """
INSERT INTO public.mh_interview_status_history (
    id,
    interview_id, 
    status, 
    remarks,
    created_at,
    created_by
)
VALUES (
    %(id)s,
    %(interview_id)s, 
    %(status)s, 
    %(remarks)s,
    NOW(),
    %(created_by)s
)
RETURNING id, interview_id, status, remarks, created_at, created_by;
"""

GET_INTERVIEW_STATUS_HISTORY = """
SELECT 
    id,
    interview_id,
    status,
    remarks,
    created_at,
    created_by
FROM public.mh_interview_status_history
WHERE interview_id = %(interview_id)s
ORDER BY created_at ASC;
"""

GET_LATEST_INTERVIEW_STATUS = """
SELECT 
    id,
    interview_id,
    status,
    remarks,
    created_at,
    created_by
FROM public.mh_interview_status_history
WHERE interview_id = %(interview_id)s
ORDER BY created_at DESC
LIMIT 1;
"""








