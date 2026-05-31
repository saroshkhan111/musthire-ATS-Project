from datetime import datetime
from enum import Enum
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field

class JobStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    CLOSED = "closed"
    DRAFT = "draft"


class JobType(str, Enum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    TEMPORARY = "temporary"


class ExperienceLevel(str, Enum):
    ENTRY = "entry"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    EXECUTIVE = "executive"


class WorkMode(str, Enum):
    ONSITE = "onsite"
    REMOTE = "remote"
    HYBRID = "hybrid"


class GetJobs(BaseModel):
    skip: int = 0
    limit: int = 10
    search: Optional[str] = None
    job_type: Optional[JobType] = None
    job_status: Optional[JobStatus] = None



class JobBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=1)
    responsibilities: List[str] = Field(default_factory=list)
    benefits: List[str] = Field(default_factory=list)
    required_skills: List[str] = Field(default_factory=list)
    education_requirements: Optional[str] = None
    department_id: Optional[int] = None
    category_id: Optional[int] = None
    location: str = Field(..., min_length=1, max_length=255)
    job_type: JobType = JobType.FULL_TIME
    experience_level: ExperienceLevel = ExperienceLevel.ENTRY
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    salary_currency: str = Field(default="USD", max_length=3)
    work_mode: WorkMode = WorkMode.REMOTE
    application_deadline: Optional[datetime] = None
    max_applications: Optional[int] = None

    # Add these two optional fields
    is_featured: Optional[bool] = True
    # is_trending: Optional[bool] = False


class CreateJobRequest(JobBase):
    status: JobStatus = JobStatus.ACTIVE

class UpdateJobRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    responsibilities: Optional[List[str]] = None
    benefits: Optional[List[str]] = None
    required_skills: Optional[List[str]] = None
    education_requirements: Optional[str] = None
    department_id: Optional[int] = None
    category_id: Optional[int] = None
    location: Optional[str] = None
    job_type: Optional[JobType] = None
    experience_level: Optional[ExperienceLevel] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    salary_currency: Optional[str] = None
    work_mode: Optional[WorkMode] = None
    application_deadline: Optional[datetime] = None
    max_applications: Optional[int] = None
    status: Optional[JobStatus] = None

    # add these two
    is_featured: Optional[bool] = None
    # is_trending: Optional[bool] = None



class JobResponse(JobBase):
    id: UUID
    status: JobStatus
    created_by: int
    updated_by: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    department_name: Optional[str] = None
    department_description: Optional[str] = None

    
    class Config:  # <-- keep this if you're on Pydantic v1
        from_attributes = True


class JobListResponse(BaseModel):
    jobs: List[JobResponse]
    total: int
    skip: int
    limit: int


# ---------------------------------------------------------------------
class FreeTextJDRequest(BaseModel):
    """
    Example:
    {
        "text": "I want a Python Developer",
        "language": "en",
        "save": true
    }
    """
    text: str = Field(..., min_length=1, json_schema_extra={"example": "I want a Python developer"})
    language: str = Field("en", json_schema_extra={"example": "en"})
    save: bool = False


class UpdateAiInterviewQuestionsRequest(BaseModel):
    ai_interview_questions: List[str] = Field(default_factory=list)