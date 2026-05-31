"""
Permission Decorators - Clean, Reusable Authorization

This module provides decorators for permission-based access control.
Use these instead of hardcoded role checks in routes.
"""
from functools import wraps
from inspect import isawaitable
from typing import List, Callable, Optional
from fastapi import HTTPException, Depends, status
from fastapi.security import HTTPBearer

from modules.auth.dependencies import get_current_user
from core.permissions import Permission, has_permission, has_any_permission
from core.responses import ErrorMessage

# Security scheme for OpenAPI/Swagger UI
security_scheme = HTTPBearer()


class PermissionDenied(HTTPException):
    """Custom exception for permission denied errors."""
    
    def __init__(self, detail: str = ErrorMessage.ACCESS_DENIED):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail
        )


def require_permission(permission: Permission):
    """
    Decorator: Require a single specific permission.
    
    Usage:
        @router.post("/users")
        @require_permission(Permission.USERS_CREATE)
        async def create_user(current_user: dict = Depends(get_current_user)):
            # Only users with USERS_CREATE permission can access
            ...
    
    Args:
        permission: The Permission enum value required
        
    Raises:
        PermissionDenied: If user lacks the required permission
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, current_user: dict = Depends(get_current_user), **kwargs):
            user_perms = current_user.get("permissions", [])
            
            if not has_permission(user_perms, permission):
                raise PermissionDenied(
                    f"Access denied. Required permission: {permission.value}"
                )
            
            result = func(*args, current_user=current_user, **kwargs)
            return await result if isawaitable(result) else result
        
        # Mark function as requiring authentication for OpenAPI schema
        wrapper.__requires_auth__ = True
        return wrapper
    return decorator


def require_any_permission(permissions: List[Permission]):
    """
    Decorator: Require ANY ONE of the specified permissions.
    
    Usage:
        @router.get("/applications")
        @require_any_permission([Permission.APPS_VIEW_ALL, Permission.APPS_VIEW_OWN])
        async def get_applications(current_user: dict = Depends(get_current_user)):
            # Users with either permission can access
            ...
    
    Args:
        permissions: List of Permission enum values (any one is sufficient)
        
    Raises:
        PermissionDenied: If user lacks all the specified permissions
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, current_user: dict = Depends(get_current_user), **kwargs):
            user_perms = current_user.get("permissions", [])
            
            if not has_any_permission(user_perms, permissions):
                perm_names = [p.value for p in permissions]
                raise PermissionDenied(
                    f"Access denied. Required one of: {', '.join(perm_names)}"
                )
            
            result = func(*args, current_user=current_user, **kwargs)
            return await result if isawaitable(result) else result
        return wrapper
    return decorator


def require_all_permissions(permissions: List[Permission]):
    """
    Decorator: Require ALL specified permissions.
    
    Usage:
        @router.delete("/critical-data")
        @require_all_permissions([Permission.USERS_DELETE, Permission.DASH_ADMIN])
        async def delete_critical_data(current_user: dict = Depends(get_current_user)):
            # Only users with BOTH permissions can access
            ...
    
    Args:
        permissions: List of Permission enum values (all are required)
        
    Raises:
        PermissionDenied: If user lacks any of the specified permissions
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, current_user: dict = Depends(get_current_user), **kwargs):
            user_perms = current_user.get("permissions", [])
            
            missing = [p.value for p in permissions if p.value not in user_perms]
            if missing:
                raise PermissionDenied(
                    f"Access denied. Missing required permissions: {', '.join(missing)}"
                )
            
            result = func(*args, current_user=current_user, **kwargs)
            return await result if isawaitable(result) else result
        return wrapper
    return decorator


def check_ownership_or_permission(
    resource_user_id: str,
    current_user_id: str,
    has_all_access: bool
) -> bool:
    """
    Helper function: Check if user owns resource OR has 'all' permission.
    
    Usage in endpoints:
        user_perms = current_user.get("permissions", [])
        has_all = has_permission(user_perms, Permission.APPS_VIEW_ALL)
        
        if not check_ownership_or_permission(app.user_id, current_user["user_id"], has_all):
            raise HTTPException(403, "Not your application")
    
    Args:
        resource_user_id: User ID of the resource owner
        current_user_id: Current logged-in user's ID
        has_all_access: Whether user has 'all' permission
        
    Returns:
        True if access is allowed, False otherwise
    """
    if has_all_access:
        return True
    return str(resource_user_id) == str(current_user_id)


def get_access_scope_from_user(current_user: dict, module: str, action: str) -> str:
    """
    Get access scope (all/own/none) for current user.
    
    Usage:
        scope = get_access_scope_from_user(current_user, "applications", "view")
        if scope == "all":
            # Fetch all applications
        elif scope == "own":
            # Fetch only user's applications
        else:
            raise PermissionDenied()
    
    Args:
        current_user: Current user dict from get_current_user
        module: Module name (applications, candidates, etc.)
        action: Action name (view, update, delete, etc.)
        
    Returns:
        "all" - Can access all records
        "own" - Can access only own records
        None - No access
    """
    user_perms = current_user.get("permissions", [])
    
    all_perm = f"{module}_{action}_all"
    own_perm = f"{module}_{action}_own"
    basic_perm = f"{module}_{action}"
    
    if all_perm in user_perms:
        return "all"
    elif own_perm in user_perms or basic_perm in user_perms:
        return "own"
    return None
