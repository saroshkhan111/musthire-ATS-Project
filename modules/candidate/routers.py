"""
Candidate Routes
Handles candidate profile management, resume uploads, and profile images.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, Path, Request
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from typing import Optional
from uuid import UUID

from core.schemas import ServiceResult
from core.security import verify_token
from core.config import settings
from modules.auth.dependencies import (
    get_current_user,
    check_permission,
)
from modules.auth.resume_view_browser import (
    RESUME_VIEW_COOKIE_NAME,
    build_google_resume_view_authorize_url,
    is_must_company_email,
    verify_viewer_cookie_token,
)
from modules.candidate import crud
from .crud import soft_delete_candidate
from .schemas import CreateCandidateRequest, UpdateCandidateRequest
from modules.auth import crud as auth_crud
from fastapi import status

router = APIRouter(prefix="/candidates", tags=["Candidates"])

_optional_bearer = HTTPBearer(auto_error=False)

# Roles that may attach a new candidate profile to another user via body user_id.
_STAFF_ROLES_CAN_SET_TARGET_USER = frozenset({"admin", "hr", "manager"})


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_candidate(
    candidate_data: CreateCandidateRequest,
    current_user: dict = Depends(get_current_user)
):
    access_scope = check_permission(current_user, "candidates", "create")

    actor_id = current_user.get("user_id")
    if actor_id is None:
        raise HTTPException(status_code=400, detail="User ID is required")

    actor_role = str(current_user.get("user_type", "")).lower()

    # Candidates always link to their own account; ignore user_id in body if the client sends it.
    explicit_uid: Optional[str] = None
    if actor_role != "candidate":
        explicit_uid = (
            str(candidate_data.user_id).strip()
            if candidate_data.user_id and str(candidate_data.user_id).strip()
            else None
        )

    if explicit_uid:
        # candidates_create_all in the token, or HR/manager/admin (typical roles without _all in DB).
        can_set_target_user = access_scope == "all" or actor_role in _STAFF_ROLES_CAN_SET_TARGET_USER
        if not can_set_target_user:
            raise HTTPException(
                status_code=403,
                detail="Explicit user_id requires permission to create candidates for other users.",
            )
        try:
            UUID(explicit_uid)
        except ValueError:
            raise HTTPException(status_code=400, detail="user_id must be a valid UUID")
        user_row = await auth_crud.get_user_by_id(explicit_uid)
        if not (user_row.success and user_row.data):
            raise HTTPException(
                status_code=400,
                detail="User not found for given user_id",
            )
        existing_profile = await crud.get_candidate_by_user_id(explicit_uid)
        if existing_profile.success and existing_profile.data:
            raise HTTPException(
                status_code=400,
                detail="A candidate profile already exists for this user.",
            )
        target_user_id = explicit_uid
    else:
        target_user_id = str(actor_id)

    candidate = await crud.create_candidate(candidate_data, user_id=target_user_id)

    if not candidate.success:
        raise HTTPException(status_code=400, detail=candidate.message)

    return {
        "status_code": 201,
        "message": "Candidate created successfully",
        "data": candidate.data
    }
# =============================================================================
# READ OPERATIONS
# =============================================================================
# PROBLEM: Any logged-in user could view all candidates' data without restrictions
# FIX: 
#   1. GET /candidates - Only Admin/HR/Manager can access (checks candidates_view_all)
#   2. GET /candidates/{id} - Candidate can only view own profile (validates user_id)
# =============================================================================

@router.get("/", response_model=ServiceResult)
async def get_candidates(
    search: Optional[str] = Query(None, description="Search by name or email"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    current_user: dict = Depends(get_current_user)
):
    """
    Get paginated list of ALL candidates.
    
    - Only Admin/HR/Manager can access this endpoint
    - Candidates are NOT allowed
    - Supports search by name/email
    - Returns pagination metadata
    """
    permissions = current_user.get("permissions", [])
    
    # Only users with "candidates_view_all" permission (Admin/HR/Manager) can proceed.
    if "candidates_view_all" not in permissions:
        raise HTTPException(
            status_code=403,
            detail="Only Admin, HR, and Manager can view all candidates."
        )
    
    return await crud.get_candidates(search, page, page_size)


@router.get("/resume-secure/{user_id}")
async def get_resume_secure(
    request: Request,
    user_id: str,
    resume_id: Optional[str] = Query(
        None, description="Resume ID; if omitted, primary resume is returned"
    ),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
):
    """
    Return the candidate resume PDF from S3 only if the viewer is allowed:

    - **Browser:** Paste the resume-secure URL. You are redirected to
      Google sign-in; after signing in with an allowed company Google account, a cookie is set and
      the PDF opens. No separate frontend app required.
    - **API:** `Authorization: Bearer <access_token>` where the user's email is `@must.company`
      (or `RESUME_SECURE_ALLOWED_EMAIL_DOMAIN`).

    Google Cloud: add authorized redirect URI `{BACKEND_URL}/auth/callback/google-resume-view`
    (or set `GOOGLE_OAUTH_RESUME_VIEW_REDIRECT_URI`).
    """
    if resume_id:
        resume_id = resume_id.strip().strip('"').strip("'").strip() or None

    if credentials and credentials.credentials:
        try:
            td = verify_token(credentials.credentials)
            if is_must_company_email(getattr(td, "email", None) or ""):
                return await crud.get_file_object(user_id, resume_id)
        except HTTPException:
            pass

    raw_cookie = request.cookies.get(RESUME_VIEW_COOKIE_NAME)
    if raw_cookie:
        viewer_email = verify_viewer_cookie_token(raw_cookie)
        if viewer_email and is_must_company_email(viewer_email):
            return await crud.get_file_object(user_id, resume_id)

    gurl = build_google_resume_view_authorize_url(str(request.url))
    if not gurl:
        raise HTTPException(
            status_code=503,
            detail="Google OAuth is not configured; cannot start browser sign-in for resume view.",
        )
    return RedirectResponse(url=gurl, status_code=302)


@router.get("/{candidate_id:uuid}", response_model=ServiceResult)
async def get_candidate(
    candidate_id: UUID = Path(..., description="Candidate ID (UUID)"),
    current_user: dict = Depends(get_current_user)
):
    """
    Get a specific candidate by ID.
    
    - Admin/HR/Manager (with candidates_view_all): Can view any candidate profile
    - Candidate: Can only view their own profile
    """
    user_id = current_user.get("user_id")
    permissions = current_user.get("permissions", [])
    candidate_id_str = str(candidate_id)
    
    # Admin, HR, and Manager can access any candidate profile.
    if "candidates_view_all" in permissions:
        result = await crud.get_candidate(candidate_id_str)
        if not result.success or not result.data:
            raise HTTPException(status_code=404, detail="Candidate not found")
        list_r = await crud.list_resumes(str(result.data.get("user_id", "")))
        data = {**result.data, "resumes": list_r.data if list_r.success else []}
        return ServiceResult(success=True, message=result.message, data=data, status_code=result.status_code or 200)

    # Step 1: Fetch candidate from database (for candidate ownership check)
    result = await crud.get_candidate(candidate_id_str)

    # Step 2: Return 404 if candidate doesn't exist
    if not result.success or not result.data:
        raise HTTPException(
            status_code=404,
            detail="Candidate not found."
        )

    # Step 3: Convert both IDs to string (fixes UUID vs string mismatch)
    candidate_user_id = str(result.data.get("user_id", ""))
    current_user_id = str(user_id)

    # Step 4: Verify ownership - allow only if IDs match
    if candidate_user_id == current_user_id:
        list_r = await crud.list_resumes(candidate_user_id)
        data = {**result.data, "resumes": list_r.data if list_r.success else []}
        return ServiceResult(success=True, message=result.message, data=data, status_code=result.status_code or 200)

    # Step 5: Deny access if trying to view someone else's profile
    raise HTTPException(
        status_code=403,
        detail="You can only view your own profile."
    )


@router.get("/get-candidate-resume/{user_id}")
async def get_resume(
    user_id: str,
    resume_id: Optional[str] = Query(None, description="Resume ID; if omitted, primary resume is returned"),
):
    """
    Get candidate's resume file. Pass resume_id to get a specific resume; otherwise primary is returned.
    """
    # Normalize: strip quotes/whitespace so URLs like ...?resume_id=uuid" (e.g. %22) still work
    if resume_id:
        resume_id = resume_id.strip().strip('"').strip("'").strip() or None
    return await crud.get_file_object(user_id, resume_id)


@router.get("/get-profile-image-presigned-url")
async def get_profile_image_presigned_url(
    current_user: dict = Depends(get_current_user)
):
    """Get pre-signed URL for profile image upload."""
    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="User ID is required")
    return await crud.get_profile_image_presigned_url(user_id)


@router.post("/upload-resume", response_model=ServiceResult)
async def upload_resume(
    file: UploadFile,
    current_user: dict = Depends(get_current_user),
):
    """Upload a new resume (adds to list; first one becomes primary). Extracts and stores resume data."""
    from modules.resume.prompts import EXTRACT_DATA_FROM_RESUME
    from modules.ai_automation.extract_data import extract_data
    
    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="User ID is required")
    
    file_data = await file.read()
    file.file.seek(0)
    
    extracted_data = await extract_data(file_data, EXTRACT_DATA_FROM_RESUME)
    
    return await crud.upload_resume(file, user_id, extracted_data)


# =============================================================================
# UPDATE OPERATIONS
# =============================================================================



@router.patch("/{candidate_id:uuid}", response_model=ServiceResult)
async def update_candidate(
    candidate_data: UpdateCandidateRequest,
    candidate_id: UUID = Path(..., description="Candidate ID (UUID)"),
    current_user: dict = Depends(get_current_user)
):
    """
    Update candidate profile.
    
    - Admin/HR/Manager (scope=all): Can update any candidate
    - Candidate (scope=own): Can only update their own profile
    """
    access_scope = check_permission(current_user, "candidates", "update")
    if not access_scope:
        raise HTTPException(status_code=403, detail="You do not have permission")

    user_id = current_user.get("user_id")
    candidate_id_str = str(candidate_id)

    # If scope is "own", verify ownership before allowing update
    if access_scope == "own":
        existing = await crud.get_candidate(candidate_id_str)
        if not existing.success or not existing.data:
            raise HTTPException(status_code=404, detail="Candidate not found")
        
        candidate_user_id = str(existing.data.get("user_id", ""))
        if candidate_user_id != str(user_id):
            raise HTTPException(
                status_code=403,
                detail="You can only update your own profile."
            )

    result = await crud.update_candidate(
        candidate_id=candidate_id_str,
        candidate_data=candidate_data,
        user_id=user_id
    )

    if not result.success:
        raise HTTPException(status_code=400, detail=result.message)

    return result



@router.post("/upload-profile-image", response_model=ServiceResult)
async def upload_profile_image(
    file: UploadFile,
    current_user: dict = Depends(get_current_user)
):
    """
    Upload or update profile image.
    
    - Accepts image files (jpg, png, etc.)
    - Stores in S3 and updates candidate profile
    """
    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="User ID is required")
    return await crud.upload_profile_image(file, user_id)


# =============================================================================
# DELETE OPERATIONS
# =============================================================================

@router.delete("/{candidate_id:uuid}", response_model=ServiceResult)
async def delete_candidate(
    candidate_id: UUID = Path(..., description="Candidate ID (UUID)"),
    current_user: dict = Depends(get_current_user)
):
    """
    Permanently delete a candidate.
    
    - Requires 'candidates:delete' permission
    - Removes all associated data
    """
    access_scope = check_permission(current_user, "candidates", "delete")
    if not access_scope:
        raise HTTPException(
            status_code=403, 
            detail="You do not have permission to delete candidates."
        )

    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="User ID is required")
    candidate_id_str = str(candidate_id)
    return await crud.delete_candidate(candidate_id_str, user_id=user_id)


@router.put("/soft-delete/{candidate_id}", response_model=ServiceResult)
async def soft_delete_candidate_endpoint(
    candidate_id: UUID = Path(..., description="Candidate ID (UUID)"),
    current_user: dict = Depends(get_current_user)
):
    """
    Soft delete a candidate (marks as deleted but keeps record).
    
    - Admin/HR/Manager: Can soft-delete any candidate
    - Candidate: Can only soft-delete their own profile
    - Sets is_deleted = 1 instead of removing the record
    """
    user_id = current_user.get("user_id")
    permissions = current_user.get("permissions", [])
    candidate_id_str = str(candidate_id)

    # Admin, HR, and Manager can soft-delete any candidate.
    if "candidates_delete" in permissions or "candidates_update_all" in permissions:
        return await crud.soft_delete_candidate(candidate_id_str, user_id=str(user_id))      
    
    # For candidates: verify they're deleting their own profile
    existing = await crud.get_candidate(candidate_id_str)
    if not existing.success or not existing.data:
        raise HTTPException(status_code=404, detail="Candidate not found")
    
    candidate_user_id = str(existing.data.get("user_id", ""))
    if candidate_user_id != str(user_id):
        raise HTTPException(
            status_code=403,
            detail="You can only delete your own profile."
        )
    
    return await crud.soft_delete_candidate(candidate_id_str, user_id=str(user_id))


@router.delete("/delete-resume", response_model=ServiceResult)
async def delete_resume(
    current_user: dict = Depends(get_current_user),
    resume_id: Optional[str] = Query(None, description="Resume ID to delete; if omitted, deletes primary (must be only one)."),
):
    """Delete a specific resume by ID, or primary if resume_id not provided."""
    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="User ID is required")
    return await crud.delete_resume(user_id, resume_id)


@router.delete("/delete-profile-image", response_model=ServiceResult)
async def delete_profile_image(current_user: dict = Depends(get_current_user)):
    """Delete candidate's profile image from storage."""
    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="User ID is required")
    return await crud.delete_profile_image(user_id)
