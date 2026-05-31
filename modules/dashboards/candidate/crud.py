from dependencies.logger import logger
from db.postgresql import execute_db_action, async_execute_db_action
from core.schemas import ServiceResult

from modules.dashboards.candidate.model import (
    APPLICATION_STATUS,
    APPLICATION_TREND,
    OVERVIEW,
)


async def get_application_status_summary(user_id: str) -> ServiceResult:
    """
    Fetch application status summary for a given user, grouped by status.
    Returns data in structured JSON format.
    """
    logger.info(f"Fetching application status summary for user_id={user_id}")

    try:
        res = await async_execute_db_action(
            APPLICATION_STATUS,
            params=(str(user_id),),
            fetchall=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult,
        )

        # Check for DB execution success
        if not res.success:
            return res  # directly return the DB error result

        rows = res.data

        if not rows:
            return ServiceResult(
                success=True,
                message="No applications found for this user",
                data={"status_summary": [], "meta": {"last_updated": None}},
            )

        # Build response
        status_summary = []
        last_updated = rows[0].get("last_updated") if rows else None

        for row in rows:
            status_summary.append(
                {
                    # Use exact status text from database
                    "status": row.get("status", ""),
                    "count": row.get("count", 0),
                }
            )

        data = {
            "status_summary": status_summary,
            "meta": {"last_updated": last_updated},
        }

        return ServiceResult(
            success=True, message="Status summary fetched", data=data
        )

    except Exception as e:
        logger.error(f"Error fetching status summary: {e}")
        return ServiceResult(success=False, message=str(e))


# ======================================================================


async def get_application_trend(user_id: str) -> ServiceResult:
    """
    Fetch application trend (applications per month for the last 4 months) for a given user.
    Returns structured JSON data.
    """
    logger.info(f"Fetching application trend for user_id={user_id}")

    try:
        res = await async_execute_db_action(
            APPLICATION_TREND,
            params=(str(user_id),),
            fetchall=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult,
        )

        # Check for DB execution success
        if not res.success:
            return res  # return DB error

        rows = res.data

        if not rows:
            return ServiceResult(
                success=True,
                message="No application trend data found for this user",
                data={
                    "trend": [],
                    "meta": {
                        "period": "last_4_months",
                        "last_updated": None,
                    },
                },
            )

        # Parse data
        trend = [
            {
                "month": row.get("month"),
                "applications": row.get("applications", 0),
            }
            for row in rows
        ]

        # Meta info (use first row for timestamps)
        meta = {
            "period": rows[0].get("period", "last_4_months"),
            "last_updated": rows[0].get("last_updated"),
        }

        data = {"trend": trend, "meta": meta}

        return ServiceResult(
            success=True, message="Application trend fetched", data=data
        )

    except Exception as e:
        logger.error(f"Error fetching application trend: {e}")
        return ServiceResult(success=False, message=str(e))


# ====================================================================================


async def get_candidate_overview(user_id: str) -> ServiceResult:
    """
    Fetch candidate dashboard overview data including:
    total applications, active applications, interviews,
    and response rate with month-over-month trends.
    """
    logger.info(f"Fetching candidate overview for user_id={user_id}")

    try:
        res = await async_execute_db_action(
            OVERVIEW,
            params=(str(user_id), str(user_id)),  # 2 parameters!
            fetchone=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult,
        )

        # Handle database execution result
        if not res.success:
            return res

        row = res.data

        if not row:
            return ServiceResult(
                success=True,
                message="No overview data available for this user",
                data=None,
            )

        # Build structured JSON response
        data = {
            "total_applications": {
                "count": row.get("total_applications", 0),
                "change_percent": row.get(
                    "total_applications_change_percent", 0
                ),
                "trend": row.get("total_applications_trend", "neutral"),
                "comparison_period": row.get("comparison_period"),
            },
            "active_applications": {
                "count": row.get("active_applications", 0),
                "change_percent": row.get(
                    "active_applications_change_percent", 0
                ),
                "trend": row.get("active_applications_trend", "neutral"),
                "comparison_period": row.get("comparison_period"),
            },
            "interviews": {
                "count": row.get("interviews", 0),
                "change_percent": row.get("interviews_change_percent", 0),
                "trend": row.get("interviews_trend", "neutral"),
                "comparison_period": row.get("comparison_period"),
            },
            "response_rate": {
                "value": row.get("response_rate", 0),
                "change_percent": row.get(
                    "response_rate_change_percent", 0
                ),
                "trend": row.get("response_rate_trend", "neutral"),
                "comparison_period": row.get("comparison_period"),
            },
            "meta": {
                "period": row.get("period", "monthly"),
                "last_updated": row.get("last_updated"),
            },
        }

        return ServiceResult(
            success=True,
            message="Overview fetched successfully",
            data=data,
        )

    except Exception as e:
        logger.error(f"Error fetching candidate overview: {e}")
        return ServiceResult(success=False, message=str(e))
