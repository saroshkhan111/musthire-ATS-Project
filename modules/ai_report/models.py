"""SQL for AI interview assessment reports."""

VERIFY_INTERVIEW_APPLICATION_SQL = """
SELECT id FROM mh_interviews
WHERE id = %s::uuid AND application_id = %s::uuid
LIMIT 1;
"""

FETCH_REPORT_CONTEXT_SQL = """
SELECT
    COALESCE(
        NULLIF(TRIM(CONCAT(c.first_name, ' ', c.last_name)), ''),
        u.username,
        u.email
    ) AS candidate_name,
    j.title AS job_title
FROM mh_applications a
LEFT JOIN mh_candidates c ON c.id = a.candidate_id
LEFT JOIN mh_users u ON u.id = a.user_id
LEFT JOIN mh_jobs j ON j.id = a.job_id
WHERE a.id = %s::uuid
LIMIT 1;
"""
