"""
Google OAuth2 ID token verification utility.
Uses google-auth to verify tokens and enforce audience + expiry.
"""
from dependencies.logger import Logger

logger = Logger(name="GoogleToken", level="INFO")


# -----------------------------------------------------------------------------
# Exceptions (for distinct error handling in routes)
# -----------------------------------------------------------------------------

class GoogleOAuthError(Exception):
    """Base for Google OAuth verification errors."""

    def __init__(self, message: str, status_code: int = 401):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class GoogleOAuthNotConfiguredError(GoogleOAuthError):
    """Google OAuth client ID is not configured (server misconfiguration)."""
    def __init__(self, message: str = "Google OAuth is not configured"):
        super().__init__(message, status_code=503)


class GoogleTokenInvalidError(GoogleOAuthError):
    """Token is invalid (malformed, bad signature, or wrong audience)."""
    def __init__(self, message: str = "Invalid Google token"):
        super().__init__(message, status_code=401)


class GoogleTokenExpiredError(GoogleOAuthError):
    """Token has expired."""
    def __init__(self, message: str = "Google token has expired"):
        super().__init__(message, status_code=401)


class GoogleTokenMissingEmailError(GoogleOAuthError):
    """Token is valid but does not contain email (required for our app)."""
    def __init__(self, message: str = "Google token does not contain email"):
        super().__init__(message, status_code=401)


def verify_google_id_token(id_token: str, client_id: str) -> dict:
    """
    Verify Google OAuth2 id_token using google-auth.

    - Validates signature and structure.
    - Ensures audience matches client_id.
    - Ensures token is not expired.

    Returns:
        Decoded payload with at least: sub, email, name (optional), email_verified, etc.

    Raises:
        GoogleOAuthNotConfiguredError: If client_id is empty.
        GoogleTokenInvalidError: If token is invalid or audience mismatch.
        GoogleTokenExpiredError: If token is expired.
        GoogleTokenMissingEmailError: If payload has no email.
    """
    if not (client_id or "").strip():
        raise GoogleOAuthNotConfiguredError("Google OAuth client ID is not configured")

    try:
        from google.oauth2 import id_token as google_id_token
        from google.auth.transport import requests as google_requests
    except ImportError as e:
        logger.error("google-auth not installed: %s", e)
        raise GoogleOAuthNotConfiguredError("Google OAuth support is not available")

    try:
        payload = google_id_token.verify_oauth2_token(
            id_token,
            google_requests.Request(),
            client_id,
        )
    except ValueError as e:
        err_msg = str(e).lower()
        if "expired" in err_msg or "exp" in err_msg:
            logger.warning("Google token expired: %s", e)
            raise GoogleTokenExpiredError("Google token has expired")
        logger.warning("Invalid Google token: %s", e)
        raise GoogleTokenInvalidError("Invalid or malformed Google token")
    except Exception as e:
        logger.warning("Google token verification failed: %s", e)
        raise GoogleTokenInvalidError("Invalid or malformed Google token")

    if not payload:
        raise GoogleTokenInvalidError("Invalid Google token")

    if not payload.get("email"):
        logger.warning("Google id_token payload missing email")
        raise GoogleTokenMissingEmailError("Google token does not contain email")

    return payload
