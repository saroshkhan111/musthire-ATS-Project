"""
Browser-friendly resume viewing: Google OAuth + cookie after @must.company email check.
Also used to validate redirect targets and optional Bearer + cookie auth on resume-secure.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

from jose import JWTError, jwt

from core.config import settings
from dependencies.logger import Logger

_logger = Logger(name="ResumeViewOAuth", level="INFO")

RESUME_VIEW_COOKIE_NAME = "resume_viewer"
RESUME_VIEW_STATE_PURPOSE = "resume_view_oauth"
RESUME_VIEW_VIEWER_TYP = "resume_viewer"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


async def fetch_google_userinfo_email(access_token: str) -> Optional[str]:
    """
    Resolve email via OAuth2 userinfo (same as Google Workspace / backend-only SSO docs).
    Requires access_token from the authorization code exchange with email/userinfo scope.
    """
    if not (access_token or "").strip():
        return None
    try:
        import httpx

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token.strip()}"},
                timeout=15.0,
            )
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return None
    email = data.get("email")
    if not email:
        return None
    return str(email).strip().lower()


def resume_view_redirect_uri() -> str:
    """
    Must match Google Cloud Console → OAuth client → Authorized redirect URIs exactly
    (scheme, host, port, path — no trailing slash).
    """
    raw = (getattr(settings, "GOOGLE_OAUTH_RESUME_VIEW_REDIRECT_URI", None) or "").strip()
    if raw:
        uri = raw.rstrip("/")
    else:
        uri = f"{settings.BACKEND_URL.rstrip('/')}/auth/callback/google-resume-view"
    return uri


def allowed_resume_next_url_prefixes() -> list[str]:
    bases = [settings.BACKEND_URL.rstrip("/")]
    if settings.LOCAL:
        bases.append("http://localhost:8000")
        bases.append("http://127.0.0.1:8000")
    return list(dict.fromkeys(bases))  # dedupe, preserve order


def is_safe_resume_next_url(next_url: str) -> bool:
    """Only allow redirects back to trusted viewer paths (open-redirect protection)."""
    n = (next_url or "").strip()
    if not n.startswith(("http://", "https://")):
        return False
    safe_suffixes = ("/candidates/resume-secure/",)
    for base in allowed_resume_next_url_prefixes():
        for suffix in safe_suffixes:
            if n.startswith(base + suffix):
                return True
    return False


def is_must_company_email(email: str) -> bool:
    domain = (
        (getattr(settings, "RESUME_SECURE_ALLOWED_EMAIL_DOMAIN", None) or "must.company")
        .strip()
        .lower()
        .lstrip("@")
    )
    e = (email or "").strip().lower()
    return bool(e) and e.endswith(f"@{domain}")


def create_resume_oauth_state(next_url: str) -> str:
    if not is_safe_resume_next_url(next_url):
        raise ValueError("Invalid next URL for resume view OAuth state")
    expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    payload = {
        "next": next_url,
        "purpose": RESUME_VIEW_STATE_PURPOSE,
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def verify_resume_oauth_state(token: str) -> str:
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    if payload.get("purpose") != RESUME_VIEW_STATE_PURPOSE:
        raise JWTError("Invalid OAuth state purpose")
    nxt = payload.get("next")
    if not nxt or not isinstance(nxt, str):
        raise JWTError("Missing next in state")
    if not is_safe_resume_next_url(nxt):
        raise JWTError("Unsafe next URL")
    return nxt


def create_viewer_cookie_token(email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=8)
    payload = {
        "sub": (email or "").strip().lower(),
        "typ": RESUME_VIEW_VIEWER_TYP,
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def verify_viewer_cookie_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None
    if payload.get("typ") != RESUME_VIEW_VIEWER_TYP:
        return None
    sub = payload.get("sub")
    return str(sub).strip().lower() if sub else None


async def resolve_google_email_after_code_exchange(
    token_data: Optional[dict],
    *,
    client_id: str,
) -> Optional[str]:
    """
    Backend-only SSO (Google Workspace): after POST /token, obtain email from
    verified OpenID id_token when present, else GET /oauth2/v2/userinfo with access_token.
    """
    if not token_data:
        return None
    cid = (client_id or "").strip()
    id_tok = token_data.get("id_token")
    if id_tok and cid:
        try:
            from modules.auth.utils.google_token import verify_google_id_token

            payload = verify_google_id_token(id_tok, cid)
            em = (payload.get("email") or "").strip().lower()
            if em:
                return em
        except Exception:
            pass
    return await fetch_google_userinfo_email(token_data.get("access_token") or "")


def build_google_resume_view_authorize_url(next_url: str) -> Optional[str]:
    """
    Full URL to send the browser to Google OAuth. Returns None if OAuth client id is missing.
    """
    client_id = (getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", None) or "").strip()
    if not client_id:
        return None
    try:
        state = create_resume_oauth_state(next_url)
    except ValueError:
        return None
    params: dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": resume_view_redirect_uri(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
        "access_type": "online",
    }
    hd = (getattr(settings, "GOOGLE_OAUTH_HOSTED_DOMAIN", None) or "").strip()
    if hd:
        params["hd"] = hd
    redirect_uri = params["redirect_uri"]
    _logger.info(
        f"Google resume-view OAuth redirect_uri={redirect_uri} (register in Google Cloud)"
    )
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
