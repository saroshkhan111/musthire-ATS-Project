"""Google OAuth for AI interview HTML reports (separate redirect URI from resume-secure)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

from fastapi.responses import HTMLResponse, RedirectResponse
from jose import JWTError, jwt

from core.config import settings
from dependencies.logger import Logger
from modules.auth.dependencies import exchange_google_authorization_code
from modules.auth.resume_view_browser import (
    GOOGLE_AUTH_URL,
    RESUME_VIEW_COOKIE_NAME,
    create_viewer_cookie_token,
    is_must_company_email,
    resolve_google_email_after_code_exchange,
)

_logger = Logger(name="InterviewReportOAuth", level="INFO")

INTERVIEW_REPORT_STATE_PURPOSE = "interview_report_oauth"
INTERVIEW_REPORT_CALLBACK_PATH = "/auth/callback/google-interview-report"


def interview_report_redirect_uri() -> str:
    """
    Register this exact URI in Google Cloud → OAuth client → Authorized redirect URIs.
    """
    raw = (getattr(settings, "GOOGLE_OAUTH_INTERVIEW_REPORT_REDIRECT_URI", None) or "").strip()
    if raw:
        return raw.rstrip("/")
    return f"{settings.BACKEND_URL.rstrip('/')}{INTERVIEW_REPORT_CALLBACK_PATH}"


def _allowed_next_url_bases() -> list[str]:
    bases = [settings.BACKEND_URL.rstrip("/")]
    if settings.LOCAL:
        bases.extend(["http://localhost:8000", "http://127.0.0.1:8000"])
    return list(dict.fromkeys(bases))


def is_safe_interview_report_next_url(next_url: str) -> bool:
    n = (next_url or "").strip()
    if not n.startswith(("http://", "https://")):
        return False
    suffix = "/ai-report/report/"
    for base in _allowed_next_url_bases():
        if n.startswith(base + suffix):
            return True
    return False


def create_interview_report_oauth_state(next_url: str) -> str:
    if not is_safe_interview_report_next_url(next_url):
        raise ValueError("Invalid next URL for interview report OAuth state")
    expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    payload = {
        "next": next_url,
        "purpose": INTERVIEW_REPORT_STATE_PURPOSE,
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def verify_interview_report_oauth_state(token: str) -> str:
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    if payload.get("purpose") != INTERVIEW_REPORT_STATE_PURPOSE:
        raise JWTError("Invalid OAuth state purpose")
    nxt = payload.get("next")
    if not nxt or not isinstance(nxt, str):
        raise JWTError("Missing next in state")
    if not is_safe_interview_report_next_url(nxt):
        raise JWTError("Unsafe next URL")
    return nxt


def build_google_interview_report_authorize_url(next_url: str) -> Optional[str]:
    client_id = (getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", None) or "").strip()
    if not client_id:
        return None
    try:
        state = create_interview_report_oauth_state(next_url)
    except ValueError:
        return None
    redirect_uri = interview_report_redirect_uri()
    params: dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
        "access_type": "online",
    }
    hd = (getattr(settings, "GOOGLE_OAUTH_HOSTED_DOMAIN", None) or "").strip()
    if hd:
        params["hd"] = hd
    _logger.info(
        f"Google interview report OAuth redirect_uri={redirect_uri} (add this URI in Google Cloud)"
    )
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def complete_interview_report_google_callback(
    code: str,
    state: str,
) -> RedirectResponse | HTMLResponse:
    try:
        next_url = verify_interview_report_oauth_state(state)
    except JWTError:
        return HTMLResponse(
            content="<html><body><h1>Invalid or expired sign-in state</h1></body></html>",
            status_code=400,
        )

    redirect_uri = interview_report_redirect_uri()
    token_data = await exchange_google_authorization_code(code, redirect_uri)
    if not token_data:
        return HTMLResponse(
            content=(
                "<html><body><h1>Could not complete Google sign-in</h1>"
                "<p>Token exchange failed. Check redirect URI matches Google Cloud.</p></body></html>"
            ),
            status_code=400,
        )

    client_id = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "") or ""
    email = await resolve_google_email_after_code_exchange(token_data, client_id=client_id)
    if not email:
        return HTMLResponse(
            content="<html><body><h1>Could not read your email from Google</h1></body></html>",
            status_code=400,
        )

    if not is_must_company_email(email):
        return HTMLResponse(
            content=(
                "<html><body><h1>Access denied</h1>"
                "<p>Only an allowed @must.company Google account can view this report.</p></body></html>"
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
