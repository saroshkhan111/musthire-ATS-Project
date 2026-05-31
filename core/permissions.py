"""
Permission System - Domain-Based Access Control

This module defines all permissions and their mappings to roles.
Provides utility functions for permission checking.
"""
from enum import Enum
from typing import Set, List, Dict


class Permission(str, Enum):
    """
    All permissions in the system.
    
    Naming Convention: {MODULE}_{ACTION}_{SCOPE}
    - MODULE: jobs, applications, candidates, users, dashboard, interviews
    - ACTION: create, view, update, delete
    - SCOPE: all (everyone's data), own (only own data), or none (basic)
    """
    
    # ═══════════════════════════════════════════════════════════════
    # JOBS MODULE
    # ═══════════════════════════════════════════════════════════════
    JOBS_CREATE = "jobs_create"
    JOBS_VIEW = "jobs_view"
    JOBS_UPDATE = "jobs_update"
    JOBS_DELETE = "jobs_delete"
    
    # ═══════════════════════════════════════════════════════════════
    # APPLICATIONS MODULE
    # ═══════════════════════════════════════════════════════════════
    APPS_CREATE_OWN = "applications_create_own"      # Candidate applies for job
    APPS_VIEW_ALL = "applications_view_all"          # HR/Admin sees all applications
    APPS_VIEW_OWN = "applications_view_own"          # Candidate sees own applications
    APPS_UPDATE_ALL = "applications_update_all"      # HR updates any application
    APPS_UPDATE_OWN = "applications_update_own"      # Candidate updates own application
    APPS_WITHDRAW = "applications_withdraw_own"      # Candidate withdraws application
    APPS_DELETE = "applications_delete"              # Admin deletes application
    APPS_PATCH = "applications_patch"                # HR/Manager/Admin patch application

    # ═══════════════════════════════════════════════════════════════
    # CANDIDATES MODULE
    # ═══════════════════════════════════════════════════════════════
    CAND_VIEW_ALL = "candidates_view_all"            # HR/Admin views all candidates
    CAND_VIEW_OWN = "candidates_view_own"            # Candidate views own profile
    CAND_UPDATE_ALL = "candidates_update_all"        # HR/Admin updates any candidate
    CAND_UPDATE_OWN = "candidates_update_own"        # Candidate updates own profile
    CAND_DELETE = "candidates_delete"                # Admin deletes candidate
    
    # ═══════════════════════════════════════════════════════════════
    # USERS MODULE (Admin Operations)
    # ═══════════════════════════════════════════════════════════════
    USERS_CREATE = "users_create"
    USERS_VIEW = "users_view"
    USERS_UPDATE = "users_update"
    USERS_DELETE = "users_delete"
    
    # ═══════════════════════════════════════════════════════════════
    # DASHBOARD MODULE
    # ═══════════════════════════════════════════════════════════════
    DASH_ADMIN = "dashboard_admin"
    DASH_HR = "dashboard_hr"
    DASH_MANAGER = "dashboard_manager"
    DASH_CANDIDATE = "dashboard_candidate"
    
    # ═══════════════════════════════════════════════════════════════
    # INTERVIEWS MODULE
    # ═══════════════════════════════════════════════════════════════
    INT_SCHEDULE = "interviews_schedule"
    INT_VIEW_ALL = "interviews_view_all"
    INT_VIEW_OWN = "interviews_view_own"
    INT_UPDATE = "interviews_update"
    INT_DELETE = "interviews_delete"


# ═══════════════════════════════════════════════════════════════════════════
# ROLE-PERMISSION MAPPING
# Defines what each role can do
# ═══════════════════════════════════════════════════════════════════════════

ROLE_PERMISSIONS: Dict[str, Set[Permission]] = {
    
    "admin": {
        # Admin has ALL permissions
        # Jobs
        Permission.JOBS_CREATE, Permission.JOBS_VIEW, 
        Permission.JOBS_UPDATE, Permission.JOBS_DELETE,
        # Applications
        Permission.APPS_VIEW_ALL, Permission.APPS_UPDATE_ALL,
        Permission.APPS_DELETE, Permission.APPS_PATCH,
        # Candidates
        Permission.CAND_VIEW_ALL, Permission.CAND_UPDATE_ALL, 
        Permission.CAND_DELETE,
        # Users
        Permission.USERS_CREATE, Permission.USERS_VIEW, 
        Permission.USERS_UPDATE, Permission.USERS_DELETE,
        # Dashboards
        Permission.DASH_ADMIN, Permission.DASH_HR, Permission.DASH_MANAGER,
        # Interviews
        Permission.INT_SCHEDULE, Permission.INT_VIEW_ALL,
        Permission.INT_UPDATE, Permission.INT_DELETE,
    },
    
    "hr": {
        # Jobs: Create, View, Update, Delete (Full CRUD)
        Permission.JOBS_CREATE, Permission.JOBS_VIEW, Permission.JOBS_UPDATE, Permission.JOBS_DELETE,
        # Applications: View All, Update All (NO Delete)
        Permission.APPS_VIEW_ALL, Permission.APPS_UPDATE_ALL, Permission.APPS_PATCH,
        # Candidates: View All, Update All, Delete
        Permission.CAND_VIEW_ALL, Permission.CAND_UPDATE_ALL,
        Permission.CAND_DELETE,
        # Users: view directory / get-all-users (no admin-only create/update/delete)
        Permission.USERS_VIEW,
        # Dashboard: HR and Manager dashboards
        Permission.DASH_HR, Permission.DASH_MANAGER,
        # Interviews: Schedule, View All, Update, Delete
        Permission.INT_SCHEDULE, Permission.INT_VIEW_ALL,
        Permission.INT_UPDATE, Permission.INT_DELETE,
    },
    
    "manager": {
        # Manager now has the same permissions as HR
        # Jobs: Create, View, Update, Delete (Full CRUD)
        Permission.JOBS_CREATE, Permission.JOBS_VIEW, Permission.JOBS_UPDATE, Permission.JOBS_DELETE,
        # Applications: View All, Update All (NO Delete)
        Permission.APPS_VIEW_ALL, Permission.APPS_UPDATE_ALL, Permission.APPS_PATCH,
        # Candidates: View All, Update All, Delete
        Permission.CAND_VIEW_ALL, Permission.CAND_UPDATE_ALL,
        Permission.CAND_DELETE,
        # Users: view directory / get-all-users (no admin-only create/update/delete)
        Permission.USERS_VIEW,
        # Dashboard: Manager and HR dashboards
        Permission.DASH_MANAGER, Permission.DASH_HR,
        # Interviews: Schedule, View All, Update, Delete
        Permission.INT_SCHEDULE, Permission.INT_VIEW_ALL,
        Permission.INT_UPDATE, Permission.INT_DELETE,
    },
    
    "candidate": {
        # Jobs: View public jobs
        Permission.JOBS_VIEW,
        # Applications: Create own, View own, Update own, Withdraw
        Permission.APPS_CREATE_OWN, Permission.APPS_VIEW_OWN,
        Permission.APPS_UPDATE_OWN, Permission.APPS_WITHDRAW,
        # Candidates: View own, Update own
        Permission.CAND_VIEW_OWN, Permission.CAND_UPDATE_OWN,
        # Dashboard: Candidate only
        Permission.DASH_CANDIDATE,
        # Interviews: View own only
        Permission.INT_VIEW_OWN,
    },
}


# ═══════════════════════════════════════════════════════════════════════════
# UTILITY FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════

def get_permissions_for_role(role: str) -> List[str]:
    """
    Get list of permission codes for a role.
    
    Args:
        role: Role name (case-insensitive)
        
    Returns:
        List of permission code strings
        
    Usage:
        perms = get_permissions_for_role("hr")
        # Returns: ["jobs_create", "jobs_view", ...]
    """
    perms = ROLE_PERMISSIONS.get(role.lower(), set())
    return [p.value for p in perms]


def has_permission(user_permissions: List[str], required: Permission) -> bool:
    """
    Check if user has a specific permission.
    
    Args:
        user_permissions: List of user's permission codes
        required: Required Permission enum
        
    Returns:
        True if user has the permission
        
    Usage:
        if has_permission(user["permissions"], Permission.JOBS_CREATE):
            # Allow job creation
    """
    return required.value in user_permissions


def has_any_permission(user_permissions: List[str], required: List[Permission]) -> bool:
    """
    Check if user has ANY of the required permissions.
    
    Args:
        user_permissions: List of user's permission codes
        required: List of Permission enums (any one needed)
        
    Returns:
        True if user has at least one permission
        
    Usage:
        if has_any_permission(perms, [Permission.APPS_VIEW_ALL, Permission.APPS_VIEW_OWN]):
            # Allow viewing
    """
    return any(p.value in user_permissions for p in required)


def has_all_permissions(user_permissions: List[str], required: List[Permission]) -> bool:
    """
    Check if user has ALL required permissions.
    
    Args:
        user_permissions: List of user's permission codes
        required: List of Permission enums (all needed)
        
    Returns:
        True if user has all permissions
    """
    return all(p.value in user_permissions for p in required)


def get_access_scope(user_permissions: List[str], module: str, action: str) -> str:
    """
    Determine access scope for a module action.
    
    Args:
        user_permissions: User's permissions list
        module: Module name (e.g., "applications")
        action: Action name (e.g., "view")
        
    Returns:
        "all" - Can access all records
        "own" - Can access only own records
        None - No access
        
    Usage:
        scope = get_access_scope(perms, "applications", "view")
        if scope == "all":
            # Show all applications
        elif scope == "own":
            # Show only user's applications
    """
    all_perm = f"{module}_{action}_all"
    own_perm = f"{module}_{action}_own"
    basic_perm = f"{module}_{action}"
    
    if all_perm in user_permissions:
        return "all"
    elif own_perm in user_permissions or basic_perm in user_permissions:
        return "own"
    return None
