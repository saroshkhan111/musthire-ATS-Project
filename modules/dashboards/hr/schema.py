from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime

class DashboardMetrics(BaseModel):
    """Dashboard key metrics"""
    total_candidates: int 
    active_jobs: int
    total_applications: int
    hired_this_month: int
    applicants_change_percent: float
    applications_change_percent: float
    hired_change_percent: float

class HiringFunnelStage(BaseModel):
    """Individual stage in the hiring funnel"""
    stage: str
    count: int
    percentage: float

class HiringFunnel(BaseModel):
    """Hiring funnel data"""
    applications: HiringFunnelStage
    screening: HiringFunnelStage
    interview: HiringFunnelStage
    offer: HiringFunnelStage
    hired: HiringFunnelStage

class TopPerformingJob(BaseModel):
    """Top performing job data"""
    job_title: str
    department: Optional[str] = None
    applications_count: int
    interviews_count: int
    offers_count: int

class CandidateDashboardResponse(BaseModel):
    """Complete candidate dashboard response"""
    metrics: DashboardMetrics
    hiring_funnel: HiringFunnel
    top_performing_jobs: List[TopPerformingJob]
    last_updated: datetime

class DashboardFilters(BaseModel):
    """Optional filters for dashboard data"""
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    department: Optional[str] = None
    job_type: Optional[str] = None

# ============================================
# RECRUITMENT ANALYTICS SCHEMAS
# ============================================

from pydantic import BaseModel, UUID4
from typing import Optional
from datetime import datetime


class RecruitmentAnalyticsItem(BaseModel):
    """
    Recruitment analytics for a single job.
    Data for one row in the HR dashboard.
    """
    job_id: UUID4
    role: str
    requisition_request_date: datetime
    date_filled: Optional[datetime] = None  
    time_to_fill_days: Optional[int] = None 
    total_offer_made: int
    total_hired: int
    offer_accepted: int
    offer_rejected: int
    tags: str  # 'active' or 'closed'
    
    class Config:
        from_attributes = True  
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }


class RecruitmentAnalyticsResponse(BaseModel):
    """
    The complete response that will be sent to the frontend.
    Includes success and error handling.
    """
    success: bool
    message: str
    data: list[RecruitmentAnalyticsItem]
    total_count: int  # Total number of jobs
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Data fetched successfully",
                "data": [
                    {
                        "job_id": "69908403-cf84-40a3-8ae4-bd077e93b892",
                        "role": "Backend Developer",
                        "requisition_request_date": "2025-12-10T10:00:00",
                        "date_filled": "2025-12-11T15:30:00",
                        "time_to_fill_days": 1,
                        "total_offer_made": 3,
                        "total_hired": 1,
                        "offer_accepted": 1,
                        "offer_rejected": 2,
                        "tags": "closed"
                    }
                ],
                "total_count": 91
            }
        }