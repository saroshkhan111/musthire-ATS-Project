import asyncio
from datetime import date
from fastapi import APIRouter, Depends, Query, status
from .crud import (
    get_recruiter_analytics,
    get_job_analytics,
    get_recruiter_summary,
    get_kpis_analytics
)
from core.schemas import ServiceResult, TokenData
from core.responses import APIResponse, ErrorMessage, handle_exception
from modules.auth.dependencies import get_current_user
from core.permissions import Permission
from modules.auth.decorators import require_permission
import logging

# Logger setup
logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/Manager-dashboard",
    tags=["Manager-dashboard"],
    responses={404: {"description": "Not found"}},
)


# ============================================
# EXISTING ENDPOINTS
# ============================================

@router.get("/recruiters")
@require_permission(Permission.DASH_MANAGER)
async def fetch_recruiter_analytics(
    current_user: TokenData = Depends(get_current_user),
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)")
):
    result = await get_recruiter_analytics(start_date, end_date)
    if not result.success:
        return APIResponse.error(message=result.message, status_code=500)
    return APIResponse.success(
        data=result.data,
        message="Recruiter analytics fetched successfully"
    )


@router.get("/jobWise")
@require_permission(Permission.DASH_MANAGER)
async def fetch_job_analytics(
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    current_user: TokenData = Depends(get_current_user),
):
    """
    Fetch job-wise analytics for the manager dashboard with date filter.
    """
    try:
        result = await get_job_analytics(start_date, end_date)
        if not result.success:
            return APIResponse.error(message=result.message, status_code=500)
        return APIResponse.success(data=result.data, message="Job analytics fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching job analytics: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)


@router.get("/summary")
@require_permission(Permission.DASH_MANAGER)
async def fetch_recruiter_summary(
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    current_user: TokenData = Depends(get_current_user),
):
    """
    Fetch summary analytics for the manager dashboard with date filter.
    """
    try:
        result = await get_recruiter_summary(start_date, end_date)
        if not result.success:
            return APIResponse.error(message=result.message, status_code=500)
        return APIResponse.success(data=result.data, message="Summary fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching summary: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)


@router.get("/kpis")
@require_permission(Permission.DASH_MANAGER)
async def fetch_kpis_analytics(
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    current_user: TokenData = Depends(get_current_user),
):
    """
    Fetch KPI (Offer-related) analytics for manager dashboard with date filter.
    """
    try:
        result = await get_kpis_analytics(start_date, end_date)
        if not result.success:
            return APIResponse.error(message=result.message, status_code=500)
        return APIResponse.success(data=result.data, message="KPIs analytics fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching KPIs analytics: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)

from modules.dashboards.manager.crud import get_recruiters_performance

@router.get("/recruiters-performance")
@require_permission(Permission.DASH_MANAGER)
async def fetch_recruiters_performance(
    current_user: TokenData = Depends(get_current_user),
):
    """
    Fetch recruiter-wise performance analytics for the manager dashboard.
    Only Manager, HR and Admin users can access this endpoint.
    """
    try:
        result = await get_recruiters_performance()
        if not result.success:
            return APIResponse.error(message=result.message, status_code=500)
        return APIResponse.success(data=result.data, message="Recruiters performance fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching recruiters performance: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)








# ============================================
# RECRUITMENT ANALYTICS ENDPOINT
# ============================================
from modules.dashboards.manager.crud import fetch_recruitment_analytics

@router.get("/recruitment-analytics", status_code=status.HTTP_200_OK)
@require_permission(Permission.DASH_MANAGER)
async def get_manager_recruitment_analytics(
    current_user: TokenData = Depends(get_current_user),
):
    """
    Retrieve recruitment analytics for Manager dashboard.
    Only Manager, HR and Admin users can access this endpoint.
    
    Provides comprehensive recruitment metrics including:
    - Job posting details and current status
    - Time-to-fill calculations  
    - Offer statistics (made, accepted, rejected)
    - Hiring completion data
    """
    try:
        data = await asyncio.to_thread(fetch_recruitment_analytics)
        return APIResponse.success(data=data, message="Recruitment analytics fetched successfully")
    except Exception as e:
        logger.error(f"Error fetching recruitment analytics: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)


# ==========================================================================
# MONTH-WISE STATS ENDPOINT - Optimized for Frontend Charts
# ==========================================================================

from datetime import date
from fastapi import Query
from modules.dashboards.manager.crud import get_month_wise_stats, get_top_jobs_filtered, get_hiring_funnel_filtered

@router.get("/month-wise-stats", status_code=status.HTTP_200_OK)
@require_permission(Permission.DASH_MANAGER)
async def get_month_wise_stats_endpoint(
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    current_user: TokenData = Depends(get_current_user)
):
    """
    Get month-wise application statistics for charts.
    
    Returns data grouped by month with:
    - total_applications
    - unique_applicants
    - applied, under_review, in_interview, offers, hired, rejected counts
    
    Perfect for frontend bar/line charts.
    """
    try:
        result = await get_month_wise_stats(start_date, end_date)
        return APIResponse.success(
            data={
                "months": result.data,
                "date_range": {
                    "start_date": str(start_date),
                    "end_date": str(end_date)
                }
            },
            message="Month-wise stats fetched successfully"
        )
    except Exception as e:
        logger.error(f"Error fetching month-wise stats: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)


# ==========================================================================
# TOP JOBS WITH DATE FILTER - Optimized with LIMIT
# ==========================================================================

@router.get("/top-jobs-filtered", status_code=status.HTTP_200_OK)
@require_permission(Permission.DASH_MANAGER)
async def get_top_jobs_filtered_endpoint(
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    limit: int = Query(10, ge=1, le=50, description="Number of top jobs to return"),
    current_user: TokenData = Depends(get_current_user)
):
    """
    Get top jobs with date filter and limit.
    More efficient than fetching all jobs - reduces server load.
    """
    try:
        result = await get_top_jobs_filtered(start_date, end_date, limit)
        return APIResponse.success(
            data={
                "jobs": result.data,
                "date_range": {
                    "start_date": str(start_date),
                    "end_date": str(end_date)
                },
                "limit": limit
            },
            message="Top jobs fetched successfully"
        )
    except Exception as e:
        logger.error(f"Error fetching top jobs filtered: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)


# ==========================================================================
# HIRING FUNNEL WITH DATE FILTER
# ==========================================================================

@router.get("/hiring-funnel-filtered", status_code=status.HTTP_200_OK)
@require_permission(Permission.DASH_MANAGER)
async def get_hiring_funnel_filtered_endpoint(
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    current_user: TokenData = Depends(get_current_user)
):
    """
    Get hiring funnel data with date filter.
    Returns application counts by status within the date range.
    """
    try:
        result = await get_hiring_funnel_filtered(start_date, end_date)
        return APIResponse.success(
            data={
                "funnel": result.data,
                "date_range": {
                    "start_date": str(start_date),
                    "end_date": str(end_date)
                }
            },
            message="Hiring funnel fetched successfully"
        )
    except Exception as e:
        logger.error(f"Error fetching hiring funnel filtered: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)