"""
LinkedIn routes — promote jobs via LinkedIn UGC Posts API.
"""
from fastapi import APIRouter, Depends

from core.responses import ErrorMessage, NotFoundError, ValidationError
from modules.auth.dependencies import check_permission, get_current_user
from modules.linkedin.schemas import PublishJobToLinkedInRequest
from modules.linkedin.service import publish_job_as_ugc_post

router = APIRouter(prefix="/linkedin", tags=["linkedin"])


@router.post("/publish-job")
async def publish_job_to_linkedin(
    body: PublishJobToLinkedInRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Create a LinkedIn post (article-style link + commentary) for a job.

    Loads the job from the database (description, responsibilities, skills,
    benefits, salary, etc.) and builds the LinkedIn post from that data.

    Apply URL is built automatically from `LINKEDIN_JOB_URL_TEMPLATE` or
    `{FRONTEND_URLS[0]}/jobs/{job_id}`.

    Configure `LINKEDIN_ACCESS_TOKEN` and `LINKEDIN_AUTHOR_URN`.

    **LinkedIn setup**
    - Company page: author URN `urn:li:organization:{id}`, scope **w_organization_social**
    - Personal profile: `urn:li:person:{id}`, scope **w_member_social**
    """
    check_permission(current_user, "jobs", "update")

    result = await publish_job_as_ugc_post(body.job_id)

    if not result.success:
        if "not found" in (result.message or "").lower():
            raise NotFoundError(ErrorMessage.JOB_NOT_FOUND)
        raise ValidationError(result.message or ErrorMessage.INVALID_INPUT)

    return {"success": True, "message": result.message, "data": result.data}
