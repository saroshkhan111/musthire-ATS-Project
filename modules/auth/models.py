CREATE_USER_TABLE="""
CREATE TABLE IF NOT EXISTS mh_users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    username VARCHAR(50) NOT NULL,
    email VARCHAR(50) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    role_id INTEGER REFERENCES mh_roles(id),
    is_active BOOLEAN DEFAULT TRUE,
    is_email_verified BOOLEAN DEFAULT FALSE,
    is_profile_complete BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_mh_users_email ON mh_users (email);
CREATE INDEX IF NOT EXISTS idx_mh_users_is_active ON mh_users (is_active);
CREATE INDEX IF NOT EXISTS idx_mh_users_role_id ON mh_users (role_id);
"""

CREATE_PERMISSSION_TABLE="""
CREATE TABLE IF NOT EXISTS mh_permissions (
    id SERIAL PRIMARY KEY,
    module_name VARCHAR(100) NOT NULL,
    action VARCHAR(100) NOT NULL,
    code VARCHAR(150) UNIQUE NOT NULL 
);
"""

CREATE_ROLE_TABLE="""
CREATE TABLE IF NOT EXISTS mh_roles (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) UNIQUE NOT NULL,  
    description TEXT
);
"""

CREATE_ROLE_PERMISSION_TABLE="""
CREATE TABLE IF NOT EXISTS mh_role_permissions (
    id SERIAL PRIMARY KEY,
    role_id INT REFERENCES mh_roles(id) ON DELETE CASCADE,
    permission_id INT REFERENCES mh_permissions(id) ON DELETE CASCADE,
    UNIQUE (role_id, permission_id)
);
"""


insert_user = """
INSERT INTO mh_users (
    username,
    email,
    password,
    role_id,
    is_active,
    is_profile_complete
) VALUES (
    %s,
    %s,
    %s,
    %s,
    %s,
    %s
)
"""


    
get_users_by_id = """
SELECT 
    mh_users.id,
    mh_users.username,
    mh_users.email,
    mh_users.password,
    mh_users.role_id,
    r.name AS role,
    mh_users.is_active,
    mh_users.is_email_verified,
    mh_users.is_profile_complete,
    mh_users.created_at,
    mh_users.updated_at,
    jsonb_build_object(
        'id', mh_candidates.id,
        'user_id', mh_candidates.user_id,
        'first_name', mh_candidates.first_name,
        'last_name', mh_candidates.last_name,
        'email', mh_candidates.email,
        'phone', mh_candidates.phone,
        'address', mh_candidates.address,
        'current_position', mh_candidates.current_position,
        'years_experience', mh_candidates.years_experience,
        'stack', mh_candidates.stack,
        'skills', mh_candidates.skills,
        'linkedin_url', mh_candidates.linkedin_url,
        'summary', mh_candidates.summary,
        'expected_salary', mh_candidates.expected_salary,
        'last_education', mh_candidates.last_education,
        'joining_availability', mh_candidates.joining_availability,
        'resume_url', mh_candidates.resume_url,
        'metadata', mh_candidates.metadata
    ) AS candidate_profile
FROM mh_users
LEFT JOIN mh_roles AS r ON r.id = mh_users.role_id
LEFT JOIN mh_candidates ON mh_users.id = mh_candidates.user_id
WHERE mh_users.id = %s
"""

get_user_by_username="""
SELECT * FROM mh_users WHERE username = %s
"""


get_user_by_email = """
SELECT 
    u.id,
    u.username,
    u.email,
    u.password,
    u.role_id,
    r.name AS role,
    u.is_active,
    u.is_email_verified,
    u.is_profile_complete,
    (
        SELECT jsonb_agg(p.code)
        FROM mh_permissions p
        INNER JOIN mh_role_permissions rp 
            ON rp.permission_id = p.id
        WHERE rp.role_id = u.role_id
    ) AS permissions
FROM mh_users AS u
LEFT JOIN mh_roles AS r 
    ON r.id = u.role_id
WHERE u.email = %s;
"""




update_user_details="""
UPDATE mh_users SET
username = %s,
email = %s,
password = %s,
role_id = %s,
is_active = %s,
is_email_verified = %s,
is_profile_complete = %s
WHERE id = %s
"""

delete_user_by_id="""
DELETE FROM mh_users WHERE id = %s
"""

delete_user_by_username="""
DELETE FROM mh_users WHERE username = %s
"""

delete_user_by_email="""
DELETE FROM mh_users WHERE email = %s
"""

get_all_users = """
SELECT
    mh_users.id,
    mh_users.username,
    mh_users.email,
    r.name AS role,
    mh_users.is_active
FROM mh_users
LEFT JOIN mh_roles AS r ON r.id = mh_users.role_id
"""

def build_get_all_users_by_roles_in(n: int) -> str:
    """SQL for users whose role name is in ``n`` placeholder values (case-insensitive match via params)."""
    if n < 1:
        raise ValueError("n must be at least 1")
    placeholders = ", ".join(["%s"] * n)
    return f"""
SELECT
    mh_users.id,
    mh_users.username,
    mh_users.email,
    r.name AS role,
    mh_users.is_active
FROM mh_users
INNER JOIN mh_roles AS r ON r.id = mh_users.role_id
WHERE LOWER(TRIM(r.name)) IN ({placeholders})
"""

verify_email="""
UPDATE mh_users SET is_email_verified = TRUE WHERE email = %s
"""

reset_password="""
UPDATE mh_users SET password = %s WHERE email = %s
"""

update_user="""
UPDATE mh_users SET username = %s, email = %s, 
is_active = %s, is_email_verified = %s, is_profile_complete = %s, role_id = %s WHERE id = %s
"""

delete_user="""
DELETE FROM mh_users WHERE id = %s
"""

get_permissions_by_user_id = """
SELECT jsonb_agg(p.code) AS permissions
FROM mh_permissions p
INNER JOIN mh_role_permissions rp ON rp.permission_id = p.id
INNER JOIN mh_users u ON u.role_id = rp.role_id
WHERE u.id = %s
"""
