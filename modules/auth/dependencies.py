from .schemas.request import LoginRequest, RegisterUserRequest
from .schemas.models import User
from . import crud
from core.schemas import ServiceResult
from core.responses import ErrorMessage, AuthenticationError, AuthorizationError
from core.constants import ROLE_MAP, get_role_id  # Import from centralized constants
from dependencies.logger import Logger
from fastapi import Depends, HTTPException, status, Request
from typing import Annotated, Optional
from core.config import settings
from jose import JWTError
from dependencies.token_manager import token_manager
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


from core.security import verify_token
from modules.utils.password import hash_password, verify_password, validate_password

logger = Logger(name="AuthDependencies", level="INFO")


async def exchange_google_authorization_code(
    code: str, redirect_uri: str
) -> Optional[dict]:
    """
    Exchange Google OAuth2 authorization code for the full token JSON:
    access_token, id_token (if openid scope), refresh_token, expires_in, etc.
    """
    client_id = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", None) or ""
    client_secret = getattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", None) or ""
    if not client_id or not client_secret:
        logger.warning("Google OAuth client ID or secret not configured for code exchange")
        return None
    try:
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=15.0,
            )
            resp.raise_for_status()
            data = resp.json()
            logger.info("Google code exchange succeeded")
            return data
    except Exception as e:
        logger.warning(f"Google code exchange failed: {e!s}")
        return None


async def exchange_google_code_for_tokens(code: str, redirect_uri: str) -> Optional[str]:
    """
    Exchange Google OAuth2 authorization code for tokens.
    Returns the id_token string if successful, None otherwise.
    Requires GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET.
    """
    data = await exchange_google_authorization_code(code, redirect_uri)
    if not data:
        return None
    id_token = data.get("id_token")
    if not id_token:
        logger.warning("Google token response missing id_token")
        return None
    return id_token


async def verify_login(login_request: LoginRequest) -> ServiceResult:
    """
    Verify user login credentials.
    Returns:
        ServiceResult with success status and user data if valid
    """

    user_result = await crud.get_user_by_email(login_request.email)

    if not user_result.success or not user_result.data:
        logger.warning(f"Login attempt with invalid email: {login_request.email}")
        return ServiceResult(success=False, message="Invalid email or password", data=None,status_code=status.HTTP_401_UNAUTHORIZED)

    user_data = {
    "id": user_result.data["id"],
    "username": user_result.data["username"],
    "email": user_result.data["email"],
    "password": user_result.data["password"],
    "role": user_result.data["role"],
    "is_active": user_result.data["is_active"],
    "is_email_verified": user_result.data["is_email_verified"],
    "is_profile_complete": user_result.data["is_profile_complete"],
    "permissions": user_result.data.get("permissions") or [],
}



    # Check if user is active
    if not user_data.get('is_active', False):
        logger.warning(f"Login attempt with inactive user: {login_request.email}")
        return ServiceResult(success=False, message="User Account is deactivated", data=None,status_code=status.HTTP_401_UNAUTHORIZED)
    
    # Validate password length (must be at least 8 characters)
    try:
        validate_password(login_request.password, min_length=8)
    except HTTPException as e:
        logger.warning(f"Login attempt with weak password for user: {login_request.email}")
        return ServiceResult(
            success=False, 
            message=e.detail, 
            data=None,
            status_code=status.HTTP_400_BAD_REQUEST
        )
    
    # Verify password
    stored_password = user_data.get('password')
    if not stored_password:
        logger.error(f"No password found for user: {login_request.email}")
        return ServiceResult(success=False, message="Invalid email or password", data=None,status_code=status.HTTP_401_UNAUTHORIZED)
    
    # Check if password matches (assuming bcrypt hashing)
    if not verify_password(login_request.password, stored_password):
        logger.warning(f"Invalid password attempt for user: {login_request.email}")
        return ServiceResult(success=False, message="Invalid email or password", data=None,status_code=status.HTTP_401_UNAUTHORIZED)
    
    # Remove password from user data before returning
    user_data_safe = {k: v for k, v in user_data.items() if k != 'password'}
    
    
    logger.info(f"Successful login for user: {login_request.email}")
    return ServiceResult(success=True, message="Login successful", data=user_data_safe)
    


async def register_user(register_request: RegisterUserRequest) -> ServiceResult:
    """
    Create a new user account.
    
    Args:
        register_request: RegisterUserRequest containing user details
        
    Returns:
        ServiceResult with success status and user data if created
    """
    try:
        # Check if user already exists by email
        existing_user = await crud.get_user_by_email(register_request.email)
        if existing_user.success and existing_user.data:
            logger.warning(f"Registration attempt with existing email: {register_request.email}")
            return ServiceResult(
                success=False,
                message="User with this email already exists",
                data=None,
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        # Hash password
        hashed_password = hash_password(register_request.password)
        
        # Get role ID from centralized constants (Single Source of Truth)
        role_str = register_request.role.lower()  # normalize string
        role_id = get_role_id(role_str)  # Use centralized function

        if role_id is None:
            return ServiceResult(
                success=False,
                message=f"Invalid role: {register_request.role}",
                data=None,
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        # Create user object with both role and role_id
        user = User(
            username=register_request.username,
            email=register_request.email, 
            password=hashed_password,
            role=role_str,    # store string role
            role_id=role_id,  # store numeric role_id
            is_active=register_request.is_active,
            is_profile_complete=register_request.is_profile_complete
        )
        
        # Create user in database
        result = await crud.create_user(user)
        
        if result.success:
            logger.info(f"User created successfully: {register_request.email}")
            # Remove password from response
            user_data_safe = {
                "username": user.username,
                "email": user.email,
                "role": user.role,
                "role_id": user.role_id,
                "is_active": user.is_active,
                "is_profile_complete": user.is_profile_complete
            }
            return ServiceResult(
                success=True,
                message="User created successfully",
                data=user_data_safe
            )
        else:
            logger.error(f"Failed to create user: {register_request.email}")
            return result
            
    except Exception as e:
        logger.error(f"Error during user creation: {e}")
        return ServiceResult(
            success=False,
            message="User creation failed",
            data=None,
            status_code=status.HTTP_400_BAD_REQUEST
        )

async def login(login_request: LoginRequest) -> ServiceResult:
    """
    Login function that verifies credentials and returns access and refresh tokens.
        
    Returns:
        ServiceResult with login status and tokens
    """
    # Verify user credentials
    auth_result = await verify_login(login_request)
    
    if not auth_result.success:
        return ServiceResult(success=False, message="Invalid email or password", data=None,status_code=status.HTTP_401_UNAUTHORIZED)
    
    # Generate tokens for authenticated user
    # token_manager automatically strips permissions from the payload
    user_data = auth_result.data
    access_token = token_manager.create_access_token(data=user_data)
    refresh_token = token_manager.create_refresh_token(data=user_data)
    
    # Return tokens along with user data
    return ServiceResult(
        success=True,

        message="Login successful",
        data={
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": user_data
        }
    )


async def login_or_register_google(id_token: str) -> ServiceResult:
    """
    Sign in / register with Google (id_token flow).
    Verifies Google ID token, gets or creates user, issues app JWT.
    Returns same shape as login(): access_token, refresh_token, token_type, user.
    """
    from .services.google_oauth_service import authenticate_with_google
    return await authenticate_with_google(id_token)


oauth2_scheme = HTTPBearer()

async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(oauth2_scheme)]
):
    try:
        token = credentials.credentials
        token_data = verify_token(token)

        if not token_data or not token_data.user_id:
            raise AuthenticationError(ErrorMessage.TOKEN_INVALID)

        # Convert token_data to dict
        user_dict = token_data.model_dump()

        # Fetch permissions fresh from DB (not stored in token anymore to reduce token size)
        permissions_result = await crud.get_permissions_by_user_id(token_data.user_id)
        if permissions_result.success and permissions_result.data:
            user_dict["permissions"] = permissions_result.data.get("permissions") or []
        else:
            user_dict["permissions"] = []

        # Refresh the token with updated last_activity to keep session alive
        # Store the new token in request.state so middleware can add it to response headers
        new_token = token_manager.refresh_access_token_with_activity(token)
        if new_token:
            request.state.new_access_token = new_token

        return user_dict
    except HTTPException:
        # Re-raise HTTPException from verify_token as-is
        raise
    except JWTError:
        raise AuthenticationError(ErrorMessage.TOKEN_EXPIRED)
    except Exception as e:
        logger.error(f"Authentication error: {e}")
        raise AuthenticationError(ErrorMessage.TOKEN_INVALID)


# PROBLEM: Function failed to detect permissions with "_own" suffix (e.g. candidates_view_own)
# FIX: Now checks both formats - {module}_{action}_own AND {module}_{action}
def check_permission(current_user: dict, module_name: str, action: str):
    """
    Checks if the user has permission for a specific module and action.
    Returns:
        "all"  -> if user has <module>_<action>_all permission, or staff role for applications/users view
        "own"  -> if user has <module>_<action>_own or <module>_<action> permission
    Raises:
        AuthorizationError: if the user is not allowed.
    """
    permissions = current_user.get("permissions", [])

    # admin / hr / manager: always "all" scope for viewing applications (role is authoritative; DB
    # permission rows are sometimes missing or out of sync after deploys)
    if module_name == "applications" and action == "view":
        if str(current_user.get("user_type", "")).lower() in (
            "admin",
            "hr",
            "manager",
        ):
            return "all"

    # Same for listing users (get-all-users): HR and Manager align with staff workflows; DB grants
    # may omit users_view for legacy installs.
    if module_name == "users" and action == "view":
        if str(current_user.get("user_type", "")).lower() in (
            "admin",
            "hr",
            "manager",
        ):
            return "all"

    # Check for "all" scope permission
    if f"{module_name}_{action}_all" in permissions:
        return "all"
    # Check for "own" scope permission (both formats: _own suffix and without suffix)
    elif f"{module_name}_{action}_own" in permissions or f"{module_name}_{action}" in permissions:
        return "own"
    else:
        # Use standardized error message
        raise AuthorizationError(
            message=f"Access denied. You don't have permission to {action} {module_name}."
        )

def require_roles(allowed_roles: list[str]):
    def checker(current_user=Depends(get_current_user)):
        user_role = current_user.get("user_type", "").lower()
        allowed_roles_lower = [role.lower() for role in allowed_roles]

        if user_role not in allowed_roles_lower:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=ErrorMessage.ROLE_NOT_ALLOWED  # Use standardized error message
            )

        return current_user
    return checker

def require_role(role: str):
    return require_roles([role])


