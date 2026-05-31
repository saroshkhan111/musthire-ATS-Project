from typing import Optional, List
from datetime import datetime, timedelta
from fastapi import HTTPException,status
from .model import (
    KPIS_QUERY,
    SUMMARY_QUERY,
    JOB_WISE_QUERY,
    RECRUITER_WISE_QUERY,
    RECRUITERS_PERFORMANCE
)
from dependencies.logger import logger
from db.postgresql import execute_db_action, async_execute_db_action
from core.schemas import ServiceResult


# =================================================================================



async def get_job_analytics(start_date, end_date) -> ServiceResult:
    """
    Fetch job-wise application analytics with date filter.
    """
    logger.info(f"Fetching job-wise analytics from {start_date} to {end_date}")

    try:
        params = {"start_date": start_date, "end_date": end_date}

        result = await async_execute_db_action(
            JOB_WISE_QUERY,
            params=params,
            fetchall=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult,
        )

        if not result.success:
            logger.error(f"Failed to fetch job analytics: {result.message}")
            return result

        rows = result.data or []

        if not rows:
            return ServiceResult(
                success=True,
                message="No job analytics data found",
                data={"jobs": [], "meta": {"total_jobs": 0}},
            )

        data = {"jobs": rows, "meta": {"total_jobs": len(rows)}}

        return ServiceResult(
            success=True,
            message="Job analytics fetched successfully",
            data=data
        )

    except Exception as e:
        logger.error(f"Error fetching job analytics: {str(e)}", exc_info=True)
        return ServiceResult(success=False, message=str(e))



        
async def get_recruiter_analytics(start_date, end_date) -> ServiceResult:
    """
    Fetch recruiter-wise application analytics with date filter.
    """
    logger.info(f"Fetching recruiter-wise analytics from {start_date} to {end_date}")

    try:
        params = {"start_date": start_date, "end_date": end_date}

        result = await async_execute_db_action(
            RECRUITER_WISE_QUERY,
            params=params,
            fetchall=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult,
        )

        if not result.success:
            logger.error(f"Failed to fetch recruiter analytics: {result.message}")
            return result

        rows = result.data or []

        if not rows:
            return ServiceResult(
                success=True,
                message="No recruiter analytics data found",
                data={"recruiters": [], "meta": {"total_recruiters": 0}},
            )

        data = {"recruiters": rows, "meta": {"total_recruiters": len(rows)}}

        return ServiceResult(
            success=True,
            message="Recruiter analytics fetched successfully",
            data=data
        )

    except Exception as e:
        logger.error(f"Error fetching recruiter analytics: {str(e)}", exc_info=True)
        return ServiceResult(success=False, message=str(e))



async def get_recruiter_summary(start_date, end_date) -> ServiceResult:
    """
    Fetch summary analytics with date filter.
    """
    logger.info(f"Fetching summary analytics from {start_date} to {end_date}")

    try:
        params = {"start_date": start_date, "end_date": end_date}

        res = await async_execute_db_action(
            SUMMARY_QUERY,
            params=params,
            fetchall=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult,
        )

        if not res.success:
            return res

        rows = res.data or []

        if not rows:
            return ServiceResult(
                success=True,
                message="No summary data found",
                data={},
            )

        summary_data = rows[0] if rows else {}
        
        return ServiceResult(success=True, message="Summary fetched", data=summary_data)

    except Exception as e:
        logger.error(f"Error fetching summary: {e}", exc_info=True)
        return ServiceResult(success=False, message=str(e))



async def get_kpis_analytics(start_date, end_date) -> ServiceResult:
    """
    Fetch KPI analytics with date filter.
    """
    logger.info(f"Fetching KPI analytics from {start_date} to {end_date}")

    try:
        params = {"start_date": start_date, "end_date": end_date}

        result = await async_execute_db_action(
            KPIS_QUERY,
            params=params,
            fetchall=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult,
        )

        if not result.success:
            logger.error(f"Failed to fetch KPI analytics: {result.message}")
            return result

        rows = result.data or []

        if not rows:
            return ServiceResult(
                success=True,
                message="No KPI analytics data found",
                data={"kpis": [], "meta": {"total_recruiters": 0}},
            )

        data = {"kpis": rows, "meta": {"total_recruiters": len(rows)}}

        return ServiceResult(success=True, message="KPI analytics fetched successfully", data=data)

    except Exception as e:
        logger.error(f"Error fetching KPI analytics: {str(e)}", exc_info=True)
        return ServiceResult(success=False, message=str(e))


from modules.dashboards.manager.model import RECRUITERS_PERFORMANCE

async def get_recruiters_performance() -> ServiceResult:
    """
    Fetch all recruiters performance.
    Returns recruiter funnel metrics (total applications, hired, rejected, etc.)
    """
    logger.info("Fetching all recruiters performance")
    try:
        res = await async_execute_db_action(
            RECRUITERS_PERFORMANCE,
            fetchall=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult,
        )
        # Check if DB query succeeded
        if not res.success:
            return res
        rows = res.data or []
        if not rows:
            return ServiceResult(
                success=True,
                message="No recruiters performance data found",
                data={"recruiters": [], "meta": {"total_recruiters": 0}},
            )
        # Format output
        recruiter_performance_data = [
            {
                "recruiter": row.get("recruiter"),
                "no_of_leads": row.get("no_of_leads", 0),
                "hr_screening": row.get("hr_screening", 0),
                "passed_assessment": row.get("passed_assessment", 0),
                "technical_interview_stage": row.get("technical_interview_stage", 0),
                "potential_for_future_roles": row.get("potential_for_future_roles", 0),
                "no_of_offer_sent": row.get("no_of_offer_sent", 0),
                "no_of_offer_acceptance": row.get("no_of_offer_acceptance", 0),
                "no_of_offer_rejected": row.get("no_of_offer_rejected", 0),
            }
            for row in rows
        ]
        meta = {"total_recruiters": len(recruiter_performance_data)}
        data = {"recruiters": recruiter_performance_data, "meta": meta}
        return ServiceResult(success=True, message="Recruiters Performance fetched", data=data)
    except Exception as e:
        logger.error(f"Error fetching Recruiters Performance: {e}", exc_info=True)
        return ServiceResult(success=False, message=str(e))








    # ============================================
# RECRUITMENT ANALYTICS
# ============================================

from db.postgresql import get_recruitment_analytics_data
import logging

logger = logging.getLogger(__name__)


def fetch_recruitment_analytics():
    """
    Fetch recruitment analytics data for Manager dashboard.
    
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


# ==========================================================================
# MONTH-WISE STATS - Optimized for Frontend Charts
# ==========================================================================

from .model import MONTH_WISE_STATS_QUERY, GET_TOP_JOBS_FILTERED, GET_HIRING_FUNNEL_FILTERED
from core.responses import ErrorMessage

async def get_month_wise_stats(start_date, end_date) -> ServiceResult:
    """
    Fetch month-wise application statistics for charts.
    Returns data grouped by month with counts for each status.
    """
    logger.info(f"Fetching month-wise stats from {start_date} to {end_date}...")

    params = {
        "start_date": start_date,
        "end_date": end_date
    }

    res = await async_execute_db_action(
        MONTH_WISE_STATS_QUERY,
        params=params,
        fetchall=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if not res.success:
        logger.error(f"Month-wise stats query failed: {res.message}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorMessage.DATABASE_ERROR
        )

    logger.info(f"Fetched {len(res.data)} months of data successfully")

    return ServiceResult(
        success=True,
        message="Month-wise stats retrieved successfully",
        data=res.data
    )


# ==========================================================================
# TOP JOBS WITH DATE FILTER
# ==========================================================================

async def get_top_jobs_filtered(start_date, end_date, limit: int = 10) -> ServiceResult:
    """
    Fetch top jobs with date filter and limit for better performance.
    """
    logger.info(f"Fetching top {limit} jobs from {start_date} to {end_date}...")

    params = {
        "start_date": start_date,
        "end_date": end_date,
        "limit": limit
    }

    res = await async_execute_db_action(
        GET_TOP_JOBS_FILTERED,
        params=params,
        fetchall=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if not res.success:
        logger.error(f"Top jobs filtered query failed: {res.message}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorMessage.DATABASE_ERROR
        )

    logger.info(f"Fetched {len(res.data)} top jobs successfully")

    return ServiceResult(
        success=True,
        message="Top jobs retrieved successfully",
        data=res.data
    )


# ==========================================================================
# HIRING FUNNEL WITH DATE FILTER
# ==========================================================================

async def get_hiring_funnel_filtered(start_date, end_date) -> ServiceResult:
    """
    Fetch hiring funnel data with date filter for better performance.
    """
    logger.info(f"Fetching hiring funnel from {start_date} to {end_date}...")

    params = {
        "start_date": start_date,
        "end_date": end_date
    }

    res = await async_execute_db_action(
        GET_HIRING_FUNNEL_FILTERED,
        params=params,
        fetchone=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if not res.success:
        logger.error(f"Hiring funnel filtered query failed: {res.message}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorMessage.DATABASE_ERROR
        )

    logger.info("Hiring funnel data fetched successfully")

    return ServiceResult(
        success=True,
        message="Hiring funnel retrieved successfully",
        data=res.data.get("funnel_data", {}) if res.data else {}
    )