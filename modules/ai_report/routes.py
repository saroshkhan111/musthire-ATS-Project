"""Routes for AI interview assessment reports (HTML / PDF)."""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.config import settings
from core.responses import ErrorMessage, NotFoundError, ValidationError
from core.schemas import ServiceResult
from core.security import verify_token
from modules.auth.dependencies import get_current_user
from modules.auth.resume_view_browser import (
    RESUME_VIEW_COOKIE_NAME,
    is_must_company_email,
    verify_viewer_cookie_token,
)

from .crud import load_interview_report_data, verify_interview_for_application
from .html import build_interview_report_html
from .oauth import build_google_interview_report_authorize_url, interview_report_redirect_uri
from .pdf import build_interview_report_pdf

router = APIRouter(prefix="/ai-report", tags=["ai_report"])

_optional_bearer = HTTPBearer(auto_error=False)


def public_report_url(application_id: str, interview_id: str) -> str:
    base = (settings.BACKEND_URL or "http://localhost:8000").rstrip("/")
    return f"{base}/ai-report/report/{application_id}/{interview_id}"


def _viewer_authorized(request: Request, credentials: Optional[HTTPAuthorizationCredentials]) -> bool:
    if credentials and credentials.credentials:
        try:
            td = verify_token(credentials.credentials)
            if is_must_company_email(getattr(td, "email", None) or ""):
                return True
        except HTTPException:
            pass
    raw_cookie = request.cookies.get(RESUME_VIEW_COOKIE_NAME)
    if raw_cookie:
        email = verify_viewer_cookie_token(raw_cookie)
        if email and is_must_company_email(email):
            return True
    return False


async def _render_html(application_id: str, interview_id: str) -> HTMLResponse:
    if not await verify_interview_for_application(application_id, interview_id):
        raise NotFoundError(ErrorMessage.INTERVIEW_NOT_FOUND)
    scores_data, context = await load_interview_report_data(application_id, interview_id)
    html = build_interview_report_html(
        application_id=application_id,
        interview_id=interview_id,
        scores=scores_data,
        candidate_name=context.get("candidate_name"),
        job_title=context.get("job_title"),
        pdf_download_href="?format=pdf",
    )
    return HTMLResponse(
        content=html,
        media_type="text/html; charset=utf-8",
        headers={
            "Cache-Control": "private, no-store, no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


async def _render_pdf(application_id: str, interview_id: str) -> Response:
    if not await verify_interview_for_application(application_id, interview_id):
        raise NotFoundError(ErrorMessage.INTERVIEW_NOT_FOUND)
    scores_data, context = await load_interview_report_data(application_id, interview_id)
    pdf_bytes = build_interview_report_pdf(
        application_id=application_id,
        interview_id=interview_id,
        scores=scores_data,
        candidate_name=context.get("candidate_name"),
        job_title=context.get("job_title"),
    )
    filename = f"interview-report-{application_id[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Type": "application/pdf",
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/link", response_model=ServiceResult)
async def generate_report_link(
    application_id: str,
    interview_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Shareable report URL (@must.company Google sign-in required in browser)."""
    app_id = str(application_id).strip()
    int_id = str(interview_id).strip()
    try:
        UUID(app_id)
        UUID(int_id)
    except (ValueError, AttributeError):
        raise ValidationError("Invalid application_id or interview_id")

    if not await verify_interview_for_application(app_id, int_id):
        raise NotFoundError(ErrorMessage.INTERVIEW_NOT_FOUND)

    return ServiceResult(
        success=True,
        message="Interview report link generated",
        data={"url": public_report_url(app_id, int_id)},
    )


@router.get("/report/{application_id}/{interview_id}")
async def get_interview_report(
    request: Request,
    application_id: UUID,
    interview_id: UUID,
    format: str = Query("html", pattern="^(html|pdf)$"),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
):
    """
    Interview assessment report (not stored on disk).

    Browser: Google OAuth → `/auth/callback/google-interview-report` → HTML.
    Append `?format=pdf` to download PDF.
    """
    app_id = str(application_id)
    int_id = str(interview_id)

    if not _viewer_authorized(request, credentials):
        oauth_next = str(request.url).split("?", 1)[0]
        if format == "pdf":
            oauth_next = f"{oauth_next}?format=pdf"
        gurl = build_google_interview_report_authorize_url(oauth_next)
        if not gurl:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Google OAuth is not configured. Register in Google Cloud: "
                    f"{interview_report_redirect_uri()}"
                ),
            )
        return RedirectResponse(url=gurl, status_code=302)

    if format == "pdf":
        return await _render_pdf(app_id, int_id)
    return await _render_html(app_id, int_id)
