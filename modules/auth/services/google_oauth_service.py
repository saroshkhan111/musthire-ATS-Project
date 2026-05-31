"""
Google OAuth 2.0 authentication service.
Verifies Google ID token, gets or creates user, and issues app JWT/session tokens.
"""
import secrets

from fastapi import status

from core.schemas import ServiceResult
from core.config import settings
from core.constants import get_role_id
from dependencies.logger import Logger
from dependencies.token_manager import token_manager
from modules.auth.utils.google_token import verify_google_id_token, GoogleOAuthError
from modules.utils.password import hash_password
from .. import crud
from ..schemas.models import User

logger = Logger(name="GoogleOAuthService", level="INFO")


def _extract_username(email: str, name: str) -> str:
    """Build a safe, unique-ish base username from name or email."""
    display = (name or "").strip() or email
    base = (display.split()[0] if display else email.split("@")[0])[:50]
    base = "".join(c for c in base if c.isalnum() or c in "._-") or "user"
    if len(base) < 2:
        base = email.split("@")[0][:50] or "user"
    return base


async def authenticate_with_google(id_token: str) -> ServiceResult:
    """
    Verify Google ID token, get or create user, and return app tokens.

    1. Verifies token (valid, audience = CLIENT_ID, not expired).
    2. Extracts email, name, and Google user ID (sub).
    3. Finds existing user by email or creates a new candidate user.
    4. Returns access_token, refresh_token, token_type, and user.

    Returns:
        ServiceResult with success=True and data containing access_token, refresh_token, token_type, user.
        On failure, ServiceResult with success=False and appropriate status_code and message.
    """
    client_id = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", None) or ""
    try:
        payload = verify_google_id_token(id_token, client_id)
    except GoogleOAuthError as e:
        return ServiceResult(
            success=False,
            message=e.message,
            data=None,
            status_code=e.status_code,
        )

    email = payload.get("email")
    name = (payload.get("name") or "").strip()
    google_user_id = payload.get("sub")  # Google's unique user ID

    base_username = _extract_username(email, name or email)
    user_result = await crud.get_user_by_email(email)

    if user_result.success and user_result.data:
        user_row = user_result.data
        if not user_row.get("is_active", False):
            return ServiceResult(
                success=False,
                message="User account is deactivated",
                data=None,
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        user_data = {
            "id": user_row["id"],
            "username": user_row["username"],
            "email": user_row["email"],
            "role": user_row["role"],
            "is_active": user_row["is_active"],
            "is_email_verified": user_row.get("is_email_verified", False),
            "is_profile_complete": user_row.get("is_profile_complete", False),
            "permissions": user_row.get("permissions") or [],
        }
    else:
        role_str = "candidate"
        role_id = get_role_id(role_str)
        if role_id is None:
            return ServiceResult(
                success=False,
                message="Invalid role configuration",
                data=None,
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        placeholder_password = hash_password(secrets.token_urlsafe(32))
        username = base_username
        for _ in range(5):
            existing = await crud.get_user_by_username(username)
            if not (existing.success and existing.data):
                break
            username = f"{base_username}_{secrets.token_hex(2)}"[:50]

        new_user = User(
            username=username,
            email=email,
            password=placeholder_password,
            role=role_str,
            role_id=role_id,
            is_active=True,
            is_profile_complete=False,
        )
        create_result = await crud.create_user(new_user)
        if not create_result.success:
            return ServiceResult(
                success=False,
                message=create_result.message or "User creation failed",
                data=None,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        user_result = await crud.get_user_by_email(email)
        if not (user_result.success and user_result.data):
            return ServiceResult(
                success=False,
                message="User created but failed to load",
                data=None,
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        user_row = user_result.data
        user_data = {
            "id": user_row["id"],
            "username": user_row["username"],
            "email": user_row["email"],
            "role": user_row["role"],
            "is_active": user_row["is_active"],
            "is_email_verified": True,
            "is_profile_complete": user_row.get("is_profile_complete", False),
            "permissions": user_row.get("permissions") or [],
        }
        logger.info(f"New user signed up with Google: email={email}, google_sub={google_user_id}")

    # token_manager automatically strips permissions from the payload
    access_token = token_manager.create_access_token(data=user_data)
    refresh_token = token_manager.create_refresh_token(data=user_data)
    return ServiceResult(
        success=True,
        message="Login successful",
        data={
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": user_data,
        },
    )


# Singleton-style usage: google_oauth_service.authenticate_with_google(id_token)
class _GoogleOAuthService:
    authenticate_with_google = staticmethod(authenticate_with_google)


google_oauth_service = _GoogleOAuthService()
