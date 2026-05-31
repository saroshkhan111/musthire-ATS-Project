# modules/dashboards/candidate/model.py
# SQL queries for Candidate Dashboard (status, trend, overview)

# ---------------------------------------------------------
# Point 1: Application Status (status breakdown per candidate)
# ---------------------------------------------------------
APPLICATION_STATUS = """
SELECT 
    s.status AS status,
    COUNT(*) AS count,
    to_char(NOW(), 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS last_updated 
FROM mh_candidates AS c
INNER JOIN mh_users AS u ON c.user_id = u.id
INNER JOIN mh_applications AS a ON u.id = a.user_id
INNER JOIN mh_status AS s ON s.id = a.status_id
INNER JOIN mh_jobs AS j ON a.job_id = j.id
WHERE u.id = %s
GROUP BY s.status
ORDER BY s.status;
"""


# ---------------------------------------------------------
# Point 2: Application Trend (last 4 months, bar chart)
# ---------------------------------------------------------
APPLICATION_TREND = """
WITH last_4_months AS (
    SELECT 
        to_char(date_trunc('month', NOW()) - INTERVAL '3 months', 'Mon') AS month_name,
        date_trunc('month', NOW()) - INTERVAL '3 months' AS month_start
    UNION ALL
    SELECT 
        to_char(date_trunc('month', NOW()) - INTERVAL '2 months', 'Mon'),
        date_trunc('month', NOW()) - INTERVAL '2 months'
    UNION ALL
    SELECT 
        to_char(date_trunc('month', NOW()) - INTERVAL '1 months', 'Mon'),
        date_trunc('month', NOW()) - INTERVAL '1 months'
    UNION ALL
    SELECT 
        to_char(date_trunc('month', NOW()), 'Mon'),
        date_trunc('month', NOW())
)
SELECT 
    m.month_name AS month,
    COALESCE(COUNT(a.id), 0) AS applications,
    'last_4_months' AS period,
    to_char(NOW(), 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS last_updated
FROM last_4_months AS m
LEFT JOIN mh_candidates AS c ON TRUE
LEFT JOIN mh_users AS u ON c.user_id = u.id
LEFT JOIN mh_applications AS a 
    ON u.id = a.user_id 
    AND date_trunc('month', a.created_at) = m.month_start
LEFT JOIN mh_jobs AS j ON a.job_id = j.id
WHERE u.id = %s
GROUP BY m.month_name, m.month_start
ORDER BY m.month_start;
"""


# ---------------------------------------------------------
# Point 3: Overview cards (total, active, interviews, response rate)
# ---------------------------------------------------------
OVERVIEW = """
WITH
current_month AS (
    SELECT
        COUNT(*) AS total_applications,
        COUNT(*) FILTER (WHERE s.status IN ('Application Received', 'Under Review')) AS active_applications,
        COUNT(*) FILTER (WHERE s.status IN ('Shortlisted', 'Interview Scheduled')) AS interviews,
        ROUND(
            100.0 * COUNT(*) FILTER (WHERE a.status_id != 1) / NULLIF(COUNT(*), 0),
            2
        ) AS response_rate
    FROM mh_candidates AS c
    INNER JOIN mh_users AS u ON c.user_id = u.id
    INNER JOIN mh_applications AS a ON u.id = a.user_id
    INNER JOIN mh_status AS s ON s.id = a.status_id
    LEFT JOIN mh_jobs AS j ON a.job_id = j.id
    WHERE a.created_at >= date_trunc('month', NOW())
      AND u.id = %s
),
previous_month AS (
    SELECT
        COUNT(*) AS total_applications,
        COUNT(*) FILTER (WHERE s.status IN ('Application Received', 'Under Review')) AS active_applications,
        COUNT(*) FILTER (WHERE s.status IN ('Shortlisted', 'Interview Scheduled')) AS interviews,
        ROUND(
            100.0 * COUNT(*) FILTER (WHERE a.status_id != 1) / NULLIF(COUNT(*), 0),
            2
        ) AS response_rate
    FROM mh_candidates AS c
    INNER JOIN mh_users AS u ON c.user_id = u.id
    INNER JOIN mh_applications AS a ON u.id = a.user_id
    INNER JOIN mh_status AS s ON s.id = a.status_id
    LEFT JOIN mh_jobs AS j ON a.job_id = j.id
    WHERE a.created_at >= date_trunc('month', NOW() - interval '1 month')
      AND a.created_at < date_trunc('month', NOW())
      AND u.id = %s
)
SELECT
    COALESCE(cm.total_applications, 0) AS total_applications,
    COALESCE(
        ROUND(
            ((cm.total_applications - pm.total_applications)::numeric
            / NULLIF(pm.total_applications, 0)) * 100, 2
        ),
        0
    ) AS total_applications_change_percent,
    CASE
        WHEN (cm.total_applications - COALESCE(pm.total_applications, 0)) >= 0
            THEN 'up' ELSE 'down'
    END AS total_applications_trend,

    COALESCE(cm.active_applications, 0) AS active_applications,
    COALESCE(
        ROUND(
            ((cm.active_applications - pm.active_applications)::numeric
            / NULLIF(pm.active_applications, 0)) * 100, 2
        ),
        0
    ) AS active_applications_change_percent,
    CASE
        WHEN (cm.active_applications - COALESCE(pm.active_applications, 0)) >= 0
            THEN 'up' ELSE 'down'
    END AS active_applications_trend,

    COALESCE(cm.interviews, 0) AS interviews,
    COALESCE(
        ROUND(
            ((cm.interviews - pm.interviews)::numeric
            / NULLIF(pm.interviews, 0)) * 100, 2
        ),
        0
    ) AS interviews_change_percent,
    CASE
        WHEN (cm.interviews - COALESCE(pm.interviews, 0)) >= 0
            THEN 'up' ELSE 'down'
    END AS interviews_trend,

    COALESCE(cm.response_rate, 0) AS response_rate,
    COALESCE(
        ROUND((cm.response_rate - pm.response_rate)::numeric, 2),
        0
    ) AS response_rate_change_percent,
    CASE
        WHEN (cm.response_rate - COALESCE(pm.response_rate, 0)) >= 0
            THEN 'up' ELSE 'down'
    END AS response_rate_trend,

    'last_month' AS comparison_period,
    'monthly' AS period,
    to_char(NOW(), 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS last_updated
FROM current_month cm
CROSS JOIN previous_month pm;
"""
