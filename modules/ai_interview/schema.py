from pydantic import BaseModel
from typing import List, Optional
from uuid import UUID

class CreateAiInterviewQuestionRequest(BaseModel):
    application_id: UUID
    interview_id: UUID                      # New field
    question: str
    answer: str
    answer_url: Optional[str] = None        # New optional field


class UpdateAiInterviewQuestionRequest(BaseModel):
    answer: str
    score: int


class AIInterviewQuestion(BaseModel):
    question: str
    difficulty: str

class RandomQuestionResponse(BaseModel):
    questions: List[AIInterviewQuestion]

# =========================================================

# schemas.py
from pydantic import BaseModel
from uuid import UUID
from datetime import datetime
from typing import Optional

class CreateInterviewAnswerRequest(BaseModel):
    application_id: UUID
    interview_id: UUID
    question: str

class InterviewAnswerResponse(BaseModel):
    id: UUID
    question: str
    difficulty: Optional[str] = None  # new field
    answer_transcription: Optional[str] = None
    answer_url: str
    answer_score: Optional[float] = None
    communication_score: Optional[float] = None
    ai_remarks: Optional[str] = None
    created_at: datetime
