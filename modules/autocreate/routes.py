"""
Autocreate routes: PDF upload → user + candidate + resume (no outbound email).
"""

from fastapi import APIRouter, Depends, File, UploadFile

from core.schemas import ServiceResult, TokenData
from modules.auth.dependencies import require_roles

from . import crud

router = APIRouter(prefix="/autocreate", tags=["Autocreate"])


@router.post("/from-pdf", response_model=ServiceResult)
async def autocreate_from_pdf(
    file: UploadFile = File(..., description="Resume PDF"),
    current_user: TokenData = Depends(require_roles(["hr", "manager", "admin"])),
):
    """
    Upload a resume PDF. Extracts data, creates a **candidate** user with password `ABC@123`,
    creates the candidate profile, and uploads the resume to storage. Does **not** send email.

    Requires **HR**, **Manager**, or **Admin** (Bearer JWT), same as `POST /auth/send-email-hr-invitation`.
    """
    return await crud.autocreate_from_pdf(file)


@router.post("/user-resume-from-pdf", response_model=ServiceResult)
async def autocreate_user_resume_from_pdf(
    file: UploadFile = File(..., description="Resume PDF"),
    current_user: TokenData = Depends(require_roles(["hr", "manager", "admin"])),
):
    """
    Upload a resume PDF. Extracts data, creates a **candidate** user with password `ABC@123`,
    uploads the file to S3 (same key pattern as `from-pdf` / `upload-resume`), and returns
    extracted data plus resume URLs. Does **not** create a candidate profile—do that in a follow-up step.

    Requires **HR**, **Manager**, or **Admin** (Bearer JWT).
    """
    return await crud.autocreate_user_resume_from_pdf(file)
