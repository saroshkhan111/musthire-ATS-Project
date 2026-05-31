"""
Recommendation queries: read only from mh_jobs and mh_candidates tables.
No joins to other tables (users, departments, categories).
"""

# Job: only mh_jobs, columns needed for scoring (description, responsibilities, required_skills, experience_level)
GET_JOB_FOR_RECOMMENDATION = """
SELECT id, title, description, responsibilities, required_skills, experience_level
FROM mh_jobs
WHERE id = %s::uuid;
"""

# Candidates: only mh_candidates, columns needed for scoring (stack, skills, years_experience) + id, name
GET_CANDIDATES_FOR_RECOMMENDATION = """
SELECT id, first_name, last_name, stack, skills, years_experience
FROM mh_candidates
WHERE is_deleted = 0
{filter_clause}
ORDER BY created_at DESC
LIMIT %s OFFSET %s;
"""
