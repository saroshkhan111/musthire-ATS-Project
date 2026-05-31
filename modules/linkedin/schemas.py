from pydantic import BaseModel, Field


class PublishJobToLinkedInRequest(BaseModel):
    """Promote a Must Hire job on LinkedIn via UGC Post (link + commentary)."""

    job_id: str = Field(..., description="UUID of the job in mh_jobs")
