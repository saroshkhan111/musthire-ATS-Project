from fastapi import APIRouter, Depends, status, Query
from core.schemas import ServiceResult, TokenData
from core.responses import APIResponse, ErrorMessage, handle_exception
from core.permissions import Permission
from modules.auth.dependencies import get_current_user, require_roles
from modules.auth.decorators import require_permission
from modules.auth.schemas.request import EnumRole
from modules.dashboards.candidate.crud import get_application_status_summary, get_candidate_overview, get_application_trend
import logging

logger = logging.getLogger(__name__)

# Role-based access: Candidate, Manager and Admin can access Candidate Dashboard
candidate_manager_admin = require_roles(["candidate", "manager", "admin", "hr"])

router = APIRouter(
    prefix="/candidate-dashboard",
    tags=["candidate-dashboard"],
    responses={404: {"description": "Not found"}},
)

@router.get("/application-status", status_code=status.HTTP_200_OK)
@require_permission(Permission.DASH_CANDIDATE)
async def fetch_application_status_summary(current_user: dict = Depends(get_current_user)):
    """
    Endpoint to fetch user's application status summary.
    Returns counts grouped by application remarks (status).
    Only Candidate users can access this endpoint.
    """
    try:
        user_id = current_user['user_id']
        result = await get_application_status_summary(user_id)
        return APIResponse.success(data=result.data, message="Application status fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching application status: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)

# ===============================================================

@router.get("/application-trend")
@require_permission(Permission.DASH_CANDIDATE)
async def fetch_application_trend(
    current_user: TokenData = Depends(get_current_user),
):
    """
    Fetch application trend (last 4 months) for the current candidate.
    Only Candidate users can access this endpoint.
    """
    try:
        user_id = current_user['user_id']
        result = await get_application_trend(user_id)
        if not result.success:
            return APIResponse.error(message=result.message, status_code=500)
        return APIResponse.success(data=result.data, message="Application trend fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching application trend: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)


@router.get("/overview")
@require_permission(Permission.DASH_CANDIDATE)
async def fetch_candidate_overview(
    current_user: TokenData = Depends(get_current_user)
):
    """
    Candidate Dashboard - Fetch overall overview metrics
    (applications, interviews, response rate, etc.)
    Only Candidate users can access this endpoint.
    """
    try:
        user_id = current_user['user_id']
        result = await get_candidate_overview(user_id)
        return APIResponse.success(data=result.data, message="Candidate overview fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching candidate overview: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)