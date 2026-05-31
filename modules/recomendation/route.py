import re
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Path

from core.schemas import ServiceResult
from .crud import get_recommendations

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])

# UUID pattern for path/query validation
UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


@router.post(
    "/{job_id}",
    response_model=None,
    responses={
        200: {"description": "Recommendations for the job (30% stack, 30% experience, 40% skills; +1% if experience exceeds job)"},
        404: {"description": "Job not found"},
    },
)
async def get_recommendations_for_job(
    job_id: str = Path(..., description="Job UUID to get recommendations for (e.g. 550e8400-e29b-41d4-a716-446655440000)"),
    candidate_ids: Optional[List[str]] = None,
):
    """
    Get candidate recommendations for a **job by job ID**.

    **job_id** must be a valid UUID (e.g. `550e8400-e29b-41d4-a716-446655440000`). Do not use placeholder values like "string".

    **Input:** `job_id` in the URL path (the job you want recommendations for).

    **Optional:** `candidate_ids` as query params to limit which candidates are scored; if omitted, all non-deleted candidates are considered.

    **Scoring:**
    - **30%** Stack match (candidate stack vs job description, responsibilities, required skills)
    - **30%** Experience match (candidate years vs job experience level). Full 30% when candidate meets or exceeds job requirement.
    - **40%** Skills match (candidate skills vs job description, responsibilities, required skills)
    - **+1%** bonus when candidate experience exceeds the job requirement.

    Returns candidates sorted by total score (descending).
    """
    if not UUID_PATTERN.match(job_id.strip()):
        raise HTTPException(
            status_code=400,
            detail='job_id must be a valid UUID (e.g. 550e8400-e29b-41d4-a716-446655440000). Do not use "string".',
        )
    result = await get_recommendations(job_id=job_id, candidate_ids=candidate_ids)
    if not result.success:
        if getattr(result, "status_code", None) == 404:
            raise HTTPException(status_code=404, detail=result.message)
        raise HTTPException(status_code=400, detail=result.message)
    return ServiceResult(success=True, message=result.message, data=result.data)
