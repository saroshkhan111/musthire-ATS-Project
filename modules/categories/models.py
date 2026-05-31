# ==============Catagory===================


CREATE_CATEGORY_TABLE = """
CREATE TABLE IF NOT EXISTS public.mh_job_categories (
    id SERIAL PRIMARY KEY,
    slug VARCHAR(255) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    created_by VARCHAR(36) NOT NULL,
    updated_by VARCHAR(36),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

# id,%s, 
INSERT_CATEGORY_QUERY = """
INSERT INTO mh_job_categories (
     slug, name, description, created_by, updated_by
) VALUES (%s, %s, %s, %s, %s)
"""


CHECK_SLUG ="SELECT id FROM mh_job_categories WHERE slug = %s" 



GET_ALL_CATEGORIES_QUERY = """
SELECT c.id,c.slug,c.name,c.description,COUNT(j.id) AS total_jobs
FROM mh_job_categories AS c
LEFT JOIN mh_jobs AS j ON j.category_id = c.id
GROUP BY c.id, c.slug, c.name, c.description
ORDER BY c.created_at DESC;
"""

GET_ALL_CATEGORIES_QUERY_BY_ID = """
SELECT c.id,c.slug,c.name,c.description,COUNT(j.id) AS total_jobs
FROM mh_job_categories AS c
LEFT JOIN mh_jobs AS j ON j.category_id = c.id
where c.id= %s
GROUP BY c.id, c.slug, c.name, c.description
ORDER BY c.created_at DESC;
"""

DELETE_CATAGORY_BY_ID ="""
DELETE FROM mh_job_categories WHERE id = %s;
"""
UPDATE_CATEGORIES_BY_ID = """
UPDATE mh_job_categories
SET 
    name = COALESCE(%s, name),
    slug = COALESCE(LOWER(REPLACE(%s, ' ', '-')), slug),
    description = COALESCE(%s, description),
    updated_by = %s,
    updated_at = CURRENT_TIMESTAMP
WHERE id = %s
RETURNING id, name, slug, description, updated_at;
"""