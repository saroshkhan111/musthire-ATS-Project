"""
Job Routes
Handles job posting management, search, and AI-powered features.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from typing import Optional

from modules.auth.dependencies import get_current_user,check_permission
from core.config import settings
from core.responses import AuthorizationError, ValidationError, NotFoundError, ErrorMessage
from modules.jobs.crud import (
    create_job,
    get_job,
    get_jobs,
    update_job,
    delete_job,
    get_jobs_by_status,
    update_job_status,
    search_jobs,
    generate_ai_jd,
    get_ai_interview_questions,
    update_ai_interview_questions,
)

# Keep imports from one place to avoid duplication
from .schemas import (
    CreateJobRequest,
    UpdateJobRequest,
    JobStatus,
    JobType,
    FreeTextJDRequest,   # used by /ai-generate
    UpdateAiInterviewQuestionsRequest,
    )
from core.schemas import ServiceResult
from typing import List
import random
router = APIRouter(prefix="/jobs", tags=["jobs"])


# ==============test=============================


from fastapi.responses import RedirectResponse

@router.post("/", status_code=201)
async def create_job_endpoint(
    job_request: CreateJobRequest,
    current_user: dict = Depends(get_current_user)
):
    """Create a new job and redirect on success."""

    # Check permission dynamically
    access_scope = check_permission(current_user, "jobs", "create")
    if not access_scope:
        raise AuthorizationError(ErrorMessage.ROLE_NOT_ALLOWED)

    user_id: str = current_user.get("user_id") or ""
    result = await create_job(job_request, user_id=user_id)

    if not result.success:
        error_var = result.message if result.message else ErrorMessage.INVALID_INPUT
        raise ValidationError(error_var)

    # Redirect to the admin jobs page dynamically
    frontend_url = settings.FRONTEND_URLS[0].rstrip("/")
    redirect_url = f"{frontend_url}/admin/jobs"
    return {
    "success": True,
    "message": "Job created successfully",
    "redirect": "/admin/jobs"
}


from .crud import get_active_job_titles

@router.get("/active-titles") 
async def active_job_titles(): 
    """ Get all active job titles. """ 
    result = await get_active_job_titles() 
    return { 
        "success": result.success, 
        "message": result.message, 
        "data": result.data 
        }

@router.get("/get-jobs", response_model=dict)
async def get_jobs_endpoint(
    page: int = 1,
    page_size: Optional[int] = None,
    search: Optional[str] = None,
    job_type: Optional[JobType] = None,
    job_status: Optional[JobStatus] = None,
    is_featured: Optional[bool] = None
):
    res = await get_jobs(
        page=page,
        page_size=page_size,
        search=search,
        job_type=job_type,
        job_status=job_status,
        is_featured=is_featured
    )

    if not res["success"]:
        raise HTTPException(
            status_code=400,
            detail=ErrorMessage.INVALID_INPUT
        )

    # No pagination → return all data
    if page_size is None:
        return {
            "success": True,
            "message": res["message"],
            "data": res["data"],
            "pagination": None
        }

    total_count = res.get("total_count", 0)
    total_pages = (total_count + page_size - 1) // page_size

    return {
        "success": True,
        "message": res["message"],
        "data": res["data"],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_count": total_count,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1,
        }
    }


@router.get("/search", response_model=dict)
async def search_jobs_endpoint(
    query: str, 
    skip: int = 0, 
    limit: int = 100
):
    """
    Search jobs by title, description, or department.
    
    - Full-text search across multiple fields
    - Returns matching jobs with relevance scoring
    """
    result = await search_jobs(query, skip, limit)
    if not result.success:
        raise ValidationError(ErrorMessage.INVALID_INPUT)
    return {"success": True, "message": result.message, "data": result.data}


# @router.get("/status/{job_status}", response_model=dict)
# async def get_jobs_by_status_endpoint(job_status: JobStatus):
#     """
#     Get all jobs with a specific status.
    
#     - Filter by: active, draft, closed, paused
#     """
#     result = await get_jobs_by_status(job_status.value)
#     if not result.success:
#         raise ValidationError(ErrorMessage.INVALID_INPUT)
#     return {"success": True, "message": result.message, "data": result.data}


@router.get("/{job_id}", response_model=dict)
async def get_job_endpoint(job_id: str):
    """
    Get detailed job information by ID.
    
    - Includes full job description, requirements, and metadata
    """
    result = await get_job(job_id)
    if not result.success:
        raise NotFoundError(ErrorMessage.JOB_NOT_FOUND)
    return {"success": True, "message": result.message, "data": result.data}


@router.get("/{job_id}/ai-interview-questions", response_model=ServiceResult)
async def get_ai_interview_questions_endpoint(
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Get AI-generated interview questions pool for a job.
    
    - Only HR/Admin/Manager can access this endpoint
    - Returns full question pool for the job
    - Candidates are not allowed to prevent cheating
    """
    permissions = current_user.get("permissions", [])
    
    # Only HR/Admin/Manager can view the full questions pool
    # Candidates should not have access to prevent cheating
    if "jobs_view_all" not in permissions and "interviews_view_all" not in permissions:
        raise HTTPException(
            status_code=403,
            detail=ErrorMessage.AI_INTERVIEW_QUESTIONS_ACCESS_DENIED
        )
    
    result = await get_ai_interview_questions(job_id)
    if not result.success:
        raise NotFoundError(ErrorMessage.RESOURCE_NOT_FOUND)
    return ServiceResult(success=True, message=result.message, data=result.data)


# =============================================================================
# UPDATE OPERATIONS
# =============================================================================

@router.put("/{job_id}", response_model=ServiceResult)
async def update_job_endpoint(
    job_id: str,
    job_request: UpdateJobRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Update an existing job posting.
    
    - Requires 'jobs:update' permission
    - Partial updates supported
    """
    access_scope = check_permission(current_user, "jobs", "update")
    if not access_scope:
        raise AuthorizationError(ErrorMessage.ROLE_NOT_ALLOWED)

    user_id: str = current_user.get("user_id") or ""
    result = await update_job(job_id, job_request, user_id=user_id)

    if not result.success:
        raise ValidationError(ErrorMessage.INVALID_INPUT)

    return ServiceResult(
        success=True,
        message=result.message,
        data=result.data
    )


@router.patch("/{job_id}/status", response_model=ServiceResult)
async def update_job_status_endpoint(
    job_id: str,
    new_status: JobStatus,
    current_user: dict = Depends(get_current_user)
):
    """
    Update job status.
    
    - Quick status change without full update
    - Options: active, draft, closed, paused
    """
    access_scope = check_permission(current_user, "jobs", "update")
    if not access_scope:
        raise AuthorizationError(ErrorMessage.ROLE_NOT_ALLOWED)

    result = await update_job_status(
        job_id,
        new_status.value,
        current_user
    )

    if not result.success:
        raise ValidationError(ErrorMessage.INVALID_INPUT)

    return ServiceResult(
        success=True,
        message=result.message,
        data=result.data
    )


@router.put("/{job_id}/ai-interview-questions", response_model=ServiceResult)
async def update_ai_interview_questions_endpoint(
    job_id: str, 
    body: UpdateAiInterviewQuestionsRequest, 
    current_user: dict = Depends(get_current_user)
):
    """
    Update AI interview questions for a job.
    
    - Allows customization of auto-generated questions
    """
    access_scope = check_permission(current_user, "jobs", "update")
    if not access_scope:
        raise AuthorizationError(ErrorMessage.ROLE_NOT_ALLOWED)
    
    user_id = current_user["user_id"]
    result = await update_ai_interview_questions(job_id, body.ai_interview_questions, user_id)
    
    if not result.success:
        raise ValidationError(ErrorMessage.INVALID_INPUT)
    
    return ServiceResult(success=True, message=result.message, data=result.data)


# =============================================================================
# DELETE OPERATIONS
# =============================================================================

@router.delete("/{job_id}", response_model=ServiceResult)
async def delete_job_endpoint(
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Delete a job posting.
    
    - Requires 'jobs:delete' permission
    - Permanently removes job and associated data
    """
    access_scope = check_permission(current_user, "jobs", "delete")
    if not access_scope:
        raise AuthorizationError(ErrorMessage.ROLE_NOT_ALLOWED)

    result = await delete_job(job_id, current_user=current_user)

    if not result.success:
        raise NotFoundError(ErrorMessage.JOB_NOT_FOUND)

    return ServiceResult(
        success=True,
        message=result.message,
        data=None
    )



@router.post("/ai-generate", response_model=ServiceResult, status_code=status.HTTP_200_OK)
async def ai_based_jd_generator(
    body: FreeTextJDRequest,
    current_user: dict = Depends(get_current_user),
):
    """Generate a job description using AI with proper permission checks."""

    # Check permission dynamically
    access_scope = check_permission(current_user, "jobs", "create")
    if not access_scope:
        raise HTTPException(status_code=403, detail=ErrorMessage.ACCESS_DENIED)

    user_id = current_user["user_id"]
    # only_my_jobs = True if access_scope == "own" else False

    # Call AI JD generation function
    result = await generate_ai_jd(body, user_id=user_id)

    if not getattr(result, "success", False):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=getattr(result, "message", "JD generation failed")
        )

    return ServiceResult(
        success=True,
        message=getattr(result, "message", "JD generated"),
        data=getattr(result, "data", None)
    )
