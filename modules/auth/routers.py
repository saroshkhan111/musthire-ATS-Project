"""
Authentication Routes
Handles user registration, login, email verification, and password management.
"""
from typing import List, Optional
from urllib.parse import urlencode
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from jose import JWTError

from core.schemas import TokenData, ServiceResult
from core.config import settings
from core.constants import ROLE_MAP, get_role_id, is_valid_role
from core.permissions import Permission
from .schemas.request import RegisterUserRequest, LoginRequest, EnumRole, CreateUserRequest, GoogleLoginRequest
from .dependencies import (
    register_user,
    login,
    login_or_register_google,
    exchange_google_code_for_tokens,
    exchange_google_authorization_code,
    get_current_user,
    check_permission,
    require_roles,
)
from .decorators import require_permission, PermissionDenied
from . import crud
from dependencies.token_manager import token_manager
from modules.utils.email_token import (
    create_email_verification_token, 
    verify_email_verification_token,
    create_password_reset_token,
    verify_password_reset_token
)
from modules.utils.email import send_verification_email, send_password_reset_email, send_hr_invite
from modules.utils.password import hash_password
from .schemas.models import User, UpdateUserRequest
from core.constants import ROLE_MAP
from core.permissions import Permission
from modules.auth.decorators import require_permission
from modules.ai_report.oauth import (
    complete_interview_report_google_callback,
    interview_report_redirect_uri,
)
from modules.auth.resume_view_browser import (
    RESUME_VIEW_COOKIE_NAME,
    create_viewer_cookie_token,
    is_must_company_email,
    resume_view_redirect_uri,
    resolve_google_email_after_code_exchange,
    verify_resume_oauth_state,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=ServiceResult)
async def register(register_user_request: RegisterUserRequest):
    token = create_email_verification_token(
        {"email": register_user_request.email},
        register_user_request.redirect_url
    )
    await send_verification_email(register_user_request.email, token)
    response = await register_user(register_user_request)
    return response





@router.post("/send-verification-email", response_model=ServiceResult)
async def send_verify_email(email: str):
    """
    Resend email verification link.
    
    - Generates new verification token
    - Sends email to provided address
    """
    token = create_email_verification_token({"email": email})
    await send_verification_email(email, token)
    return ServiceResult(success=True, message="Verification email sent")


@router.post("/verify-email", response_model=ServiceResult)
async def verify_email(token: str):
    """
    Verify user's email address.
    
    - Validates the verification token
    - Marks email as verified in database
    """
    payload = verify_email_verification_token(token)
    if payload:
        response = await crud.verify_email(payload["email"])
        return response
    return ServiceResult(
        success=False, 
        message="Invalid or expired token", 
        data=None,
        status_code=status.HTTP_401_UNAUTHORIZED
    )


@router.post("/login", response_model=ServiceResult)
async def login_user(
    login_request: LoginRequest
):
    response = await login(login_request)
    return response


_AUTH_RESPONSE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, private",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


@router.post("/google", response_model=ServiceResult)
async def google_signin(body: GoogleLoginRequest):
    """
    Sign in with Google (OAuth 2.0 id_token flow).
    Body: { "id_token": "GOOGLE_ID_TOKEN_FROM_FRONTEND" }. Returns access_token, refresh_token, user.
    """
    response = await login_or_register_google(body.id_token.strip())
    for key, value in _AUTH_RESPONSE_HEADERS.items():
        response.headers[key] = value
    return response


def _frontend_success_url() -> str:
    """URL to redirect to after Google callback (tokens in fragment)."""
    url = getattr(settings, "GOOGLE_OAUTH_FRONTEND_SUCCESS_URL", None) or ""
    if url:
        return url.rstrip("/")
    urls = getattr(settings, "FRONTEND_URLS", None) or []
    if urls:
        return (urls[0] or "").rstrip("/")
    return "http://localhost:3000"


@router.get("/callback/google")
async def google_callback(
    code: Optional[str] = Query(None, description="Authorization code from Google"),
    error: Optional[str] = Query(None, description="Error from Google (e.g. access_denied)"),
    state: Optional[str] = Query(None),
):
    """
    Google OAuth2 redirect callback.
    - Register this URL in Google Cloud as redirect_uri: e.g. http://localhost:8000/auth/callback/google
    - User is sent here after signing in with Google. Backend exchanges `code` for tokens,
      creates or logs in the user, then redirects to frontend with access_token in the URL fragment.
    - Frontend should read the fragment (e.g. #access_token=...&refresh_token=...&token_type=bearer)
      and store tokens, then navigate into the app.
    """
    base = _frontend_success_url()
    if error:
        fragment = urlencode({"error": error})
        return RedirectResponse(url=f"{base}#{fragment}", status_code=302)
    if not code:
        fragment = urlencode({"error": "missing_code"})
        return RedirectResponse(url=f"{base}#{fragment}", status_code=302)

    redirect_uri = getattr(settings, "GOOGLE_OAUTH_REDIRECT_URI", None) or ""
    if not redirect_uri:
        fragment = urlencode({"error": "redirect_uri_not_configured"})
        return RedirectResponse(url=f"{base}#{fragment}", status_code=302)

    id_token = await exchange_google_code_for_tokens(code, redirect_uri)
    if not id_token:
        fragment = urlencode({"error": "invalid_or_expired_code"})
        return RedirectResponse(url=f"{base}#{fragment}", status_code=302)

    result = await login_or_register_google(id_token)
    if not result.success:
        fragment = urlencode({"error": (result.message or "login_failed").replace(" ", "_")})
        return RedirectResponse(url=f"{base}#{fragment}", status_code=302)

    data = result.data or {}
    fragment = urlencode({
        "access_token": data.get("access_token", ""),
        "refresh_token": data.get("refresh_token", ""),
        "token_type": data.get("token_type", "bearer"),
    })
    return RedirectResponse(url=f"{base}#{fragment}", status_code=302)


@router.get("/callback/google-resume-view")
async def google_resume_view_callback(
    code: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
):
    """
    OAuth callback for browser-based resume PDF viewing.

    Register redirect URI: {BACKEND_URL}/auth/callback/google-resume-view
    (Interview reports use /auth/callback/google-interview-report instead.)
    """
    if error:
        return HTMLResponse(
            content=f"<html><body><h1>Sign-in cancelled</h1><p>{error}</p></body></html>",
            status_code=400,
        )
    if not code or not state:
        return HTMLResponse(
            content="<html><body><h1>Missing sign-in parameters</h1></body></html>",
            status_code=400,
        )
    try:
        next_url = verify_resume_oauth_state(state)
    except JWTError:
        return HTMLResponse(
            content="<html><body><h1>Invalid or expired sign-in state</h1></body></html>",
            status_code=400,
        )

    redirect_uri = resume_view_redirect_uri()
    token_data = await exchange_google_authorization_code(code, redirect_uri)
    if not token_data:
        return HTMLResponse(
            content="<html><body><h1>Could not complete Google sign-in (token exchange failed)</h1></body></html>",
            status_code=400,
        )

    client_id = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "") or ""
    email = await resolve_google_email_after_code_exchange(token_data, client_id=client_id)
    if not email:
        return HTMLResponse(
            content=(
                "<html><body><h1>Could not read your email</h1>"
                "<p>Google did not return an email. Ensure OAuth scopes include email / openid.</p></body></html>"
            ),
            status_code=400,
        )

    if not is_must_company_email(email):
        return HTMLResponse(
            content=(
                "<html><body><h1>Access denied</h1>"
                "<p>Only an allowed @must.company Google account can open this page.</p></body></html>"
            ),
            status_code=403,
        )

    viewer_jwt = create_viewer_cookie_token(email)
    resp = RedirectResponse(url=next_url, status_code=302)
    resp.set_cookie(
        key=RESUME_VIEW_COOKIE_NAME,
        value=viewer_jwt,
        max_age=8 * 3600,
        httponly=True,
        samesite="lax",
        secure=not settings.LOCAL,
        path="/",
    )
    return resp


@router.get("/callback/google-interview-report")
async def google_interview_report_callback(
    code: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
):
    """
    OAuth callback for AI interview HTML reports (@must.company only).

    Register redirect URI: {BACKEND_URL}/auth/callback/google-interview-report
    Or set GOOGLE_OAUTH_INTERVIEW_REPORT_REDIRECT_URI in .env to match Google Cloud exactly.
    """
    if error:
        return HTMLResponse(
            content=f"<html><body><h1>Sign-in cancelled</h1><p>{error}</p></body></html>",
            status_code=400,
        )
    if not code or not state:
        return HTMLResponse(
            content="<html><body><h1>Missing sign-in parameters</h1></body></html>",
            status_code=400,
        )
    return await complete_interview_report_google_callback(code, state)


@router.get("/get-user", response_model=ServiceResult)
async def get_user(current_user: TokenData = Depends(get_current_user)):
    """
    Get current authenticated user's profile.
    - Requires valid JWT token
    - Returns user details with candidate profile if exists
    """
    response = await crud.get_user_by_id(current_user["user_id"])
    return response


@router.post("/refresh-token", response_model=ServiceResult)
async def refresh_token(refresh_token: str):
    """
    Refresh access token using refresh token.
    - Validates refresh token
    - Returns new access token
    """
    return token_manager.refresh_token(refresh_token)


@router.post("/forgot-password", response_model=ServiceResult)
async def forgot_password(email: str):
    """
    Request password reset link.
    - Checks if email exists in system first
    - If exists: sends password reset email with token
    - If not exists: returns Email not found (no email sent)
    """
    user_result = await crud.get_user_by_email(email)
    if user_result.success and user_result.data:
        token = create_password_reset_token({"email": email})
        await send_password_reset_email(email, token)
        return ServiceResult(success=True, message="Password reset email sent")
    return ServiceResult(
        success=False,
        message="Email not found",
        data=None,
        status_code=status.HTTP_404_NOT_FOUND
    )


@router.post("/reset-password")
async def reset_password(token: str, new_password: str):
    """
    Reset password using reset token.
    
    - Validates reset token
    - Updates password in database
    - Redirects to dashboard on success
    """
    payload = verify_password_reset_token(token)
    if not payload:
        return ServiceResult(
            success=False, 
            message="Invalid or expired token", 
            data=None,
            status_code=status.HTTP_401_UNAUTHORIZED
        )
    
    new_password_hash = hash_password(new_password)
    response = await crud.reset_password(payload["email"], new_password_hash)
    
    # Return success response with redirect URL for frontend to handle
    if response.success:
        frontend_url = settings.FRONTEND_URLS[0].rstrip("/")
        redirect_url = f"{frontend_url}/login?reset=success"
        return ServiceResult(
            success=True,
            message="Password reset successful",
            data={"redirect_url": redirect_url},
            status_code=status.HTTP_200_OK
        )

    return response


def _parse_roles_query_param(roles: Optional[str]) -> Optional[List[str]]:
    """
    Single `roles` query: comma-separated list, e.g. `hr,manager,admin`.
    Returns None to mean no filter (all users). Raises 422 for unknown role names.
    """
    if roles is None:
        return None
    s = str(roles).strip()
    if not s:
        return None
    parts = [p.strip().lower() for p in s.split(",") if p.strip()]
    if not parts:
        return None
    out: List[str] = []
    seen = set()
    for p in parts:
        if not is_valid_role(p):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid role '{p}'. Use: admin, hr, manager, candidate (comma-separated).",
            )
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


@router.get("/get-all-users", response_model=ServiceResult)
async def get_all_users(
    roles: Optional[str] = Query(
        None,
        description=(
            "Optional. Comma-separated roles, e.g. `?roles=hr,manager` or `?roles=admin`. "
            "Omit to return all users."
        ),
    ),
    current_user: TokenData = Depends(get_current_user),
):
    """
    Get all users (requires authentication and USERS_VIEW permission).
    - Optional `roles`: one query field, comma-separated (union). Omit for everyone.
    - Excludes sensitive data like passwords
    - Admin, HR, and Manager can access this endpoint
    """
    check_permission(current_user, "users", "view")
    role_values = _parse_roles_query_param(roles)
    response = await crud.get_all_users(roles=role_values)
    return response


@router.post("/send-email-hr-invitation", response_model=ServiceResult)
async def send_email_hr_invitation(
    email: str,
    current_user: TokenData = Depends(require_roles(["hr", "manager", "admin"])),
):
    """
    Send HR invitation email (HR only).
    - add manager and admin
    - Requires authenticated user with HR role
    - Creates invitation token with HR role
    - Sends invitation email to recipient
    """
    token = create_email_verification_token({"email": email, "role": EnumRole.HR})
    await send_hr_invite(email, token)
    return ServiceResult(success=True, message="HR invitation email sent")


@router.get("/admin/get-all-users")
async def admin_get_all_users(
    roles: Optional[str] = Query(
        None,
        description=(
            "Optional. Comma-separated roles, e.g. `?roles=hr,manager` or `?roles=admin`. "
            "Omit to return all users."
        ),
    ),
    current_user: TokenData = Depends(get_current_user),
):
    """
    Admin endpoint to get all users.
    - Requires USERS_VIEW permission
    - Optional `roles`: one query field, comma-separated (union). Omit for everyone.
    - Admin, HR, and Manager can access
    """
    check_permission(current_user, "users", "view")
    role_values = _parse_roles_query_param(roles)
    response = await crud.get_all_users(roles=role_values)
    return response


# ROLE_MAP is now imported from core.constants - Single Source of Truth


@router.post("/admin/create-user", response_model=ServiceResult)
async def admin_create_user(
    create_user_request: CreateUserRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Admin endpoint to create new users.
    
    - Requires USERS_CREATE permission
    - Creates user with specified role
    - Password is hashed before storage
    """
    # Use permission system instead of hardcoded role check
    check_permission(current_user, "users", "create")

    user_exists = await crud.get_user_by_email(create_user_request.email)
    if user_exists.success and user_exists.data:
        return ServiceResult(
            success=False,
            message="User with this email already exists",
            status_code=status.HTTP_400_BAD_REQUEST
        )

    role_str = create_user_request.role.value.lower()
    role_id = get_role_id(role_str)  # Use centralized function

    if role_id is None:
        return ServiceResult(
            success=False,
            message=f"Invalid role: {create_user_request.role.value}",
            status_code=status.HTTP_400_BAD_REQUEST
        )

    user_data = User(
        username=create_user_request.username,
        email=create_user_request.email,
        password=hash_password(create_user_request.password),
        role=role_str,
        role_id=role_id,
        is_active=create_user_request.is_active,
        is_email_verified=False,
        is_profile_complete=create_user_request.is_profile_complete
    )

    result = await crud.create_user(user_data)
    return result




@router.put("/admin/update-user/{user_id}", response_model=ServiceResult)
async def admin_update_user(
    user_id: str,
    update_user_request: UpdateUserRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Admin endpoint to update user details.
    
    - Requires USERS_UPDATE permission
    - Partial updates supported (only provide fields to change)
    """
    # Use permission system instead of hardcoded role check
    check_permission(current_user, "users", "update")
    result = await crud.update_user(user_id, update_user_request)
    return result


@router.delete("/admin/delete-user/{user_id}", response_model=ServiceResult)
async def admin_delete_user(
    user_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Admin endpoint to deactivate a user (soft delete).
    
    - Requires USERS_DELETE permission
    - Sets user's is_active to False instead of permanent deletion
    - User data remains in database but account is disabled
    """
    # Use permission system instead of hardcoded role check
    check_permission(current_user, "users", "delete")
    
    # Soft delete: Set is_active to False instead of hard delete
    deactivate_request = UpdateUserRequest(is_active=False)
    result = await crud.update_user(user_id, deactivate_request)
    
    if result.success:
        return ServiceResult(
            success=True,
            message="You don't have permission to delete users.",
            status_code=status.HTTP_200_OK
        )
    return result


@router.get("/admin/get-user/{user_id}", response_model=ServiceResult)
async def admin_get_user(
    user_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Admin endpoint to get a specific user's details.
    
    - Requires USERS_VIEW permission
    - Returns full user profile including role and status
    """
    # Use permission system instead of hardcoded role check
    check_permission(current_user, "users", "view")
    
    result = await crud.get_user_by_id(user_id)
    if result and result.data:
        user_data = result.data
        result.data = {
            "id": user_data["id"],
            "username": user_data["username"],
            "email": user_data["email"],
            "role": EnumRole(user_data["role"]),
            "is_active": user_data["is_active"],
            "is_email_verified": user_data["is_email_verified"],
            "is_profile_complete": user_data["is_profile_complete"]
        }
    return result




