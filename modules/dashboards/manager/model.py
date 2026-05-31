KPIS_QUERY = """
SELECT
    u.username AS recruiter,
    COUNT(*) FILTER (WHERE a.status_id IN (7, 12, 16)) AS offers_sent,
    COUNT(*) FILTER (WHERE a.status_id = 12) AS offers_accepted,
    COUNT(*) FILTER (WHERE a.status_id = 16) AS offers_rejected
FROM mh_users u
INNER JOIN mh_roles r ON r.id = u.role_id AND r.name = 'hr'
LEFT JOIN mh_applications a ON a.recruiter_id = u.id
    AND a.created_at >= %(start_date)s::date 
    AND a.created_at < %(end_date)s::date + INTERVAL '1 day'
LEFT JOIN mh_status st ON a.status_id = st.id
GROUP BY u.id, u.username
ORDER BY u.username;
"""
SUMMARY_QUERY = """
SELECT
    COUNT(*) AS total_applications,
    SUM(CASE WHEN st.status = 'Interview Scheduled' THEN 1 ELSE 0 END) AS interview_scheduled,
    SUM(CASE WHEN st.status = 'Hired' THEN 1 ELSE 0 END) AS hired,
    SUM(CASE WHEN st.status IN ('CV Rejected', 'Interview Rejected', 'Offer Declined') THEN 1 ELSE 0 END) AS rejected
FROM mh_applications a
LEFT JOIN mh_status st ON a.status_id = st.id
INNER JOIN mh_candidates AS c ON a.candidate_id = c.id 
WHERE c.is_deleted = 0
  AND a.created_at >= %(start_date)s::date 
  AND a.created_at < %(end_date)s::date + INTERVAL '1 day';
"""
JOB_WISE_QUERY = """
SELECT
    j.title,
    COUNT(a.id) AS applied_total,
    SUM(CASE WHEN st.status = 'Shortlisted' THEN 1 ELSE 0 END) AS shortlisted,
    SUM(CASE WHEN st.status = 'Hired' THEN 1 ELSE 0 END) AS hired
FROM mh_jobs j
LEFT JOIN mh_applications a ON j.id = a.job_id
    AND a.created_at >= %(start_date)s::date 
    AND a.created_at < %(end_date)s::date + INTERVAL '1 day'
LEFT JOIN mh_status st ON a.status_id = st.id
GROUP BY j.id, j.title
ORDER BY applied_total DESC;
"""
RECRUITER_WISE_QUERY = """
SELECT
    u.username AS recruiter,
    COUNT(app.id) AS total_applications,
    SUM(CASE WHEN st.status = 'Shortlisted' THEN 1 ELSE 0 END) AS shortlisted,
    SUM(CASE WHEN st.status = 'Hired' THEN 1 ELSE 0 END) AS hired
FROM mh_users u
INNER JOIN mh_roles r ON r.id = u.role_id AND r.name = 'hr'
LEFT JOIN mh_applications app ON app.recruiter_id = u.id
    AND app.created_at >= %(start_date)s::date 
    AND app.created_at < %(end_date)s::date + INTERVAL '1 day'
LEFT JOIN mh_status st ON app.status_id = st.id
GROUP BY u.id, u.username
ORDER BY u.username;
"""


RECRUITERS_PERFORMANCE = """
SELECT
    u.username AS recruiter,
    COUNT(DISTINCT(app.id)) AS no_of_leads,
    SUM(CASE WHEN s.status = 'Shortlisted' THEN 1 ELSE 0 END) AS hr_screening,
    SUM(CASE WHEN s.status = 'Assessment Passed' THEN 1 ELSE 0 END) AS passed_assessment,
    SUM(CASE WHEN s.status = 'Selected' THEN 1 ELSE 0 END) AS technical_interview_stage,
    -- SUM(CASE WHEN s.status = 'Pool' THEN 1 ELSE 0 END) AS potential_for_future_roles,
    SUM(CASE WHEN s.status = 'Offer Extended' THEN 1 ELSE 0 END) AS no_of_offer_sent,
    SUM(CASE WHEN s.status = 'Offer Accepted' THEN 1 ELSE 0 END) AS no_of_offer_acceptance,
    SUM(CASE WHEN s.status = 'Offer Rejected' THEN 1 ELSE 0 END) AS no_of_offer_rejected
FROM mh_users u
INNER JOIN mh_roles r ON r.id = u.role_id AND r.name = 'hr'
LEFT JOIN mh_applications app
    ON app.recruiter_id = u.id
LEFT JOIN mh_app_status aps
    ON aps.app_id = app.id
LEFT JOIN mh_status s
    ON aps.status_id = s.id
GROUP BY u.id, u.username
ORDER BY u.username;
"""




get_recruitment_analytics_data ="""
WITH latest_app_status AS (
SELECT DISTINCT ON (mh_app_status.app_id) mh_app_status.app_id,
mh_app_status.status_id,
mh_app_status.created_at
FROM mh_app_status
ORDER BY mh_app_status.app_id, mh_app_status.created_at DESC
)
SELECT j.id AS job_id,
j.title AS role,
j.created_at AS requisition_request_date,
j.hired_date AS date_filled,
CASE
WHEN j.hired_date IS NOT NULL THEN EXTRACT(day FROM j.hired_date - j.created_at)::integer
ELSE NULL::integer
END AS time_to_fill_days,
count(DISTINCT
CASE
WHEN las.status_id = 7 THEN a.id
ELSE NULL::uuid
END) AS total_offer_made,
count(DISTINCT
CASE
WHEN las.status_id = 12 THEN a.id
ELSE NULL::uuid
END) AS total_hired,
count(DISTINCT
CASE
WHEN las.status_id = 8 THEN a.id
ELSE NULL::uuid
END) AS offer_accepted,
count(DISTINCT
CASE
WHEN las.status_id = 16 THEN a.id
ELSE NULL::uuid
END) AS offer_rejected,
j.status AS tags
FROM mh_jobs j
LEFT JOIN mh_applications a ON j.id = a.job_id
LEFT JOIN latest_app_status las ON a.id = las.app_id
GROUP BY j.id, j.title, j.created_at, j.hired_date, j.status
ORDER BY j.created_at DESC;"""


# ==========================================================================
# MONTH-WISE DATA QUERY - Optimized for Frontend Charts
# ==========================================================================

MONTH_WISE_STATS_QUERY = """
WITH params AS (
    SELECT
        %(start_date)s::date AS start_date,
        %(end_date)s::date AS end_date
)
SELECT 
    TO_CHAR(DATE_TRUNC('month', a.created_at), 'YYYY-MM') AS month,
    TO_CHAR(DATE_TRUNC('month', a.created_at), 'Mon YYYY') AS month_label,
    DATE_TRUNC('month', a.created_at)::date AS month_start,
    (DATE_TRUNC('month', a.created_at) + INTERVAL '1 month - 1 day')::date AS month_end,
    COUNT(*) AS total_applications,
    COUNT(DISTINCT a.user_id) AS unique_applicants,
    COUNT(*) FILTER (WHERE s.status = 'Applied') AS applied,
    COUNT(*) FILTER (WHERE s.status = 'Under Review') AS under_review,
    COUNT(*) FILTER (WHERE s.status IN ('Shortlisted', 'Interview Scheduled', 'Evaluation Pending')) AS in_interview,
    COUNT(*) FILTER (WHERE s.status IN ('Offer Extended', 'Offer Accepted', 'Contract Sent')) AS offers,
    COUNT(*) FILTER (WHERE s.status = 'Hired') AS hired,
    COUNT(*) FILTER (WHERE s.status IN ('CV Rejected', 'Interview Rejected', 'Offer Declined', 'Candidate Withdrawn')) AS rejected
FROM mh_applications a
INNER JOIN mh_status s ON s.id = a.status_id
INNER JOIN mh_candidates c ON c.id = a.candidate_id
JOIN params p ON TRUE
WHERE c.is_deleted != 1
  AND a.created_at >= p.start_date
  AND a.created_at < p.end_date + INTERVAL '1 day'
GROUP BY DATE_TRUNC('month', a.created_at)
ORDER BY month ASC;
"""

# ==========================================================================
# TOP JOBS WITH DATE FILTER - Optimized with LIMIT
# ==========================================================================

GET_TOP_JOBS_FILTERED = """
WITH params AS (
    SELECT
        %(start_date)s::date AS start_date,
        %(end_date)s::date AS end_date
)
SELECT
    j.id,
    j.title AS title,
    COUNT(a.id) AS applications,
    COUNT(*) FILTER (WHERE s.status IN ('Shortlisted', 'Interview Scheduled', 'Evaluation Pending')) AS interviews,
    COUNT(*) FILTER (WHERE s.status IN ('Offer Extended', 'Contract Sent')) AS offers,
    COUNT(*) FILTER (WHERE s.status = 'Hired') AS hired
FROM mh_applications AS a
INNER JOIN mh_status AS s ON s.id = a.status_id
INNER JOIN mh_candidates AS c ON c.id = a.candidate_id
INNER JOIN mh_jobs AS j ON j.id = a.job_id
JOIN params p ON TRUE
WHERE c.is_deleted != 1
  AND a.created_at >= p.start_date
  AND a.created_at < p.end_date + INTERVAL '1 day'
GROUP BY j.id, j.title
ORDER BY applications DESC
LIMIT %(limit)s;
"""

# ==========================================================================
# HIRING FUNNEL WITH DATE FILTER
# ==========================================================================

GET_HIRING_FUNNEL_FILTERED = """
WITH params AS (
    SELECT
        %(start_date)s::date AS start_date,
        %(end_date)s::date AS end_date
),
filtered_apps AS (
    SELECT a.id, s.status
    FROM mh_applications a
    INNER JOIN mh_status s ON s.id = a.status_id
    INNER JOIN mh_candidates c ON c.id = a.candidate_id
    JOIN params p ON TRUE
    WHERE c.is_deleted != 1
      AND a.created_at >= p.start_date
      AND a.created_at < p.end_date + INTERVAL '1 day'
),
total AS (
    SELECT COUNT(*) AS total_count FROM filtered_apps
)
SELECT 
    json_build_object(
        'total_applications', t.total_count,
        'applied', (SELECT COUNT(*) FROM filtered_apps WHERE status = 'Applied'),
        'under_review', (SELECT COUNT(*) FROM filtered_apps WHERE status = 'Under Review'),
        'shortlisted', (SELECT COUNT(*) FROM filtered_apps WHERE status = 'Shortlisted'),
        'interview', (SELECT COUNT(*) FROM filtered_apps WHERE status = 'Interview Scheduled'),
        'evaluation', (SELECT COUNT(*) FROM filtered_apps WHERE status = 'Evaluation Pending'),
        'offers', (SELECT COUNT(*) FROM filtered_apps WHERE status IN ('Offer Extended', 'Contract Sent')),
        'hired', (SELECT COUNT(*) FROM filtered_apps WHERE status = 'Hired'),
        'rejected', (SELECT COUNT(*) FROM filtered_apps WHERE status IN ('CV Rejected', 'Interview Rejected', 'Offer Declined', 'Candidate Withdrawn'))
    ) AS funnel_data
FROM total t;
"""
