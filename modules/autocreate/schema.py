from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class AutocreateFromPdfResponseData(BaseModel):
    """Payload returned in ServiceResult.data on success."""

    user_id: str
    candidate_id: str
    email: str
    username: str
    resume_id: str
    resume_url: Optional[str] = None
    resume_secure_url: Optional[str] = Field(
        default=None,
        description=(
            "Open in a browser: redirects to Google sign-in, then @must.company Gmail opens the PDF. "
            "Or call GET with Authorization: Bearer <app token> for API clients."
        ),
    )
    extracted_preview: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Subset of extracted fields for debugging (no password).",
    )


class AutocreateUserResumeResponseData(BaseModel):
    """POST /autocreate/user-resume-from-pdf — user + S3 only (no candidate row)."""

    user_id: str
    email: str
    username: str
    id: str = Field(description="Resume UUID; same role as upload-resume response `id`.")
    resume_url: Optional[str] = None
    share_resume_url: Optional[str] = None
    is_primary: bool = True
    name: str = "resume.pdf"
    target_job_title: Optional[str] = None
    extracted_data: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Full AI extraction payload (same source as upload-resume stores in DB).",
    )
