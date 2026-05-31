"""
Application Routes
Handles job application management, status tracking, and interview coordination.
"""
from fastapi import APIRouter, Depends, Query, HTTPException, Path
from uuid import UUID
from fastapi.responses import RedirectResponse
from typing import Optional, List

from core.schemas import ServiceResult
from core.deps import get_db
from core.responses import ErrorMessage
from modules.auth.dependencies import get_current_user, check_permission, require_roles
from .schemas import CreateApplicationRequest, CreateApplicationWithStatusRequest, UpdateApplicationRequest, UpdateApplicationStatusRequest, HRRemarkCreate, PatchAppStatusRequest
from .crud import (
    create_application,
    update_application,
    update_application_patch,
    delete_application,
    get_all_applications,
    get_application_details_by_id,
    get_status_list,
    get_interviews_by_application,
    get_remarks_crud,
    add_remark_crud,
    patch_app_status_crud,
    reprocess_application_scores,
)
from dependencies.logger import Logger
logger = Logger(name="applications ROUTER", level="INFO")

router = APIRouter(tags=["Applications"])

# Shared roles allowed to add status/remarks (used by add-status and create+status)
ALLOWED_REMARK_ROLES = ["hr", "admin", "manager", "candidate"]

# Status IDs a candidate is allowed to set on their own application
# 1 = Application Received, 17 = Candidate Withdrawn
ALLOWED_STATUS_FOR_CANDIDATES = [1, 17]

# Keep HR and Manager aligned for score reprocessing access.
require_admin_hr_or_manager = require_roles(["admin", "hr", "manager"])


async def _add_application_status_impl(
    db,
    application_id: str,
    current_user: dict,
    access_scope: str,
    remark: Optional[str] = None,
    status_id: int = 1,
    send_rejection_email_flag: Optional[bool] = False,
    candidate_feedback: Optional[str] = None,
):
    """
    Shared logic to:
    - Validate user role
    - Restrict 'own' scope to allowed status IDs and verify ownership
    - Add remark + status
    """
    if current_user.get("user_type") not in ALLOWED_REMARK_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Only HR, Admin, Manager, and Candidate can add remarks.",
        )

    enforce_owner = None
    if access_scope == "own":
        # Restrict to allowed status IDs only
        if status_id not in ALLOWED_STATUS_FOR_CANDIDATES:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to update this status.",
            )
        enforce_owner = str(current_user.get("user_id"))

    return await add_remark_crud(
        db=db,
        app_id=application_id,
        current_user=current_user.get("user_id"),
        remark=remark,
        status_id=status_id,
        enforce_owner_user_id=enforce_owner,
        send_rejection_email_flag=send_rejection_email_flag,
        candidate_feedback=candidate_feedback,
    )


# =============================================================================
# CREATE OPERATIONS
# =============================================================================


from fastapi import HTTPException, Depends, status

@router.post("/applications", status_code=status.HTTP_201_CREATED)
async def create_new_application(
    body: CreateApplicationRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """
    Submit a new job application. Initial status (status_id=1, remark='Application Received') is set by default.
    """
    access_scope = check_permission(current_user, "applications", "create")
    if not access_scope:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to create applications.",
        )
    
    if current_user["user_type"] == "candidate":
        user_id = current_user["user_id"]
        logger.info(
            f"Application submitted by {current_user['user_type']} with user_id: {current_user['user_id']}"
        )
    else:
        logger.info(
            f"Application submitted by {current_user['user_type']} with user_id: {current_user['user_id']}"
        )
        if not body.candidate_user_id:
            raise HTTPException(
                status_code=400,
                detail="HR/Admin must provide user_id for candidate"
            )
        user_id = body.candidate_user_id

    result = await create_application(body, user_id)
    application = result.get("application")
    status_data = result.get("initial_status")
    if not application:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Application was created but failed to return data.",
        )

    if status_data is not None:
        return {
            "status_code": 201,
            "message": "Application created successfully",
            "data": {"application": application, "status": status_data},
        }
    return {
        "status_code": 201,
        "message": "Application created successfully",
        "data": application,
    }


# =============================================================================
# READ OPERATIONS
# =============================================================================

from typing import Optional

@router.get("/applications", response_model=ServiceResult)
async def all_applications(
    status: Optional[str] = Query(None, description="Filter by status"),
    score: Optional[int] = Query(None, description="Filter by minimum score"),
    search: Optional[str] = Query(None, description="Search by candidate name"),
    job_title: Optional[str] = Query(None, description="Filter by job title"),
    page: Optional[int] = Query(None, ge=1, description="Page number"),
    page_size: Optional[int] = Query(None, ge=1, le=100, description="Items per page"),
    current_user: dict = Depends(get_current_user)
):
    """
    Get list of applications with optional pagination and filters.
    
    - HR/Admin/Manager: View all applications
    - Candidates: View only their own applications
    - Supports filtering by status, score, and search
    """
    access_scope = check_permission(current_user, "applications", "view")
    only_my_applications = access_scope == "own"
    user_id = current_user.get("user_id")
    user_type = current_user.get("user_type", "")

    # Pass page and page_size only if they are provided
    result = await get_all_applications(
        current_user=user_id,
        status=status,
        score=score,
        search=search,
        job_title=job_title,
        only_my_applications=only_my_applications,
        page=page,
        page_size=page_size
    )

    effective_page = page or 1
    effective_page_size = page_size or 10

    total_count = result.get("total_count", 0)
    total_pages = (
        (total_count + effective_page_size - 1) // effective_page_size
        if total_count > 0 else 1
    )

    return ServiceResult(
        success=result["success"],
        message=result["message"],
        data={
            "items": result["data"],
            "pagination": {
                "page": effective_page,
                "page_size": effective_page_size,
                "total_count": total_count,
                "total_pages": total_pages,
                "has_next": effective_page < total_pages,
                "has_prev": effective_page > 1,
            }
        }
    )


@router.get("/applications/{application_id}", response_model=ServiceResult)
async def get_application_by_id(
    application_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Get detailed application information by ID.
    
    - Includes candidate info, job details, and status history
    - Access controlled based on user permissions
    """
    access_scope = check_permission(current_user, "applications", "view")
    if not access_scope:
        raise HTTPException(
            status_code=403, 
            detail="You do not have permission to view applications."
        )

    user_id = current_user.get("user_id")
    application = await get_application_details_by_id(
        application_id, 
        user_id=user_id if access_scope == "own" else None
    )

    if not application:
        raise HTTPException(
            status_code=404, 
            detail=f"Application {application_id} not found"
        )

    return ServiceResult(
        success=True,
        message="Application fetched successfully",
        data=application
    )

@router.get("/status-list")
def application_status_list(db=Depends(get_db)):
    """
    Get all available application statuses.
    
    - Returns list of status options for dropdowns
    - Includes status ID and display name
    """
    statuses = get_status_list(db)
    if not statuses:
        raise HTTPException(status_code=404, detail=ErrorMessage.STATUS_NOT_FOUND)
    return statuses


@router.get("/applications/{application_id}/status-history")
async def get_application_status_history(
    application_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db)
):
    """
    Get application status change timeline.

    - Users with applications view-all scope: any application's status history
    - Users with own scope: only their application's status history
    """
    user_id = current_user.get("user_id")
    access_scope = check_permission(current_user, "applications", "view")
    if not access_scope:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to view application status history.",
        )

    if access_scope == "own":
        application = await get_application_details_by_id(application_id)
        if not application:
            raise HTTPException(status_code=404, detail="Application not found")
        if str(application.get("user_id", "")) != str(user_id):
            raise HTTPException(
                status_code=403,
                detail="You can only view your own application's status history",
            )

    status_history = await get_remarks_crud(db, application_id)
    if not status_history:
        raise HTTPException(
            status_code=404, 
            detail="No status history found for this application"
        )
    return status_history


@router.get("/applications/interviews-by-id/{application_id}", response_model=List[dict])
async def read_interviews(
    application_id: str, 
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db)
):
    """
    Get all scheduled interviews for an application.

    - Users with applications view-all scope: any application's interviews
    - Users with own scope: only their application's interviews
    """
    user_id = current_user.get("user_id")
    access_scope = check_permission(current_user, "applications", "view")
    if not access_scope:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to view interviews.",
        )

    if access_scope == "own":
        application = await get_application_details_by_id(application_id)
        if not application:
            raise HTTPException(status_code=404, detail="Application not found")
        if str(application.get("user_id", "")) != str(user_id):
            raise HTTPException(
                status_code=403,
                detail="You can only view your own application's interviews",
            )

    interviews = get_interviews_by_application(db, application_id)
    if not interviews:
        return ServiceResult(
            success=True,
            message="No interviews found for this application",
            data=interviews
        )
    return ServiceResult(
            success=True,
            message="interviews fetched successfully",
            data=interviews
        )


# =============================================================================
# UPDATE OPERATIONS
# =============================================================================


@router.patch("/applications/{application_id:uuid}", response_model=ServiceResult)
async def patch_application(
    application_data: UpdateApplicationRequest,
    application_id: UUID = Path(..., description="Application ID (UUID)"),
    current_user: dict = Depends(get_current_user)
):
    """
    Update application fields.

    - Admin/HR/Manager: Can update any application
    - Candidates: Not allowed
    """

    # HR and Manager share the same patch permission.
    access_scope = check_permission(current_user, "applications", "patch")

    if not access_scope:
        raise HTTPException(status_code=403, detail="You do not have permission")

    user_id = current_user.get("user_id")
    application_id_str = str(application_id)

    result = await update_application_patch(
        application_id=application_id_str,
        application_data=application_data,
        user_id=user_id
    )

    if not result.success:
        raise HTTPException(status_code=400, detail=result.message)

    return result


@router.put("/applications/{application_id}", response_model=ServiceResult)
async def update_application_by_id(
    application_id: str,
    application_data: UpdateApplicationRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Update an existing application.
    
    - Requires 'applications:update' permission
    - Partial updates supported
    """
    access_scope = check_permission(current_user, "applications", "update")
    if not access_scope:
        raise HTTPException(
            status_code=403, 
            detail="You do not have permission to update applications."
        )

    user_id = current_user.get("user_id")
    enforce_owner = str(user_id) if access_scope == "own" else None

    application = await update_application(
        application_id,
        application_data,
        user_id=user_id,
        enforce_owner_user_id=enforce_owner,
    )

    if not application:
        raise HTTPException(
            status_code=404, 
            detail=f"Application {application_id} not found or access denied."
        )

    return ServiceResult(
        success=True,
        message="Application updated successfully",
        data=application
    )


@router.post("/applications/{application_id}/status")
async def add_application_status(
    application_id: str,
    body: HRRemarkCreate,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """
    Add status update or remark to an existing application.

    - Only HR, Admin, Manager, and Candidate can add remarks.
    - Creates audit trail of status changes.
    - Kept as a separate endpoint so it can be used anywhere (e.g. after create, or later updates).
    """
    access_scope = check_permission(current_user, "applications", "update")
    if not access_scope:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to update application status.",
        )
    user_type = (current_user.get("user_type") or "").lower()
    if user_type == "candidate" and access_scope == "all":
        raise HTTPException(
            status_code=403,
            detail="Candidates cannot perform bulk application updates.",
        )
    await _add_application_status_impl(
        db=db,
        application_id=application_id,
        current_user=current_user,
        access_scope=access_scope,
        remark=body.remark,
        status_id=body.status_id or 1,
        send_rejection_email_flag=body.send_rejection_email_flag or False,
        candidate_feedback=body.candidate_feedback or None,
    )
    return ServiceResult(
        success=True,
        message="Status updated successfully",
        data=None,
    )


@router.patch("/applications/{id}/status", response_model=ServiceResult)
async def patch_app_status(
    id: str,
    body: PatchAppStatusRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Update a single status record in mh_app_status.

    - **id** (path): UUID of the mh_app_status row to update.
    - **status_id** (body, optional): New status ID from mh_status.
    - **remarks** (body, optional): Updated remark for this status entry.
    - At least one of status_id or remarks must be provided.
    """
    access_scope = check_permission(current_user, "applications", "update")
    if not access_scope:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to update application status.",
        )
    user_type = (current_user.get("user_type") or "").lower()
    if user_type == "candidate" and access_scope == "all":
        raise HTTPException(
            status_code=403,
            detail="Candidates cannot perform bulk application updates.",
        )

    enforce_owner = (
        str(current_user.get("user_id")) if access_scope == "own" else None
    )
    data = await patch_app_status_crud(
        status_record_id=id,
        status_id=body.status_id,
        remarks=body.remarks,
        enforce_owner_user_id=enforce_owner,
    )
    return ServiceResult(
        success=True,
        message="Status record updated successfully",
        data=data,
    )


@router.post(
    "/applications/reprocess-scores",
    response_model=ServiceResult,
    responses={403: {"description": "Requires `admin`, `hr`, or `manager` role."}},
)
async def reprocess_application_scores_endpoint(
    lookback_hours: Optional[float] = Query(
        None,
        ge=0,
        description="Hours for rolling window on application timestamps. Omit = env default. 0 = no time filter.",
    ),
    only_pending_match: Optional[bool] = Query(
        None,
        description="If true, only match_level Pending. Default: APPLICATION_SCORE_REPROCESS_ONLY_PENDING_MATCH.",
    ),
    current_user: dict = Depends(require_admin_hr_or_manager),
):
    """
    Re-run AI resume vs job comparison for zero-score applications (optional Pending filter).
    Restricted to **admin**, **hr**, and **manager** (`user_type`); others receive 403.
    """
    result = await reprocess_application_scores(
        lookback_hours=lookback_hours,
        only_pending_match=only_pending_match,
    )
    if not result.get("success", True):
        return ServiceResult(
            success=False,
            message=result.get("query_error") or "Score reprocess list query failed",
            data=result,
            status_code=500,
        )
    return ServiceResult(
        success=True,
        message="Score reprocess completed",
        data=result,
    )


@router.delete("/applications/{application_id}", response_model=ServiceResult)
async def delete_application_by_id(
    application_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Delete an application.
    
    - Requires 'applications:delete' permission
    - Permanently removes application record
    """
    access_scope = check_permission(current_user, "applications", "delete")
    if not access_scope:
        raise HTTPException(
            status_code=403, 
            detail="You do not have permission to delete applications."
        )

    user_id = current_user.get("user_id")
    deleted = await delete_application(application_id, user_id=user_id)

    if not deleted:
        raise HTTPException(
            status_code=404, 
            detail=f"Application {application_id} not found or access denied."
        )

    return ServiceResult(
        success=True,
        message="Application deleted successfully",
        data=None
    )
