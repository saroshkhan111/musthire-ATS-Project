"""
Authentication CRUD Operations
Handles all database operations for user authentication and management.
"""
from typing import List, Optional

from . import models
from db.postgresql import execute_db_action, async_execute_db_action
from .schemas.models import User, UpdateUserRequest
from dependencies.logger import Logger
from core.schemas import ServiceResult
from core.constants import ROLE_MAP, get_role_id
from core.responses import ErrorMessage
from fastapi import status, HTTPException
from modules.auth.models import CREATE_USER_TABLE
from core.constants import ROLE_MAP

logger = Logger(name="Auth", level="INFO")

# ROLE_MAP is now imported from core.constants - Single Source of Truth


def init_tables() -> None:
    """Initialize user tables if they don't exist."""
    res = execute_db_action(CREATE_USER_TABLE, commit=True, ServiceResult=ServiceResult)
    if not res.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    logger.info("User table verified or created successfully.")


async def create_user(user: User) -> ServiceResult:
    """
    Create a new user in the database.
    
    Args:
        user: User object containing registration details
        
    Returns:
        ServiceResult with success status and user data
    """
    return await async_execute_db_action(
        models.insert_user,
        (
            user.username,
            user.email,
            user.password,
            user.role_id,
            user.is_active,
            user.is_profile_complete
        ),
        commit=True,
        logger=logger,
        ServiceResult=ServiceResult
    )


async def get_user_by_id(user_id: str) -> ServiceResult:
    """Retrieve user by their unique ID."""
    return await async_execute_db_action(
        models.get_users_by_id, 
        (user_id,), 
        fetchone=True, 
        logger=logger, 
        ServiceResult=ServiceResult
    )


async def get_user_by_email(email: str) -> ServiceResult:
    """Retrieve user by email address."""
    return await async_execute_db_action(
        models.get_user_by_email, 
        (email,), 
        fetchone=True, 
        logger=logger, 
        ServiceResult=ServiceResult
    )


async def get_user_by_username(username: str) -> ServiceResult:
    """Retrieve user by username."""
    return await async_execute_db_action(
        models.get_user_by_username, 
        (username,), 
        fetchone=True, 
        logger=logger, 
        ServiceResult=ServiceResult
    )


def _normalize_role_filters(roles: Optional[List[str]]) -> Optional[List[str]]:
    """Deduplicate role names, lowercase, preserve order. Returns None if nothing left."""
    if not roles:
        return None
    seen = set()
    out: List[str] = []
    for raw in roles:
        if raw is None:
            continue
        r = str(raw).strip().lower()
        if not r or r in seen:
            continue
        seen.add(r)
        out.append(r)
    return out or None


async def get_all_users(roles: Optional[List[str]] = None) -> ServiceResult:
    """Retrieve all users. If ``roles`` is non-empty, only users whose role is in that list."""
    normalized = _normalize_role_filters(roles)
    if normalized:
        query = models.build_get_all_users_by_roles_in(len(normalized))
        return await async_execute_db_action(
            query,
            tuple(normalized),
            fetchall=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
    return await async_execute_db_action(
        models.get_all_users,
        fetchall=True,
        logger=logger,
        ServiceResult=ServiceResult,
    )


async def verify_email(email: str) -> ServiceResult:
    """Mark user's email as verified."""
    return await async_execute_db_action(
        models.verify_email, 
        (email,), 
        commit=True, 
        logger=logger, 
        ServiceResult=ServiceResult
    )


async def reset_password(email: str, new_password: str) -> ServiceResult:
    """Update user's password."""
    return await async_execute_db_action(
        models.reset_password, 
        (new_password, email), 
        commit=True, 
        logger=logger, 
        ServiceResult=ServiceResult
    )

async def verify_hr_invitaion(email: str) -> ServiceResult:
    """Verify HR invitation for a user (marks email as verified)."""
    return await async_execute_db_action(
        models.verify_email, 
        (email,), 
        commit=True, 
        logger=logger, 
        ServiceResult=ServiceResult
    )


async def update_user(user_id: str, user: UpdateUserRequest) -> ServiceResult:
    """
    Update user information by ID.
    
    Args:
        user_id: Unique identifier of the user
        user: UpdateUserRequest with fields to update
        
    Returns:
        ServiceResult with success status
    """
    user_data = await get_user_by_id(user_id)
    if not (user_data.success and user_data.data):
        return ServiceResult(
            success=False,
            message="User not found",
            status_code=status.HTTP_404_NOT_FOUND
        )
    
    # Update only provided fields
    if user.username is not None:
        user_data.data["username"] = user.username
    if user.email is not None:
        user_data.data["email"] = user.email
    if user.role is not None:
        role_id = get_role_id(user.role.lower())
        if role_id is None:
            return ServiceResult(
                success=False,
                message=f"Invalid role: {user.role}",
                status_code=status.HTTP_400_BAD_REQUEST
            )
        user_data.data["role_id"] = role_id
    if user.is_active is not None:
        user_data.data["is_active"] = user.is_active
    if user.is_profile_complete is not None:
        user_data.data["is_profile_complete"] = user.is_profile_complete

    # Build tuple to match update_user query exactly (7 params, no role column).
    # Order: username, email, is_active, is_email_verified, is_profile_complete, role_id, user_id
    def _to_bool(v, default: bool) -> bool:
        if isinstance(v, bool):
            return v
        if v is None:
            return default
        s = str(v).lower()
        if s in ("true", "1", "yes"):
            return True
        if s in ("false", "0", "no"):
            return False
        return default

    update_params = (
        user_data.data.get("username") or "",
        user_data.data.get("email") or "",
        _to_bool(user_data.data.get("is_active"), True),
        _to_bool(user_data.data.get("is_email_verified"), False),
        _to_bool(user_data.data.get("is_profile_complete"), False),
        user_data.data.get("role_id"),
        user_id,
    )

    return await async_execute_db_action(
        models.update_user,
        update_params,
        commit=True,
        logger=logger,
        ServiceResult=ServiceResult
    )


async def get_permissions_by_user_id(user_id: str) -> ServiceResult:
    """Retrieve permissions for a user by their ID."""
    return await async_execute_db_action(
        models.get_permissions_by_user_id,
        (user_id,),
        fetchone=True,
        logger=logger,
        ServiceResult=ServiceResult
    )


async def delete_user(user_id: str) -> ServiceResult:
    """
    Delete a user by ID.
    
    Args:
        user_id: Unique identifier of the user to delete
        
    Returns:
        ServiceResult with success status
    """
    user_data = await get_user_by_id(user_id)
    if not (user_data.success and user_data.data):
        return ServiceResult(
            success=False, 
            message="User not found", 
            status_code=status.HTTP_404_NOT_FOUND
        )
    
    return await async_execute_db_action(
        models.delete_user, 
        (user_id,), 
        commit=True, 
        logger=logger, 
        ServiceResult=ServiceResult
    )

