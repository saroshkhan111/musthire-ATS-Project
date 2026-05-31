"""
Centralized Constants - Single Source of Truth
All role and permission definitions in ONE place.

This file eliminates duplicate ROLE_MAP definitions across the codebase.
Import from here instead of defining locally.
"""
from enum import IntEnum, Enum
from typing import Dict


class RoleID(IntEnum):
    """
    Database role IDs - must match mh_roles table.
    
    Usage:
        from core.constants import RoleID
        if user.role_id == RoleID.ADMIN:
            ...
    """
    ADMIN = 1
    HR = 2
    MANAGER = 3
    CANDIDATE = 4


class RoleName(str, Enum):
    """
    Role names as string enum.
    
    Usage:
        from core.constants import RoleName
        if user.role == RoleName.ADMIN:
            ...
    """
    ADMIN = "admin"
    HR = "hr"
    MANAGER = "manager"
    CANDIDATE = "candidate"


# Single source of truth for role name to ID mapping
ROLE_MAP: Dict[str, int] = {
    "admin": RoleID.ADMIN,
    "hr": RoleID.HR,
    "manager": RoleID.MANAGER,
    "candidate": RoleID.CANDIDATE
}

# Reverse mapping: ID to name
ROLE_ID_TO_NAME: Dict[int, str] = {v: k for k, v in ROLE_MAP.items()}


def get_role_id(role_name: str) -> int:
    """
    Get role ID from role name.
    
    Args:
        role_name: Role name string (case-insensitive)
        
    Returns:
        Role ID integer or None if invalid
        
    Usage:
        role_id = get_role_id("admin")  # Returns 1
        role_id = get_role_id("HR")     # Returns 2
    """
    if role_name is None:
        return None
    return ROLE_MAP.get(role_name.lower())


def get_role_name(role_id: int) -> str:
    """
    Get role name from role ID.
    
    Args:
        role_id: Role ID integer
        
    Returns:
        Role name string or None if invalid
        
    Usage:
        role_name = get_role_name(1)  # Returns "admin"
    """
    return ROLE_ID_TO_NAME.get(role_id)


def is_valid_role(role_name: str) -> bool:
    """
    Check if role name is valid.
    
    Args:
        role_name: Role name to validate
        
    Returns:
        True if valid, False otherwise
    """
    if role_name is None:
        return False
    return role_name.lower() in ROLE_MAP
