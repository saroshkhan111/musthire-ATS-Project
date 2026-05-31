from fastapi import APIRouter, Depends, Query, status
from .crud import (
    get_top_jobs,
    get_dashboard_summary_data,
    get_hiring_funnel_summary,
    recent_application,
     
)
from core.schemas import ServiceResult, TokenData
from core.responses import APIResponse, ErrorMessage, handle_exception
from modules.auth.dependencies import get_current_user
from core.permissions import Permission
from modules.auth.decorators import require_permission
import logging

logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/hr-dashboard",
    tags=["hr-dashboard"],
    responses={404: {"description": "Not found"}},
)



@router.get("/top-jobs", status_code=status.HTTP_200_OK)
@require_permission(Permission.DASH_HR)
async def get_top_jobs_endpoint(current_user: dict = Depends(get_current_user)):
    """
    Endpoint to retrieve top jobs with stats (applications, interviews, offers, hires).
    HR, Manager, and Admin users can access this endpoint.
    """
    try:
        result = await get_top_jobs()
        return APIResponse.success(data=result.data, message="Top jobs fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching top jobs: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)
    


# ==================================================================


@router.get("/stats", status_code=status.HTTP_200_OK)
@require_permission(Permission.DASH_HR)
async def get_dashboard_summary_endpoint(current_user: dict = Depends(get_current_user)):
    """
    Endpoint to retrieve overall dashboard summary statistics.
    HR, Manager, and Admin users can access this endpoint.
    """
    try:
        result = await get_dashboard_summary_data()
        return APIResponse.success(data=result.data, message="Dashboard stats fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching dashboard stats: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)
    

# ==========================================================================


@router.get("/hiring-funnel", status_code=status.HTTP_200_OK)
@require_permission(Permission.DASH_HR)
async def get_hiring_funnel_summary_endpoint(current_user: dict = Depends(get_current_user)):
    """
    Endpoint to retrieve hiring funnel summary statistics.
    HR, Manager, and Admin users can access this endpoint.
    """
    try:
        result = await get_hiring_funnel_summary()
        return APIResponse.success(data=result.data, message="Hiring funnel data fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching hiring funnel: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)
    


# ======================================================================================


@router.get("/recent-applications", status_code=status.HTTP_200_OK)
@require_permission(Permission.DASH_HR)
async def recent_application_HR(current_user: dict = Depends(get_current_user)):
    """
    Endpoint to retrieve recent applications.
    HR, Manager, and Admin users can access this endpoint.
    """
    try:
        result = await recent_application()
        return APIResponse.success(data=result.data, message="Recent applications fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching recent applications: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)


from datetime import date
from .crud  import get_dashboard_stats
@router.get("/dashboard")
@require_permission(Permission.DASH_HR)
async def get_dashboard(
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    current_user: dict = Depends(get_current_user)
):
    """
    Get dashboard stats for a date range.
    HR, Manager, and Admin users can access this endpoint.
    """
    try:
        result = await get_dashboard_stats(start_date, end_date)
        return APIResponse.success(data=result.data if hasattr(result, 'data') else result, message="Dashboard stats fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching dashboard stats: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)

