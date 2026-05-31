from typing import List, Optional, Any
from pydantic import EmailStr, BaseModel
from enum import Enum
from typing_extensions import Annotated, TypedDict
from pydantic import Field

class CandidateJoiningAvailability(str, Enum):
    IMMEDIATELY = "immediately"
    ONE_WEEK = "1 week"
    TWO_WEEKS = "2 weeks"
    ONE_MONTH = "1 month"
    MORE_THAN_ONE_MONTH = "more than 1 month"

class CandidateBase(TypedDict):
    first_name:str= Optional[Annotated[str, Field(description="candidate's first name")]]
    last_name:str= Optional[Annotated[str, Field(description="candidate's last name")]]
    email:str= Optional[Annotated[str, Field(description="candidate's email")]]
    phone:Optional[str]= Optional[Annotated[str, Field(description="candidate's phone number")]]
    address:Optional[str]= Optional[Annotated[str, Field(description="candidate's address")]]
    current_position:Optional[str]= Optional[Annotated[str, Field(description="candidate's current position")]]
    years_experience:Optional[int]= Optional[Annotated[int, Field(description="candidate's years of experience")]]
    stack:Optional[list[str]]= Optional[Annotated[list[str], Field(description="candidate's stack")]]
    skills:Optional[list[str]]= Optional[Annotated[list[str], Field(description="candidate's skills")]]
    linkedin_url:Optional[str]= Optional[Annotated[str, Field(description="candidate's linkedin url")]]
    summary:Optional[str]= Optional[Annotated[str, Field(description="candidate's summary")]]
    last_education:Optional[str]= Optional[Annotated[str, Field(description="candidate's last education")]]
    resume_url:Optional[str]= Optional[Annotated[str, Field(description="candidate's resume url")]]
    meta_data:Optional[str]= Optional[Annotated[str, Field(description="JSON string containing all information about candidate with summerize profile")]]
    
class CompareResumeWithJD(TypedDict):
    score:Optional[int]= Optional[Annotated[int, Field(description="score of the resume with the job description")]]
    matching_skills:Optional[list[str]]= Optional[Annotated[list[str], Field(description="matching skills of the resume with the job description")]]
    missing_skills:Optional[list[str]]= Optional[Annotated[list[str], Field(description="missing skills of the resume with the job description")]]
    recommendation:Optional[str]= Optional[Annotated[str, Field(description="recommendation for the candidate")]]


class AIInterviewQuestionItem(TypedDict):
    question: str
    difficulty: str  # easy, medium, difficult


class AIInterviewQuestions(TypedDict):
    interview_questions: List[AIInterviewQuestionItem]


class ScoredQuestion(BaseModel):
    question: str
    answer: str
    score: float
    ai_remarks: str

class AIScoredAnswers(BaseModel):
    results: List[ScoredQuestion]




from typing import Optional
from pydantic import BaseModel


class InterviewAnswerResponse(BaseModel):
    question: str
    answer_transcription: Optional[str] = None
    answer_score: Optional[float] = None
    communication_score: Optional[float] = None
    ai_remarks: Optional[str] = None
