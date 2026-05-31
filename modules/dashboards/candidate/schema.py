from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime

class CandidateMetrics(BaseModel):
    """Personal candidate metrics"""
    total_applications: int
    active_applications: int
    interviews: int
    response_rate: float
    applications_change_percent: float
    interviews_change_percent: float
    response_rate_change_percent: float

class ApplicationTrend(BaseModel):
    """Monthly application trend data"""
    month: str
    applications_count: int

class ApplicationStatus(BaseModel):
    """Application status breakdown"""
    status: str
    count: int
    percentage: float
    color: str

class RecentApplication(BaseModel):
    """Recent application details"""
    job_title: str
    company: str
    status: str
    applied_date: datetime
    last_updated: datetime

class CandidateDashboardResponse(BaseModel):
    """Complete candidate dashboard response"""
    metrics: CandidateMetrics
    application_trend: List[ApplicationTrend]
    application_status: List[ApplicationStatus]
    recent_applications: List[RecentApplication]
    last_updated: datetime

class CandidateDashboardFilters(BaseModel):
    """Optional filters for candidate dashboard data"""
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    status: Optional[str] = None
