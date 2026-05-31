import tempfile
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, UploadFile, File, Form, Depends, Path, Query, HTTPException
from pydantic import EmailStr, TypeAdapter

from core.constants import get_role_id
from core.schemas import ServiceResult
from core.responses import ErrorMessage
from modules.utils.s3_upload import s3_upload_service
from dependencies.logger import Logger
from modules.resume.prompts import EXTRACT_DATA_FROM_RESUME
from modules.ai_automation.extract_data import extract_data
import os
from pathlib import Path as FilePath
from modules.resume.crud import compare_resume_with_jd
from modules.resume.schema import CompareResumeWithJobDescription, UpdateResumeMetaRequest
from modules.auth.dependencies import get_current_user, check_permission
from modules.auth import crud as auth_crud
from modules.auth.schemas.models import User
from modules.autocreate.crud import AUTOCREATE_PASSWORD
from modules.candidate import crud as candidate_crud
from modules.candidate.crud import get_resume_extracted_data, update_resume_metadata
from modules.utils.password import hash_password

logger = Logger(name="Resume", level="INFO")


router = APIRouter(prefix='/resume', tags=['Resume'])
resumes_router = APIRouter(prefix='/resumes', tags=['Resumes'])



MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB
MAX_RESUMES_PER_CANDIDATE = 5
_MAX_USER_EMAIL_LEN = 50


def _resolve_resume_target_user_id(current_user: dict, requested_user_id: Optional[str]) -> str:
    """Default upload/delete target: self, unless actor has candidates update (all)."""
    actor_id = current_user.get("user_id")
    if not actor_id:
        raise HTTPException(status_code=400, detail="User ID is required")
    if not requested_user_id or str(requested_user_id).strip() == str(actor_id):
        return str(actor_id)
    scope = check_permission(current_user, "candidates", "update")
    if scope != "all":
        raise HTTPException(
            status_code=403,
            detail="You can only upload or delete resumes for your own account.",
        )
    return str(requested_user_id).strip()


@router.post("/upload-resume")
async def upload_resume(
    file: UploadFile = File(...),
    new_user: bool = Query(
        False,
        alias="new-user",
        description=(
            "When true, resolves target user by `email`: creates user if missing (needs `username`), "
            "reuses user_id if user exists without a candidate profile, or errors if candidate exists. "
            "Requires candidates update (all) permission. Query `user_id` is ignored."
        ),
    ),
    email: Optional[str] = Form(None),
    username: Optional[str] = Form(None),
    current_user: dict = Depends(get_current_user),
    user_id: Optional[str] = Query(
        None,
        description="Defaults to the authenticated user. HR (candidates update all) may pass another user's id.",
    ),
):
    if new_user:
        scope = check_permission(current_user, "candidates", "update")
        if scope != "all":
            raise HTTPException(
                status_code=403,
                detail="Creating a user with upload-resume requires candidates update (all) permission.",
            )
        if not email or not str(email).strip():
            return ServiceResult(
                status_code=400,
                success=False,
                message="email is required when new-user=true",
            )
        else:
            try:
                email_str = str(
                    TypeAdapter(EmailStr).validate_python(str(email).strip())
                )
            except Exception:
                return ServiceResult(
                    status_code=400,
                    success=False,
                    message="Invalid email address",
                )
            if len(email_str) > _MAX_USER_EMAIL_LEN:
                return ServiceResult(
                    status_code=400,
                    success=False,
                    message=(
                        f"Email must be at most {_MAX_USER_EMAIL_LEN} characters "
                        "(database limit)."
                    ),
                )

            existing_user = await auth_crud.get_user_by_email(email_str)
            if existing_user.success and existing_user.data:
                uid = str(existing_user.data["id"])
                cand = await candidate_crud.get_candidate_by_user_id(uid)
                if cand.success and cand.data:
                    return ServiceResult(
                        status_code=400,
                        success=False,
                        message="Candidate already exist",
                    )
                target_user_id = uid
            else:
                if not username or not str(username).strip():
                    return ServiceResult(
                        status_code=400,
                        success=False,
                        message="username is required when creating a new user",
                    )
                username_str = str(username).strip()
                if len(username_str) < 2 or len(username_str) > 50:
                    return ServiceResult(
                        status_code=400,
                        success=False,
                        message="username must be between 2 and 50 characters",
                    )
                uname_check = await auth_crud.get_user_by_username(username_str)
                if uname_check.success and uname_check.data:
                    return ServiceResult(
                        status_code=400,
                        success=False,
                        message="Username is already taken",
                    )
                role_id = get_role_id("candidate")
                if role_id is None:
                    return ServiceResult(
                        status_code=500,
                        success=False,
                        message="Invalid role configuration for candidate.",
                    )
                user = User(
                    username=username_str,
                    email=email_str,
                    password=hash_password(AUTOCREATE_PASSWORD),
                    role="candidate",
                    role_id=role_id,
                    is_active=True,
                    is_profile_complete=False,
                )
                created = await auth_crud.create_user(user)
                if not created.success:
                    return ServiceResult(
                        status_code=getattr(created, "status_code", 400) or 400,
                        success=False,
                        message=created.message or "Failed to create user.",
                    )
                row = await auth_crud.get_user_by_email(email_str)
                if not (row.success and row.data):
                    return ServiceResult(
                        status_code=500,
                        success=False,
                        message="User was created but could not be loaded.",
                    )
                target_user_id = str(row.data["id"])
    else:
        target_user_id = _resolve_resume_target_user_id(current_user, user_id)
    current_count = await s3_upload_service.count_resumes(target_user_id)
    if current_count >= MAX_RESUMES_PER_CANDIDATE:
        return ServiceResult(
            status_code=400,
            success=False,
            message=ErrorMessage.RESUME_UPLOAD_LIMIT_REACHED,
        )
    file_data = await file.read()
    if len(file_data) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail=ErrorMessage.FILE_TOO_LARGE)
    file.file.seek(0)

    data = await extract_data(file_data, EXTRACT_DATA_FROM_RESUME)
    if not data or not isinstance(data, dict):
        logger.warning("Resume extraction failed", user_id=target_user_id)
        return ServiceResult(status_code=400, success=False, message="Failed to extract resume data")
    
    url = await s3_upload_service.upload_resume(file, target_user_id)
    if not url:
        logger.error("Resume upload failed", user_id=target_user_id)
        return ServiceResult(status_code=500, success=False, message="Failed to upload Resume")
    
    # both data and URL exist
    data["resume_url"] = url

    if new_user:
        data["user_id"] = target_user_id

    return ServiceResult(success=True, message="Resume uploaded successfully", data=data)


@router.delete("/delete-resume")
async def delete_resume(
    current_user: dict = Depends(get_current_user),
    user_id: Optional[str] = Query(
        None,
        description="Defaults to the authenticated user. HR (candidates update all) may pass another user's id.",
    ),
):
    target_user_id = _resolve_resume_target_user_id(current_user, user_id)
    is_deleted = await s3_upload_service.delete_resume(target_user_id)
    if is_deleted:
        return ServiceResult(success=True, message="Resume deleted successfully")
    else:
        return ServiceResult(status_code=400,success=False, message="Failed to delete resume")



@router.post("/compare-resume-with-job-description")
async def compare_resume_with_job_description(compare_resume_with_job_description: CompareResumeWithJobDescription):
    comparison_result = await compare_resume_with_jd(compare_resume_with_job_description.resume_url, compare_resume_with_job_description.job_id)
    if not comparison_result.success:
        return ServiceResult(status_code=400,success=False, message=comparison_result.message)

    return ServiceResult(success=True, message="Resume compared with job description successfully", data=comparison_result.data)


@resumes_router.get("/{resume_id}/extracted-data", response_model=ServiceResult)
async def get_extracted_data(
    resume_id: str = Path(..., description="Resume UUID"),
    current_user: dict = Depends(get_current_user)
):
    """
    Retrieve extracted data for a specific resume.
    
    Returns structured data including:
    - name (first_name, last_name)
    - skills
    - experience (years_experience, current_position)
    - education (last_education)
    - contact info (email, phone, address)
    - summary
    - linkedin_url
    - stack
    
    Access Control:
    - Candidate: Can only access their own resumes
    - HR/Admin/Manager (candidates_view_all): Can access any resume
    """
    try:
        UUID(resume_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid resume_id format. Must be a valid UUID.")
    
    result = await get_resume_extracted_data(resume_id)
    
    if not result.success:
        if result.status_code == 404:
            raise HTTPException(status_code=404, detail=result.message)
        raise HTTPException(status_code=result.status_code or 500, detail=result.message)
    
    user_id = current_user.get("user_id")
    permissions = current_user.get("permissions", [])
    resume_owner_id = result.data.get("user_id")
    
    if "candidates_view_all" not in permissions:
        if str(resume_owner_id) != str(user_id):
            raise HTTPException(status_code=403, detail="You can only access your own resumes.")
    
    return result


@resumes_router.patch("/{resume_id}", response_model=ServiceResult)
async def patch_resume_metadata(
    resume_id: str = Path(..., description="Resume UUID"),
    payload: UpdateResumeMetaRequest = ...,
    current_user: dict = Depends(get_current_user),
):
    """
    Update resume name and/or target job title.

    Access Control:
    - Candidate: Can only update their own resumes
    - HR/Admin/Manager (candidates_view_all): Can update any resume
    """
    try:
        UUID(resume_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid resume_id format. Must be a valid UUID.")

    permissions = current_user.get("permissions", [])
    can_view_all = "candidates_view_all" in permissions
    user_id = current_user.get("user_id")

    if not user_id:
        raise HTTPException(status_code=400, detail="User ID is required")

    result = await update_resume_metadata(
        resume_id=resume_id,
        user_id=str(user_id),
        name=payload.name,
        target_job_title=payload.target_job_title,
        can_view_all=can_view_all,
    )

    if not result.success:
        raise HTTPException(status_code=result.status_code or 400, detail=result.message)

    return result
