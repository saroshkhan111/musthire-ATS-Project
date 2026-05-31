"""Data access for AI interview HTML/PDF reports."""
from __future__ import annotations

from typing import Any, Optional

from core.schemas import ServiceResult
from db.postgresql import async_execute_db_action
from modules.ai_interview.crud import get_interview_scores

from .models import FETCH_REPORT_CONTEXT_SQL, VERIFY_INTERVIEW_APPLICATION_SQL

EMPTY_SCORES: dict[str, Any] = {
    "total_weighted_score": 0,
    "communication_score": 0,
    "weighted_percentage_out_of_90": 0,
    "communication_percentage_out_of_10": 0,
    "total_percentage_out_of_100": 0,
    "answers": [],
}


async def verify_interview_for_application(application_id: str, interview_id: str) -> bool:
    res = await async_execute_db_action(
        VERIFY_INTERVIEW_APPLICATION_SQL,
        (interview_id, application_id),
        fetchone=True,
        ServiceResult=ServiceResult,
    )
    return bool(res.success and res.data)


async def fetch_report_context(application_id: str) -> dict:
    res = await async_execute_db_action(
        FETCH_REPORT_CONTEXT_SQL,
        (application_id,),
        fetchone=True,
        ServiceResult=ServiceResult,
    )
    if not res.success or not res.data:
        return {}
    row = res.data
    return {
        "candidate_name": row.get("candidate_name"),
        "job_title": row.get("job_title"),
    }


async def load_interview_report_data(
    application_id: str,
    interview_id: str,
) -> tuple[dict[str, Any], dict[str, Optional[str]]]:
    if not await verify_interview_for_application(application_id, interview_id):
        return EMPTY_SCORES.copy(), {}

    scores_result = await get_interview_scores(application_id, interview_id)
    scores_data = (
        scores_result.data
        if scores_result.success and scores_result.data
        else EMPTY_SCORES.copy()
    )
    context = await fetch_report_context(application_id)
    return scores_data, context
