from typing import List, Optional
from enum import Enum
from pydantic import BaseModel, EmailStr, Field, validator
from datetime import datetime
from fastapi import UploadFile
from typing import List, Optional, Dict, Any

class CandidateJoiningAvailability(str, Enum):
    IMMEDIATELY = "immediately"
    ONE_WEEK = "1 week"
    TWO_WEEKS = "2 weeks"
    ONE_MONTH = "1 month"
    MORE_THAN_ONE_MONTH = "more than 1 month"

class CreateCandidateRequest(BaseModel):

    first_name:str
    last_name:str
    email:EmailStr
    user_id: Optional[str] = Field(
        default=None,
        description=(
            "Ignored for candidate accounts (profile is always tied to the logged-in user). "
            "Admin/HR/manager may set this to another user's UUID when creating their profile "
            "(requires permission to create candidates for others)."
        ),
    )
    phone:Optional[str]= None
    address:Optional[str]= None
    current_position:str
    years_experience:int
    stack:Optional[List[str]]= None
    skills:List[str]
    linkedin_url:Optional[str]
    summary:Optional[str]= None
    expected_salary: Optional[str] = None
    last_education:Optional[str]= None
    joining_availability:CandidateJoiningAvailability=CandidateJoiningAvailability.IMMEDIATELY
    resume_url: Optional[str] = None
    resume_extracted_data: Optional[Dict[str, Any]] = None
    resume_file_name: Optional[str] = Field(
        default=None,
        description="Same filename the user chose on their device (e.g. from file input). Send with resume_url if the resume row is not in DB yet.",
    )
    metadata: Optional[dict] = None


class UpdateCandidateRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    current_position: Optional[str] = None
    years_experience: Optional[int] = None
    stack: Optional[List[str]] = None
    skills: Optional[List[str]] = None
    linkedin_url: Optional[str] = None
    summary: Optional[str] = None   
    expected_salary: Optional[str] = None
    last_education: Optional[str] = None 
    joining_availability: Optional[str] = None
    resume_url: Optional[str] = None
    primary_resume_id: Optional[str] = None  # Set which resume is primary (mh_candidate_resumes.id)
    metadata: Optional[Dict[str, Any]] = None

    @validator("email")
    def allow_test_domain(cls, v):
        if v is None:
            return v
        if "@" not in v:
            raise ValueError("Invalid email format")
        # now allows any domain including .test
        return v

    class Config:
        extra = "forbid"


class ResumeUpload(BaseModel):
    file: UploadFile
    user_id: str

