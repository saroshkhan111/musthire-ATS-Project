"""
SQL used by autocreate. Canonical query strings are defined in auth and candidate
modules; this module re-exports what autocreate touches so all DB strings are
visible in one place.
"""

from modules.auth.models import (
    delete_user,
    get_user_by_email,
    get_user_by_username,
    insert_user,
)
from modules.candidate.models import (
    INSERT_CANDIDATE_QUERY,
    INSERT_CANDIDATE_RESUME_QUERY,
    UPDATE_USER_PROFILE_COMPLETE_QUERY,
)

__all__ = [
    "delete_user",
    "get_user_by_email",
    "get_user_by_username",
    "insert_user",
    "INSERT_CANDIDATE_QUERY",
    "INSERT_CANDIDATE_RESUME_QUERY",
    "UPDATE_USER_PROFILE_COMPLETE_QUERY",
]
