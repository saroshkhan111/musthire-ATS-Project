from pydantic import BaseModel, Field, validator
from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum
import json

class ApplicationStatus(str, Enum):
    PENDING = "pending"
    SHORTLISTED = "shortlisted"
    INTERVIEW_SCHEDULED = "interview_scheduled"
    FINAL_INTERVIEWED = "final_interviewed"
    OFFER_SENT = "offer_sent"
    HIRED = "hired"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"



class PriorityEnum(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"

class CreateApplicationRequest(BaseModel):
    """Request body for creating a job application. Optional resume_id selects which CV to use; otherwise primary resume is used."""
    job_id: str
    cover_letter: Optional[str] = None
    resume_id: Optional[str] = None  # mh_candidate_resumes.id; if omitted, primary resume is used
    candidate_user_id: Optional[str] = None  # ONLY HR uses this

    class Config:
        json_schema_extra = {
            "example": {
                "job_id": "38f8cca9-6c47-4dcd-969f-74587bbaa49a",
                "cover_letter": "I am interested in this position.",
                "resume_id": "optional-uuid-of-resume",
                "candidate_user_id": "Not for candidates"
            }
        }


class CreateApplicationWithStatusRequest(BaseModel):
    """Create application and optionally add initial status/remark in one request."""
    job_id: str
    cover_letter: Optional[str] = None
    remark: Optional[str] = Field(
        None,
        min_length=0,
        description="Initial remark for the application status."
    )
    status_id: Optional[int] = Field(1, description="Initial status ID (default: 1).")


class UpdateApplicationRequest(BaseModel):
    status_id: Optional[int] = None
    cover_letter: Optional[str] = None
    # notes: Optional[str] = None
    priority: Optional[PriorityEnum] = None
    # rejection_stage: Optional[str] = None 
    recruiter_id: Optional[str] = None  

    class Config:
        json_schema_extra = {
            "example": {
                "status_id": 1,
                "priority": "High"
            }
        }

class ApplicationResponse(BaseModel):
    id: str
    job_id: str
    user_id: str
    status: str
    cover_letter: Optional[str]
    notes: Optional[str]
    score: Optional[int]
    created_at: datetime
    updated_at: datetime
    priority: Optional[PriorityEnum]
    match_level: Optional[str]
    matching_skills: Optional[List[str]]
    missing_skills: Optional[List[str]]
    recommendation: Optional[str]

    @validator("matching_skills", "missing_skills", pre=True)
    def parse_json_fields(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return []
        return v

    class Config:
        from_attributes = True

from pydantic import BaseModel, Field
from typing import Optional

class UpdateApplicationStatusRequest(BaseModel):
    """Request body for updating an application's status by application_id."""
    status_id: int = Field(..., description="New status ID from mh_status (e.g. 1=Application Received, 2=Under Review).")
    remark: Optional[str] = Field(
        None,
        min_length=0,
        description="Optional remark for the status change (stored in status history).",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "status_id": 2,
                "remark": "Moved to under review."
            }
        }


class PatchAppStatusRequest(BaseModel):
    """Request body for PATCH on a single mh_app_status row (by application_id and status record id)."""
    status_id: Optional[int] = Field(None, description="Status ID from mh_status.")
    remarks: Optional[str] = Field(
        None,
        min_length=0,
        description="Remark/comment for this status entry.",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "status_id": 2,
                "remarks": "Updated remark."
            }
        }


class HRRemarkCreate(BaseModel):
    remark: Optional[str] = Field(
        None,
        min_length=0,  # allows empty string
        description="Short comment about the candidate or interview."
    )
    status_id: Optional[int] = Field(1)

    send_rejection_email_flag: Optional[bool] = False
    candidate_feedback: Optional[str] = None
    

from datetime import datetime
from pydantic import BaseModel
from datetime import datetime

class HRRemarkOut(BaseModel):
    id: str
    application_id: str
    remark: str
    Status: str
    created_at: datetime
    created_by: str


class UpdateApplicationRequest(BaseModel):
    job_id: Optional[str] = None
    status_id: Optional[int] = None
    cover_letter: Optional[str] = None
    notes: Optional[str] = None
    score: Optional[int] = None
    progress: Optional[str] = None
    priority: Optional[PriorityEnum] = None
    match_level: Optional[str] = None
    matching_skills: Optional[List[str]] = None
    missing_skills: Optional[List[str]] = None
    recommendation: Optional[str] = None
    user_id: Optional[str] = None
    candidate_id: Optional[str] = None
    recruiter_id: Optional[str] = None
    candidate_resume_id: Optional[str] = None