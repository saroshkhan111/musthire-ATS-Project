from typing import Optional, List
from datetime import datetime, timedelta
from fastapi import HTTPException,status
from core.responses import ErrorMessage
from .model import (
    GET_TOP_JOBS,
    GET_DASHBOARD_SUMMARY_QUERY,
    GET_HIRING_FUNNEL_SUMMARY_QUERY,
    RECENT_APPLICATION
)
from dependencies.logger import logger
from db.postgresql import execute_db_action, async_execute_db_action
from core.schemas import ServiceResult


# =================================================================================



async def get_top_jobs() -> ServiceResult:
    """
    Fetch top jobs with application, interview, offer, and hire statistics.
    """
    logger.info("Fetching top job statistics...")

    res = await async_execute_db_action(
        GET_TOP_JOBS,
        fetchall=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if not res.success:
        logger.error(f"Database error fetching top jobs: {res.message}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=ErrorMessage.DATABASE_ERROR)

    logger.info(f"Fetched {len(res.data)} top job records successfully.")
    return ServiceResult(success=True, message="Top jobs retrieved successfully", data=res.data)




# =============================================================================================



async def get_dashboard_summary_data() -> ServiceResult:
    """
    Fetch overall dashboard summary statistics and return them in
    structured JSON format for the API response.
    """
    logger.info("Fetching dashboard summary data...")

    res = await async_execute_db_action(
        GET_DASHBOARD_SUMMARY_QUERY,
        fetchone=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if not res.success:
        logger.error(f"Database error fetching dashboard summary: {res.message}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorMessage.DATABASE_ERROR
        )

    row = res.data  # This should be a dict from the DB cursor (psycopg2 or asyncpg)
    logger.info(f"Raw dashboard summary row: {row}")

    #Build structured JSON in Python
    dashboard_data = {
        "total_applicants": {
            "count": row.get("total_applicants"),
            "change_percent": row.get("total_applicants_change_percent"),
            "trend": row.get("total_applicants_trend"),
            "comparison_period": "last_month"
        },
        "active_jobs": {
            "count": row.get("active_jobs"),
            "status": "currently_hiring"
        },
        "total_applications": {
            "count": row.get("total_applications"),
            "change_percent": row.get("total_applications_change_percent"),
            "trend": row.get("total_applications_trend"),
            "comparison_period": "last_month"
        },
        "hired_this_month": {
            "count": row.get("hired_this_month"),
            "change_percent": row.get("hired_change_percent"),
            "trend": row.get("hired_trend"),
            "comparison_period": "last_month"
        }
    }

    logger.info("Dashboard summary formatted successfully.")

    return ServiceResult(
        success=True,
        message="Dashboard summary retrieved successfully",
        data=dashboard_data
    )


# ==================================================================================

async def get_hiring_funnel_summary() -> ServiceResult:
    """
    Fetch hiring funnel summary (applications, screening, interview, offer, hired).
    """
    logger.info("Fetching hiring funnel summary data...")

    res = await async_execute_db_action(
        GET_HIRING_FUNNEL_SUMMARY_QUERY,
        fetchone=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if not res.success:
        logger.error(f"Database error fetching hiring funnel summary: {res.message}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorMessage.DATABASE_ERROR
        )

    logger.info("Hiring funnel summary fetched successfully.")

    funnel_data = res.data.get("funnel_summary", {}) if isinstance(res.data, dict) else res.data

    #Convert dict to list
    funnel_list = [
        {"stage": stage.capitalize(), "count": values["count"], "percentage": values["percentage"]}
        for stage, values in funnel_data.items()
    ]

    return ServiceResult(
        success=True,
        message="Hiring funnel summary retrieved successfully",
        data=funnel_list
    )


# ==============================================================================


async def recent_application() -> ServiceResult:
    """
    Fetch hiring funnel summary (applications, screening, interview, offer, hired).
    """
    logger.info("Fetching hiring funnel summary data...")

    res = await async_execute_db_action(
        RECENT_APPLICATION,
        fetchall=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if not res.success:
        logger.error(f"Database error fetching hiring funnel summary: {res.message}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorMessage.DATABASE_ERROR
        )

    logger.info("Hiring funnel summary fetched successfully.")
    return ServiceResult(
        success=True,
        message="Hiring funnel summary retrieved successfully",
        data=res.data
    )
# ============================================
# RECRUITMENT ANALYTICS
# ============================================

from db.postgresql import get_recruitment_analytics_data
import logging

logger = logging.getLogger(__name__)


def fetch_recruitment_analytics():
    """
    Fetch recruitment analytics data for HR dashboard.
    
    Returns complete analytics including:
    - Job details
    - Time to fill metrics
    - Offer statistics
    - Hiring status
    
    Returns:
        list: Analytics data as list of dictionaries
    """
    try:
        data = get_recruitment_analytics_data()
        
        if not data:
            logger.info("No recruitment analytics data found")
            return []
        
        logger.info(f"Successfully fetched {len(data)} analytics records")
        return data
        
    except Exception as e:
        logger.error(f"Error in fetch_recruitment_analytics: {e}")
        raise




    # ==============================================================

from .model import querry
async def get_dashboard_stats(start_date, end_date) -> ServiceResult:
    logger.info("Fetching HR dashboard stats...")

    params = {
        "start_date": start_date,
        "end_date": end_date
    }

    res = await async_execute_db_action(
        querry,
        params=params,
        fetchone=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if not res.success:
        logger.error(f"Dashboard query failed: {res.message}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorMessage.DATABASE_ERROR
        )

    logger.info("HR dashboard stats fetched successfully")

    return ServiceResult(
        success=True,
        message="Dashboard data retrieved successfully",
        data=res.data
    )




