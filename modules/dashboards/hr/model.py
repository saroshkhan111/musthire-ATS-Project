from typing import Optional
from datetime import datetime, timedelta


# ================================================================================

GET_TOP_JOBS ="""

SELECT
    j.id,
    j.title AS title,
    COUNT(a.id) AS applications,
    COUNT(*) FILTER (WHERE s.status IN ('Shortlisted', 'Interview Scheduled', 'Evaluation Pending')) AS interviews,
    COUNT(*) FILTER (WHERE s.status = 'Contract Sent') AS offers,
    COUNT(*) FILTER (WHERE s.status = 'Hired') AS hired
FROM mh_applications AS a
INNER JOIN mh_status as s on s.id = a.status_id
INNER JOIN mh_users AS u ON u.id = a.user_id
INNER JOIN mh_candidates AS c ON c.user_id = u.id
INNER JOIN mh_jobs AS j ON j.id = a.job_id
GROUP BY j.title ,j.id
ORDER BY j.title;
"""
# =========================================================================



GET_DASHBOARD_SUMMARY_QUERY = """
WITH
-- Total unique applicants
total_applicants AS (
    SELECT COUNT(DISTINCT a.user_id) AS count
    FROM mh_applications AS a
),

-- Applicants created this month vs last month
applicants_this_month AS (
    SELECT COUNT(DISTINCT a.user_id) AS count
    FROM mh_applications AS a
    WHERE DATE_TRUNC('month', a.created_at) = DATE_TRUNC('month', CURRENT_DATE)
),
applicants_last_month AS (
    SELECT COUNT(DISTINCT a.user_id) AS count
    FROM mh_applications AS a
    WHERE DATE_TRUNC('month', a.created_at) = DATE_TRUNC('month', CURRENT_DATE - INTERVAL '1 month')
),

-- Active jobs (currently hiring)
active_jobs AS (
    SELECT COUNT(*) AS count
    FROM mh_jobs
    WHERE status = 'active'
),

-- Total applications this & last month
applications_this_month AS (
    SELECT COUNT(*) AS count
    FROM mh_applications AS a
    WHERE DATE_TRUNC('month', a.created_at) = DATE_TRUNC('month', CURRENT_DATE)
),
applications_last_month AS (
    SELECT COUNT(*) AS count
    FROM mh_applications AS a
    WHERE DATE_TRUNC('month', a.created_at) = DATE_TRUNC('month', CURRENT_DATE - INTERVAL '1 month')
),

-- Hires this & last month
hired_this_month AS (
    SELECT COUNT(*) AS count
    FROM mh_applications AS a
	inner join mh_status as s on s.id =a.status_id
    WHERE s.status = 'Hired'
      AND DATE_TRUNC('month', a.created_at) = DATE_TRUNC('month', CURRENT_DATE)
),
hired_last_month AS (
    SELECT COUNT(*) AS count
    FROM mh_applications AS a
    inner join mh_status as s on s.id =a.status_id
    WHERE s.status = 'Hired'
      AND DATE_TRUNC('month', a.created_at) = DATE_TRUNC('month', CURRENT_DATE - INTERVAL '1 month')
)

SELECT
    COALESCE(ta.count, 0) AS total_applicants,
    COALESCE(ROUND(((COALESCE(atm.count, 0) - COALESCE(alm.count, 0))::numeric / NULLIF(COALESCE(alm.count, 0), 0)) * 100, 1), 0) AS total_applicants_change_percent,
    CASE 
        WHEN COALESCE(atm.count, 0) > COALESCE(alm.count, 0) THEN 'up'
        WHEN COALESCE(atm.count, 0) < COALESCE(alm.count, 0) THEN 'down'
        ELSE 'steady'
    END AS total_applicants_trend,

    COALESCE(aj.count, 0) AS active_jobs,
    'currently_hiring' AS active_jobs_status,

    COALESCE((SELECT COUNT(*) FROM mh_applications), 0) AS total_applications,
    COALESCE(ROUND(((COALESCE(app_this.count, 0) - COALESCE(app_last.count, 0))::numeric / NULLIF(COALESCE(app_last.count, 0), 0)) * 100, 1), 0) AS total_applications_change_percent,
    CASE 
        WHEN COALESCE(app_this.count, 0) > COALESCE(app_last.count, 0) THEN 'up'
        WHEN COALESCE(app_this.count, 0) < COALESCE(app_last.count, 0) THEN 'down'
        ELSE 'steady'
    END AS total_applications_trend,

    COALESCE(htm.count, 0) AS hired_this_month,
    COALESCE(ROUND(((COALESCE(htm.count, 0) - COALESCE(hlm.count, 0))::numeric / NULLIF(COALESCE(hlm.count, 0), 0)) * 100, 1), 0) AS hired_change_percent,
    CASE 
        WHEN COALESCE(htm.count, 0) > COALESCE(hlm.count, 0) THEN 'up'
        WHEN COALESCE(htm.count, 0) < COALESCE(hlm.count, 0) THEN 'down'
        ELSE 'steady'
    END AS hired_trend,

    'last_month' AS comparison_period,
    TO_CHAR(NOW(), 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS last_updated
FROM applicants_this_month atm,
     applicants_last_month alm,
     applications_this_month app_this,
     applications_last_month app_last,
     hired_this_month htm,
     hired_last_month hlm,
     total_applicants ta,
     active_jobs aj;

"""
# =============================================================


GET_HIRING_FUNNEL_SUMMARY_QUERY = """
WITH stage_counts AS (
    SELECT
        LOWER(status) AS stage,
        COUNT(*) AS count
    FROM mh_applications as a
	inner join mh_status as s on s.id = a.status_id
    GROUP BY LOWER(status)
),
total AS (
    SELECT COUNT(*) AS total_count FROM mh_applications as a inner join mh_candidates as c on c.id = a.candidate_id
	where c.is_deleted != 1
)
SELECT json_build_object(
    'applications', json_build_object(
        'count', t.total_count,
        'percentage', 100
    ),
'Under Review', json_build_object(
    'count', COALESCE((SELECT count FROM stage_counts WHERE stage = 'under review'), 0),
    'percentage', ROUND(
        (COALESCE((SELECT count FROM stage_counts WHERE stage = 'under review'), 0)::numeric 
        / NULLIF(t.total_count, 0)) * 100, 1
    )
),

'interview', json_build_object(
    'count', COALESCE((SELECT count FROM stage_counts WHERE stage = 'interview scheduled'), 0),
    'percentage', ROUND(
        (COALESCE((SELECT count FROM stage_counts WHERE stage = 'interview scheduled'), 0)::numeric 
        / NULLIF(t.total_count, 0)) * 100, 1
    )
),

'offer', json_build_object(
    'count', COALESCE((SELECT count FROM stage_counts WHERE stage = 'contract sent'), 0),
    'percentage', ROUND(
        (COALESCE((SELECT count FROM stage_counts WHERE stage = 'contract sent'), 0)::numeric 
        / NULLIF(t.total_count, 0)) * 100, 1
    )
),

'hired', json_build_object(
    'count', COALESCE((SELECT count FROM stage_counts WHERE stage = 'hired'), 0),
    'percentage', ROUND(
        (COALESCE((SELECT count FROM stage_counts WHERE stage = 'hired'), 0)::numeric 
        / NULLIF(t.total_count, 0)) * 100, 1
    )
)
    
) AS funnel_summary
FROM total t;
"""
# ----------------------------------------------------------------------------------------
# -------------------------------------------------------------------------------
RECENT_APPLICATION="""
SELECT 
    a.id,
    CONCAT(c.first_name, ' ', c.last_name) AS applicant_name,
    c.email AS applicant_email,
    CONCAT(c.years_experience, ' years') AS experience,
    j.title AS job_title,
    a.applied_at,
    a.score,
    a.match_level,
    s.status AS status
FROM mh_applications AS a
inner join mh_status as s on s.id=a.status_id
INNER JOIN mh_jobs AS j ON a.job_id = j.id
INNER JOIN mh_users AS u ON a.user_id = u.id
INNER JOIN mh_candidates AS c ON c.user_id = u.id
where c.is_deleted != 1
ORDER BY a.created_at DESC
LIMIT 5;
"""



# ==================================================================

querry="""WITH
params AS (
    SELECT
        %(start_date)s::date AS start_date,
        %(end_date)s::date AS end_date
),

total_applicants AS (
    SELECT COUNT(DISTINCT a.user_id) AS count
    FROM mh_applications as a
    inner join mh_candidates as c on a.candidate_id = c.id
    where is_deleted != 1
),

applicants_in_range AS (
    SELECT COUNT(DISTINCT a.user_id) AS count
    FROM mh_applications a
    inner join mh_candidates as c on a.candidate_id = c.id
    JOIN params p ON TRUE
    WHERE c.is_deleted != 1 and a.created_at >= p.start_date
      AND a.created_at <  p.end_date + INTERVAL '1 day'
),

active_jobs AS (
    SELECT COUNT(*) AS count
    FROM mh_jobs as j
    JOIN params p ON TRUE
    WHERE j.created_at >= p.start_date and j.status = 'active'
      AND j.created_at <  p.end_date + INTERVAL '1 day'
),

applications_in_range AS (
    SELECT COUNT(*) AS count
    FROM mh_applications a
    inner join mh_candidates as c on a.candidate_id = c.id
    JOIN params p ON TRUE
    WHERE c.is_deleted != 1 and a.created_at >= p.start_date
      AND a.created_at <  p.end_date + INTERVAL '1 day'
),

hired_in_range AS (
    SELECT COUNT(*) AS count
    FROM mh_applications a
    inner join mh_candidates as c on a.candidate_id = c.id
    JOIN mh_status s ON s.id = a.status_id
    JOIN params p ON TRUE
    WHERE c.is_deleted != 1 and s.status = 'Hired'
      AND a.created_at >= p.start_date
      AND a.created_at <  p.end_date + INTERVAL '1 day'
)

SELECT
    ta.count  AS total_applicants,
    aj.count  AS active_jobs,
    air.count AS applicants_in_range,
    app.count AS applications_in_range,
    hir.count AS hired_in_range
FROM
    total_applicants ta,
    active_jobs aj,
    applicants_in_range air,
    applications_in_range app,
    hired_in_range hir;
"""