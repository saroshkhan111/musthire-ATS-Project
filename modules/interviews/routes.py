"""
Interview Routes
Handles interview scheduling, status management, and candidate responses.
"""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status, Body
from fastapi.responses import HTMLResponse, RedirectResponse

from core.config import settings
from core import deps, mailer
from core.timezone import (
    INTERVIEW_EMAIL_IANA,
    interview_datetime_to_utc,
)
from core.deps import get_db
from core.responses import ErrorMessage
from modules.auth.dependencies import get_current_user, check_permission, require_roles
from modules.utils.email_token import (
    create_interview_response_token,
    verify_interview_response_token,
)
from .schemas import (
    InterviewCreate,
    InterviewOut,
    InterviewOutCandidate,
    InterviewUpdate,
    InterviewRemarkIn,
    InterviewRemarkOut,
    InterviewCreateResponse,
    InterviewStatusUpdate,
    InterviewStatusTimelineResponse,
    GoogleMeetLinkResponse,
)
from dependencies.logger import logger
from .crud import (
    create_interview,
    get_interview,
    update_interview_db,
    delete_interview,
    list_interviews_for_hr,
    create_interview_remark,
    get_remarks_by_interview,
    update_interview_status_db,
    get_interview_status_timeline
)
from .google_calendar import (
    create_standalone_google_meet_link,
    normalize_meeting_link_input,
    try_create_interview_calendar_event,
    try_update_interview_calendar_event,
)


router = APIRouter(prefix="/interviews", tags=["Interviews"])
FRONTEND_URL = settings.FRONTEND_URLS[0].rstrip("/")

# Only staff may schedule interviews; evaluated before request body validation on create
require_interview_scheduler = require_roles(["admin", "hr", "manager"])

# Interview status options for dropdowns
INTERVIEW_STATUSES = [
    {"id": 1, "status": "scheduled"},
    {"id": 2, "status": "accepted"},
    {"id": 3, "status": "declined"},
    {"id": 4, "status": "completed"},
    {"id": 5, "status": "cancelled"},
    {"id": 6, "status": "rescheduled"},
    {"id": 7, "status": "no_show"},
]


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def get_backend_url() -> Optional[str]:
    """Get backend URL from settings."""
    if settings.BACKEND_URL and settings.BACKEND_URL.strip():
        url = settings.BACKEND_URL.strip().rstrip("/")
        if not url.startswith(("http://", "https://")):
            url = "https://" + url.lstrip("/")
        return url
    return None


def build_redirect_url(
    interview_id: str, 
    action: str, 
    token: Optional[str] = None, 
    application_id: Optional[str] = None
) -> str:
    """Build redirect URL for candidate portal."""
    params = []
    if token:
        params.append(f"token={token}")
    params.append(f"interview_id={interview_id}")
    params.append(f"action={action}")
    if application_id:
        params.append(f"application_id={application_id}")
    
    url = f"{FRONTEND_URL}/user/candidate-portal"
    if params:
        url += "?" + "&".join(params)
    return url


# =============================================================================
# READ OPERATIONS
# =============================================================================

@router.get("/status-list", summary="Get interview status list for dropdown")
def get_interview_status_list():
    """Return list of interview statuses for dropdown."""
    return INTERVIEW_STATUSES


@router.post(
    "/google-meet-link",
    response_model=GoogleMeetLinkResponse,
    summary="Create a Google Meet link only",
)
async def create_google_meet_link_only(
    current_user: dict = Depends(get_current_user),
):
    """
    Creates a placeholder Google Calendar event and returns its Google Meet URL (no request body).
    Paste `meet_link` into **Create interview** (`POST /interviews`) as `meeting_link` if needed.

    Requires the same permission as scheduling interviews. Google Calendar must be configured.
    """
    check_permission(current_user, "interviews", "schedule")
    result = await create_standalone_google_meet_link()
    if result.meet_link:
        return GoogleMeetLinkResponse(meet_link=result.meet_link)
    detail = result.error or "Could not create Google Meet link."
    if result.skipped_reason == "disabled":
        raise HTTPException(status_code=503, detail=detail)
    if result.skipped_reason == "not_configured":
        raise HTTPException(status_code=503, detail=detail)
    raise HTTPException(status_code=502, detail=detail)


@router.get("", summary="List interviews for HR, Manager, and Admin")
def list_for_hr(
    hr_id: Optional[str] = Query(
        None,
        description=(
            "Assigned HR user id to narrow results. "
            "For hr/manager/admin: omit this param OR pass your own user id to list all interviews across all HRs; "
            "pass another user's id to filter to that HR only."
        ),
    ),
    interview_date: Optional[date] = Query(None, description="Filter by date (YYYY-MM-DD)"),
    status: Optional[str] = Query(None, description="Filter by status"),
    interview_type: Optional[str] = Query(None, description="Filter by type"),
    hr_name: Optional[str] = Query(
        None,
        description="Filter by HR username (partial match, case-insensitive)",
    ),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """
    Get paginated interview list.

    - **HR / Manager / Admin**: omit `hr_id`, or pass **your own** user id, to list every interview (all HRs).
      Pass a **different** user id to filter to that HR's interviews only.
    """
    permissions = current_user.get("permissions", [])
    user_id = current_user.get("user_id")
    user_type = (current_user.get("user_type") or "").lower()

    if "interviews_view_all" not in permissions:
        raise HTTPException(
            status_code=403,
            detail="Only HR, Admin, or Manager can view interview lists"
        )

    can_list_all = user_type in ("admin", "manager")

    if can_list_all:
        # Own id or omitted => no HR filter (all interviews). Another id => filter to that HR.
        if hr_id is None or str(hr_id) == str(user_id):
            effective_hr_id = None
        else:
            effective_hr_id = hr_id
    else:
        # HR (and any other role with interviews_view_all): restrict to own HR user id
        effective_hr_id = hr_id if hr_id is not None else user_id
        if str(effective_hr_id) != str(user_id):
            raise HTTPException(
                status_code=403,
                detail="You can only view your own interviews"
            )

    return list_interviews_for_hr(
        db=db,
        hr_id=effective_hr_id,
        limit=limit,
        offset=offset,
        interview_date=interview_date.isoformat() if interview_date else None,
        status=status,
        interview_type=interview_type,
        hr_name=hr_name,
    )


@router.get("/{interview_id}", summary="Get a single interview")
async def get_interview_by_id(
    interview_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user)
):
    """
    Get interview details by ID.
    
    - HR/Admin/Manager: Can view any interview
    - Candidate: Can only view their own interview
    """
    permissions = current_user.get("permissions", [])
    user_id = current_user.get("user_id")
    
    row = get_interview(db, interview_id)
    if not row:
        raise HTTPException(status_code=404, detail=ErrorMessage.INTERVIEW_NOT_FOUND)

    interview_dict = dict(row)
    
    # HR/Admin/Manager can view all interviews
    if "interviews_view_all" in permissions:
        return InterviewOut(**interview_dict)
    
    # For candidates - verify ownership through application
    if current_user.get("user_type") == "candidate":
        # Get application details to verify ownership
        application_id = interview_dict.get("application_id")
        if application_id:
            from modules.applications.crud import get_application_details_by_id
            application = await get_application_details_by_id(application_id)
            if application:
                application_user_id = str(application.get("user_id", ""))
                if application_user_id != str(user_id):
                    raise HTTPException(
                        status_code=403,
                        detail="You can only view your own interviews"
                    )
        
        return InterviewOutCandidate(**interview_dict)
    
    # Default: deny access
    raise HTTPException(
        status_code=403,
        detail="You do not have permission to view this interview"
    )


@router.get("/{interview_id}/remarks", response_model=List[InterviewRemarkOut])
def list_interview_remarks(
    interview_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Get all remarks/notes for an interview."""
    return get_remarks_by_interview(db, interview_id)


@router.get("/{interview_id}/status-history", response_model=InterviewStatusTimelineResponse)
async def get_interview_timeline(
    interview_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user)
):
    """
    Get complete status change timeline for an interview.
    
    - HR/Admin/Manager: Can view any interview's status history
    - Candidate: Can only view their own interview's status history
    """
    permissions = current_user.get("permissions", [])
    user_id = current_user.get("user_id")
    
    # Check if interview exists
    row = get_interview(db, interview_id)
    if not row:
        raise HTTPException(status_code=404, detail=ErrorMessage.INTERVIEW_NOT_FOUND)
    
    interview_dict = dict(row)
    
    # HR/Admin/Manager can view all interview histories
    if "interviews_view_all" in permissions:
        return get_interview_status_timeline(db, interview_id)
    
    # For candidates - verify ownership through application
    if current_user.get("user_type") == "candidate":
        application_id = interview_dict.get("application_id")
        if application_id:
            from modules.applications.crud import get_application_details_by_id
            application = await get_application_details_by_id(application_id)
            if application:
                application_user_id = str(application.get("user_id", ""))
                if application_user_id != str(user_id):
                    raise HTTPException(
                        status_code=403,
                        detail="You can only view your own interview's status history"
                    )
        
        return get_interview_status_timeline(db, interview_id)
    
    # Default: deny access
    raise HTTPException(
        status_code=403,
        detail="You do not have permission to view this interview's status history"
    )


# =============================================================================
# CREATE OPERATIONS
# =============================================================================

@router.post("", response_model=InterviewCreateResponse, summary="Create a new interview")
async def create_invite(
    current_user: dict = Depends(require_interview_scheduler),  
    body: InterviewCreate = Body(...),                          
    db=Depends(get_db),                                         
):
    """
    Schedule a new interview.

    - Persists the interview record, then creates a Google Calendar invite when Calendar is configured
      (no Meet attachment on the event) so invites are not sent if the database insert fails.
      The event is tagged in Calendar (private extended property) with this interview’s id so later
      updates can patch the same event without a database column.
      If you pass `meeting_link` (e.g. from `POST /interviews/google-meet-link`), that URL is copied into
      the calendar description so attendees see it.
      Optional `attendee_emails` adds extra invitees (candidate + scheduling HR when known).
    - Sends invitation email with accept/decline links after the interview is stored.

    **Time:** Prefer ``interview_date`` as UTC (ISO-8601 with ``Z``). Naive values are treated as
    UTC wall clock (legacy). Optional ``display_timezone`` controls email display only.
    """
    check_permission(current_user, "interviews", "schedule")

    payload = body.model_dump()
    payload["hr_id"] = current_user["user_id"]
    display_timezone = payload.pop("display_timezone", None) or INTERVIEW_EMAIL_IANA

    raw_date = payload.get("interview_date")
    if raw_date:
        payload["interview_date"] = interview_datetime_to_utc(raw_date)

    # Ignore Swagger default "string" and other placeholders for manual meeting URL.
    manual_meeting_link = normalize_meeting_link_input(payload.get("meeting_link"))
    payload["meeting_link"] = manual_meeting_link or ""
    cal_status: Optional[str] = None
    cal_message: Optional[str] = None

    try:
        row = create_interview(db, payload, current_user)
    except ValueError as e:
        logger.warning("create_interview failed: %s", e)
        raise HTTPException(
            status_code=404,
            detail=ErrorMessage.APPLICATION_NOT_FOUND,
        )
    except Exception as e:
        if "uq_mh_interviews_cand_job_start" in str(e):
            raise HTTPException(
                status_code=409,
                detail="Duplicate interview at same time for this candidate & job.",
            )
        raise

    interview_id = row.id
    application_id = row.application_id

    cal_result = await try_create_interview_calendar_event(
        application_id=payload["application_id"],
        interview_id=interview_id,
        interview_date=payload["interview_date"],
        duration_minutes=payload.get("duration") or 30,
        interview_type=body.interview_type,
        notes=payload.get("notes"),
        hr_email=current_user.get("email"),
        extra_attendee_emails=body.attendee_emails,
        manual_meeting_link=manual_meeting_link,
        include_google_meet=False,
    )
    if cal_result.calendar_created:
        cal_status = "calendar_created" # Google Calender Event Created Suicessfully
    elif cal_result.skipped_reason == "disabled": # Google Calender is Disabled in the .env file
        cal_status = "disabled" 
        cal_message = cal_result.error or (
            "Set GOOGLE_CALENDAR_REFRESH_TOKEN + GOOGLE_OAUTH_CLIENT_ID/SECRET, "
            "or set GOOGLE_CALENDAR_DISABLED=false and ensure the API loads your .env"
        )
    elif cal_result.skipped_reason == "not_configured": # Google Calender is not configured in the .env file
        cal_status = "not_configured" 
        cal_message = cal_result.error
        logger.warning(f"Google Calendar not configured: {cal_result.error}")
    elif cal_result.error:
        cal_status = "failed"  
        cal_message = cal_result.error 
        logger.warning(f"Google Calendar failed: {cal_result.error}")

    # Generate response URLs
    backend_url = settings.BACKEND_URL.rstrip("/")
    token_accept = create_interview_response_token(interview_id, "accept")
    accept_url = f"{backend_url}/interviews/{interview_id}/respond?action=accept&token={token_accept}"
    decline_url = f"{backend_url}/interviews/{interview_id}/respond?action=decline"

    await mailer.send_invitation_email(
        application_id=application_id,
        accept_url=accept_url,
        decline_url=decline_url,
        interview_date_utc=payload.get("interview_date"),
        timezone_name=display_timezone,
        interview_type=row.interview_type,
        duration=row.duration,
        meeting_link=row.meeting_link,
        notes=row.notes,
    )

    return InterviewCreateResponse(
        interview=row,
        google_calendar_status=cal_status,
        google_calendar_message=cal_message,
    )


@router.post("/{interview_id}/remarks", response_model=InterviewRemarkOut)
def add_interview_remark(
    interview_id: str,
    data: InterviewRemarkIn,
    db=Depends(get_db), # Database Connection Object for the database operations like insert

    current_user=Depends(get_current_user)# Current User Object for the user who is adding the remark
):
    """Add a remark or note to an interview."""
    check_permission(current_user, "interviews", "update")
    return create_interview_remark(db, interview_id, current_user, data)


@router.post("/{interview_id}/status", response_model=InterviewOut)
def update_interview_status(
    interview_id: str,
    body: InterviewStatusUpdate,
    db=Depends(get_db),
    current_user=Depends(get_current_user)
):
    """
    Update interview status.
    
    - Records status change in history
    - Options: scheduled, accepted, declined, completed, cancelled
    """
    check_permission(current_user, "interviews", "update")
    return update_interview_status_db(
        db=db,
        interview_id=interview_id,
        status_id=body.status_id,
        current_user_id=current_user["user_id"],
        remarks=body.remarks
    )


# =============================================================================
# UPDATE OPERATIONS
# =============================================================================

@router.put("/{interview_id}", response_model=InterviewOut)
async def update_interview_route(
    interview_id: str,
    body: InterviewUpdate,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Update interview details (date, time, type, etc.).
    When Google Calendar is configured, syncs the invite on changes to date, duration, meeting link,
    interview type, or ``attendee_emails``; the event is found by a Calendar-only tag
    (``mustHireInterviewId``). Omitting ``attendee_emails`` on PATCH (field not in the body) updates
    the event’s time and description but leaves the existing Calendar invitee list; include
    ``attendee_emails`` in the body to replace that list (candidate + HR + extras, same as create).
    Sends an email to the candidate with updated details and the line: Your interview is updated.

    **Time:** Same as create: prefer UTC ``interview_date``; naive treated as UTC wall clock (legacy).
    Optional ``display_timezone`` controls email display only.
    """
    check_permission(current_user, "interviews", "update")
    display_timezone = body.display_timezone or INTERVIEW_EMAIL_IANA

    if body.interview_date:
        utc_date = interview_datetime_to_utc(body.interview_date)
        body = body.model_copy(update={"interview_date": utc_date})

    row = update_interview_db(db, interview_id, body)

    # Full interview row (includes notes; UPDATE RETURNING does not)
    full_row = get_interview(db, interview_id)
    if full_row:
        raw_patch = body.model_dump(exclude_unset=True, exclude={"display_timezone"})
        calendar_relevant = any(
            k in raw_patch
            for k in (
                "interview_date",
                "duration",
                "meeting_link",
                "interview_type",
                "attendee_emails",
            )
        )
        if calendar_relevant:
            replace_calendar_attendees = "attendee_emails" in raw_patch
            stored_utc = full_row.get("interview_date")
            manual = normalize_meeting_link_input(
                (full_row.get("meeting_link") or "").strip() or None
            )
            cal_res = await try_update_interview_calendar_event(
                interview_id=interview_id,
                application_id=str(row.application_id),
                interview_date=stored_utc,
                duration_minutes=full_row.get("duration") or 30,
                interview_type=row.interview_type,
                notes=full_row.get("notes"),
                hr_email=current_user.get("email"),
                extra_attendee_emails=body.attendee_emails,
                manual_meeting_link=manual,
                include_google_meet=False,
                replace_calendar_attendees=replace_calendar_attendees,
            )
            if (
                cal_res.error
                and not cal_res.skipped_reason
                and not (cal_res.calendar_updated or cal_res.calendar_created)
            ):
                logger.warning(
                    f"Google Calendar update (interview {interview_id}): {cal_res.error}"
                )

    if full_row:
        backend_url = settings.BACKEND_URL.rstrip("/")
        token_accept = create_interview_response_token(interview_id, "accept")
        accept_url = f"{backend_url}/interviews/{interview_id}/respond?action=accept&token={token_accept}"
        decline_url = f"{backend_url}/interviews/{interview_id}/respond?action=decline"

        stored_utc_date = full_row.get("interview_date")

        await mailer.send_interview_updated_email(
            application_id=row.application_id,
            accept_url=accept_url,
            decline_url=decline_url,
            interview_date_utc=stored_utc_date,
            timezone_name=display_timezone,
            interview_type=row.interview_type,
            duration=row.duration,
            meeting_link=row.meeting_link or None,
            notes=full_row.get("notes"),
        )

    return row


# =============================================================================
# DELETE OPERATIONS
# =============================================================================

@router.delete("/{interview_id}", status_code=status.HTTP_200_OK)
def delete_interview_route(
    interview_id: str,
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Delete an interview by ID."""
    check_permission(current_user, "interviews", "delete")
    deleted = delete_interview(db, interview_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=ErrorMessage.INTERVIEW_NOT_FOUND)
    return {"message": "Interview deleted successfully."}


# =============================================================================
# CANDIDATE RESPONSE HANDLING
# =============================================================================

@router.get("/{interview_id}/respond", include_in_schema=False, response_class=HTMLResponse)
async def respond_invite_link(
    interview_id: str,
    action: str = Query(...),
    token: str = Query(None),
    confirm: Optional[bool] = Query(False),
    db=Depends(get_db),
):
    """
    Handle interview accept/decline from email links.
    
    - Accept requires valid token
    - Decline shows confirmation page first
    """
    interview = get_interview(db, interview_id)
    if not interview:
        raise HTTPException(status_code=404, detail=ErrorMessage.INTERVIEW_NOT_FOUND)

    # ACCEPT FLOW
    if action == "accept":
        if not token:
            raise HTTPException(status_code=400, detail=ErrorMessage.MISSING_REQUIRED_FIELD)

        payload = verify_interview_response_token(token)
        if not payload or payload.get("action") != "accept":
            raise HTTPException(
                status_code=400, 
                detail="Token invalid, expired, or action mismatch."
            )

        interview_id_from_token = payload["interview_id"]

        query = """
        UPDATE public.mh_interviews
        SET status = 'accepted', responded_by = 'candidate', responded_at = NOW()
        WHERE id = %(id)s
        RETURNING id, status, application_id;
        """
        try:
            updated = db.fetch_one(query, {"id": interview_id_from_token})
        except Exception as e:
            raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

        if not updated:
            raise HTTPException(
                status_code=500, 
                detail="Failed to update interview status."
            )

        redirect_url = f"{FRONTEND_URL}/user/candidate-portal?application_id={updated['application_id']}"
        return RedirectResponse(url=redirect_url, status_code=302)

    # DECLINE FLOW
    if action == "decline": 
        if not confirm: # if the candidate does not confirm the interview cancellation, then show the confirmation page
            # Show confirmation page # for the candidate to confirm the interview cancellation
            html_confirm = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <title>Confirm Interview Cancellation</title> 
                <style>
                    body {{ font-family: Arial, sans-serif; background: #f8f9fa; text-align: center; padding-top: 80px; }}
                    .box {{ display: inline-block; background: white; padding: 30px 40px; border-radius: 12px; box-shadow: 0 4px 20px rgba(0,0,0,0.1); }}
                    button {{ margin: 10px; padding: 10px 20px; font-size: 16px; border-radius: 6px; cursor: pointer; }}
                    .confirm {{ background-color: #d9534f; color: white; border: none; }}
                    .cancel {{ background-color: #6c757d; color: white; border: none; }}
                </style>
            </head>
            <body>
                <div class="box">
                    <h2>Confirm Cancellation</h2>
                    <p>Are you sure you want to cancel your interview?</p>
                    <form method="get">
                        <input type="hidden" name="action" value="decline">
                        <input type="hidden" name="confirm" value="true">
                        <button class="confirm" type="submit">Yes, Cancel</button>
                    </form>
                    <form method="get" action="{FRONTEND_URL}/user/applications">
                        <button class="cancel" type="submit">No, Go Back</button>
                    </form>
                </div>
            </body>
            </html>
            """
            return HTMLResponse(content=html_confirm, status_code=200)

        # Confirmed decline
        query = """
        UPDATE public.mh_interviews
        SET status = 'declined', responded_by = 'candidate', responded_at = NOW()
        WHERE id = %(id)s
        RETURNING id, status, application_id;
        """
        updated = db.fetch_one(query, {"id": interview_id})
        if not updated:
            raise HTTPException(
                status_code=500, 
                detail="Failed to update interview status."
            )

        html_cancelled = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Interview Cancelled</title>
            <style>
                 .box { display: inline-block; background: white; padding: 30px 40px; border-radius: 12px; box-shadow: 0 4px 20px rgba(0,0,0,0.1); }
                h2 { color: #d9534f; }
                p { color: #555; font-size: 16px; }
            </style>   
        </head>
        <body>
            <div class="box">
                <h2>Interview Cancelled</h2>
                <p>Your interview has been successfully declined.<br>
                Thank you for your response.</p>
            </div>
        </body>
        </html>
        """
        return HTMLResponse(content=html_cancelled, status_code=200)#  

    raise HTTPException(status_code=400, detail=ErrorMessage.INVALID_ACTION)
