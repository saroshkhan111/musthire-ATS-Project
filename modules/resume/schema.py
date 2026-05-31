from pydantic import BaseModel
from typing import Optional, List


class CompareResumeWithJobDescription(BaseModel):
    resume_url: str
    job_id: str


class ResumeExtractedData(BaseModel):
    """Schema for extracted resume data returned by GET /resumes/{resume_id}/extracted-data"""
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    current_position: Optional[str] = None
    years_experience: Optional[str] = None
    stack: Optional[List[str]] = None
    skills: Optional[List[str]] = None
    linkedin_url: Optional[str] = None
    summary: Optional[str] = None
    last_education: Optional[str] = None
    meta_data: Optional[str] = None


class ExtractedDataResponse(BaseModel):
    """Full response schema for extracted data endpoint"""
    resume_id: str
    candidate_id: str
    user_id: str
    extracted_data: ResumeExtractedData
    created_at: Optional[str] = None


class UpdateResumeMetaRequest(BaseModel):
    name: Optional[str] = None
    target_job_title: Optional[str] = None

    class Config:
        extra = "forbid"
