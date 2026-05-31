"""
Database operations for interview management.
Handles CRUD operations, remarks, and time slot management.
"""

from . import models
from .schemas import InterviewCreate, InterviewOut, InterviewUpdate, HRRemarkCreate
from core.timezone import now_utc
from modules.auth.dependencies import get_current_user
import uuid
from .models import DELETE_SQL, LIST_FOR_HR_SQL, INTERVIEW_SCHEDULED_STATUS_SQL
from .schemas import InterviewCreate, InterviewCreateResponse, InterviewUpdate
from typing import List, Optional
from modules.interviews.schemas import InterviewRemarkIn, InterviewRemarkOut
import modules.interviews.models as queries
from db.postgresql import execute_db_action
from core.schemas import ServiceResult
from core.config import settings
from dependencies.logger import logger

# Interview status mapping
INTERVIEW_STATUSES = [
    {"id": 1, "status": "scheduled"},
    {"id": 2, "status": "accepted"},
    {"id": 3, "status": "declined"},
    {"id": 4, "status": "completed"},
    {"id": 5, "status": "cancelled"},
    {"id": 6, "status": "rescheduled"},
    {"id": 7, "status": "no_show"},
]


def get_status_from_id(status_id: int) -> str:
    """Convert status_id to status string."""
    status_dict = next((s for s in INTERVIEW_STATUSES if s["id"] == status_id), None)
    if not status_dict:
        raise ValueError(f"Invalid status_id: {status_id}")
    return status_dict["status"]


def record_interview_status_change(
    db,
    interview_id: str,
    new_status: str,
    created_by: str,
    remarks: Optional[str] = None
):
    """Record status change in history table."""
    data = {
        "id": str(uuid.uuid4()),
        "interview_id": interview_id,
        "status": new_status,
        "remarks": remarks,
        "created_by": created_by
    }
    
    try:
        row = db.fetch_one(models.INSERT_INTERVIEW_STATUS_HISTORY, data)
        return row
    except Exception:
        logger.warning(
            "Failed to record interview status change (interview_id=%s)",
            interview_id,
            exc_info=settings.LOCAL,
        )
        return None


def get_interview_status_timeline(db, interview_id: str):
    """Get complete status timeline for an interview."""
    interview = db.fetch_one(models.GET_INTERVIEW_BY_ID, {"id": interview_id})
    
    if not interview:
        raise ValueError(f"Interview with ID {interview_id} not found")
    
    history_rows = db.fetch_all(
        models.GET_INTERVIEW_STATUS_HISTORY,
        {"interview_id": interview_id}
    )
    
    return {
        "interview_id": interview_id,
        "current_status": interview.get("status"),
        "history": history_rows
    }


def create_interview(db, payload, current_user) -> InterviewOut:
    """Create new interview record safely with defaults."""
    data = payload.copy()
    data["id"] = str(uuid.uuid4())

    # Validate that the application exists before creating the interview
    app_id = data.get("application_id")
    if app_id:
        app_check = execute_db_action(
            "SELECT id FROM mh_applications WHERE id = %s",
            (app_id,),
            fetchone=True,
            ServiceResult=ServiceResult
        )
        if not app_check.success or not app_check.data:
            raise ValueError(f"Application with ID {app_id} not found. Cannot create interview.")

    required_keys_with_defaults = {
        "hr_id": None,
        "interview_date": None,
        "duration": None,
        "meeting_link": "",
        "status": "scheduled",
        "notes": "",
        "responded_at": None,
        "responded_by": None,
        "created_at": now_utc(),
        "updated_at": now_utc(),
        "hr_remarks": "",
        "application_id": None,
        "interview_type": "technical",
    }

    for key, default in required_keys_with_defaults.items():
        data.setdefault(key, default)

    interview_row = db.fetch_one(models.CREATE_SQL, data)
    
    # Record initial status in history
    record_interview_status_change(
        db=db,
        interview_id=data["id"],
        new_status=data["status"],
        created_by=current_user["user_id"],
        remarks="Interview created"
    )

    # Automate [Interview Scheduled] status update after Interview Creation 
    app_id = interview_row.get("application_id")

    remark_to_save = f"{data['interview_type'].title()} Interview has been scheduled"
    remark_response = execute_db_action(
        INTERVIEW_SCHEDULED_STATUS_SQL,
        (app_id, 4, remark_to_save , current_user["user_id"]),
        commit=True,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if remark_response.success:
        logger.info(f"[Interview Scheduled] status added for application_id={app_id}")
    else:
        logger.error(f"Failed to add [Interview Scheduled] status for application_id={app_id}: {remark_response.message}")


    
    return InterviewOut(**interview_row)




def get_interview(db, interview_id: str):
    """Get interview by ID."""
    return db.fetch_one(models.GET_INTERVIEW_BY_ID, {"id": interview_id})



def accept(db, interview_id: str, candidate_user_id: str):
    """Mark interview as accepted."""
    interview = db.fetch_one(models.ACCEPT_SQL, {"id": interview_id})
    
    record_interview_status_change(
        db=db,
        interview_id=interview_id,
        new_status="accepted",
        created_by=candidate_user_id,
        remarks="Candidate accepted the interview"
    )
    
    return InterviewOut(**interview)


def decline(db, interview_id: str, candidate_user_id: str):
    """Mark interview as declined."""
    interview = db.fetch_one(models.DECLINE_SQL, {"id": interview_id})
    
    record_interview_status_change(
        db=db,
        interview_id=interview_id,
        new_status="declined",
        created_by=candidate_user_id,
        remarks="Candidate declined the interview"
    )
    
    return InterviewOut(**interview)


def respond(db, interview_id: str, action: str, candidate_user_id: str) -> InterviewOut:
    """Handle accept/decline action."""
    if action == "accept":
        interview = accept(db, interview_id, candidate_user_id)
    if action == "decline":
        interview = decline(db, interview_id, candidate_user_id)
    else:
        raise ValueError(f"Invalid action: {action}")
    return interview



def list_interviews_for_hr(
    db,
    hr_id: Optional[str],
    limit: int,
    offset: int,
    interview_date: Optional[str] = None,
    status: Optional[str] = None,
    interview_type: Optional[str] = None,
    hr_name: Optional[str] = None,
):
    hr_name_pattern = None
    if hr_name and hr_name.strip():
        hr_name_pattern = f"%{hr_name.strip()}%"

    return db.fetch_all(
        LIST_FOR_HR_SQL,
        {
            "hr_id": hr_id,
            "date": interview_date,   # SQL still uses %(date)s
            "status": status,
            "interview_type": interview_type,
            "hr_name_pattern": hr_name_pattern,
            "limit": limit,
            "offset": offset,
        },
    )


def update_interview_db(db, interview_id: str, payload: InterviewUpdate) -> InterviewOut:
    """Update interview safely and return InterviewOut."""
    data = {
        "id": interview_id,
        **payload.model_dump(exclude={"attendee_emails", "display_timezone"}),
    }

    interview = db.fetch_one(models.UPDATE_SQL, data)
    if not interview:
        raise ValueError("Interview not found or update failed.")

    interview.setdefault("created_at", now_utc())
    interview.setdefault("updated_at", now_utc())
    interview.setdefault("interview_type", "technical")

    return InterviewOut(**interview)


def delete_interview(db, interview_id: str) -> bool:
    """Delete interview by ID. Returns True if deleted, False if not found."""
    result = db.fetch_one(DELETE_SQL, {"id": interview_id})
    return bool(result)


def add_remark(db, interview_id: str, remark: HRRemarkCreate) -> InterviewOut:
    """Add remark to interview."""
    interview = db.fetch_one(models.ADD_REMARK_SQL, {
        "id": interview_id,
        "hr_remarks": remark.hr_remarks,
        "application_id": remark.application_id,
        "hr_id": remark.hr_id,
        "interview_date": now_utc(),
        "duration": 30,
        "meeting_link": None,
        "status": "in_progress",
        "notes": None,
        "created_at": now_utc(),
        "updated_at": now_utc()
    })
    return InterviewOut(**interview)


def create_interview_remark(db, interview_id: str, current_user: dict, data: InterviewRemarkIn) -> InterviewRemarkOut:
    params = {
        "interview_id": interview_id,
        "user_id": current_user["user_id"],
        "user_role": current_user["user_type"],
        "remark": data.remark,
        "status": data.status
    }

    row = db.fetch_one(queries.interview_remarks_insert, params)
    return InterviewRemarkOut(**row)


def get_remarks_by_interview(db, interview_id: str):
    return db.fetch_all(queries.interview_remarks_get_by_interview, {"interview_id": interview_id})


def update_interview_status_db(
    db,
    interview_id: str,
    status_id: int,
    current_user_id: str,
    remarks: Optional[str] = None
) -> InterviewOut:
    """Update interview status using status_id and record in history."""
    
    # Convert status_id to status string
    status = get_status_from_id(status_id)
    
    # Update interview status
    interview = db.fetch_one(models.UPDATE_STATUS_SQL, {"id": interview_id, "status": status})
    
    if not interview:
        raise ValueError("Interview not found or update failed.")
    
    # Record status change in history
    record_interview_status_change(
        db=db,
        interview_id=interview_id,
        new_status=status,
        created_by=current_user_id,
        remarks=remarks
    )
    
    return InterviewOut(**interview)








