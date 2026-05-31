from typing import List, Optional
from pydantic import BaseModel, Field


class RecommendationRequest(BaseModel):
    """Request body for candidate-job recommendations."""
    job_id: str = Field(..., description="Job UUID to match candidates against")
    candidate_ids: Optional[List[str]] = Field(
        default=None,
        description="Optional list of candidate UUIDs. If omitted, all non-deleted candidates are considered."
    )


class ScoreBreakdown(BaseModel):
    """Score breakdown: 30% stack, 30% experience, 40% skills; +1%% if experience exceeds job."""
    stack_score_pct: float = Field(..., description="Stack match score (max 30%)")
    experience_score_pct: float = Field(..., description="Experience match score (max 30%)")
    skills_score_pct: float = Field(..., description="Skills match score (max 40%)")
    experience_bonus_pct: float = Field(default=0.0, description="+1% when candidate experience exceeds job requirement")
    total_score_pct: float = Field(..., description="Total recommendation score (0-100+, max 101 with bonus)")


class CandidateRecommendation(BaseModel):
    """One candidate's recommendation result for a job."""
    candidate_id: str
    candidate_name: str
    job_id: str
    job_title: str
    score_breakdown: ScoreBreakdown
    experience_exceeds_job: bool = Field(
        ...,
        description="True when candidate years of experience exceed job requirement (earns +1% bonus)"
    )


class RecommendationResponse(BaseModel):
    """List of candidate recommendations for a job, sorted by total score descending."""
    job_id: str
    job_title: str
    recommendations: List[CandidateRecommendation]
