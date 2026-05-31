from datetime import datetime
from enum import Enum
from typing import Any, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator
from pydantic import ConfigDict
from core.timezone import INTERVIEW_EMAIL_IANA, validate_timezone_name


class InterviewType(str, Enum):
    hr = "hr"
    technical = "technical"
    video = "video"


def format_interview_type_label(interview_type: Optional[Any]) -> str:
    """
    Human-readable label for emails and calendar (e.g. hr → \"HR\").
    Accepts enum instances, stored slug strings, or accidental str(enum) output.
    """
    if interview_type is None:
        slug = "technical"
    elif isinstance(interview_type, InterviewType):
        slug = interview_type.value
    elif isinstance(interview_type, Enum):
        val = getattr(interview_type, "value", None)
        slug = val.lower().strip() if isinstance(val, str) else str(interview_type.name).lower()
    else:
        s = str(interview_type).strip()
        if "." in s:
            s = s.rsplit(".", 1)[-1]
        slug = (s.lower().replace(" ", "_") or "technical")

    labels = {"hr": "HR", "technical": "Technical", "video": "Video"}
    return labels.get(slug, slug.replace("_", " ").title())


class InterviewBase(BaseModel):
    id: str
    application_id: str
    interview_date: datetime
    duration: int
    meeting_link: Optional[str] = None
    notes: Optional[str] = None
    interview_type: str
    status: str
    created_at: datetime
    updated_at: datetime


class InterviewOut(InterviewBase):
    hr_remarks: Optional[str] = None


class InterviewOutCandidate(InterviewBase):
    model_config = ConfigDict(extra="ignore")


class GoogleMeetLinkResponse(BaseModel):
    meet_link: str = Field(
        description="https://meet.google.com/... URL to pass as meeting_link when creating an interview."
    )


class InterviewCreate(BaseModel):
    application_id: str
    interview_date: datetime = Field(
        description=(
            "Instant of the interview in UTC. Send ISO-8601 with Z (e.g. 2026-04-22T15:30:00Z). "
            "The backend stores this instant in UTC. "
            "Legacy: a naive datetime is treated as UTC wall clock (prefer sending Z/offset)."
        ),
    )
    duration: int = 30
    meeting_link: Optional[str] = Field(
        default=None,
        description=(
            "Optional meeting URL (Zoom/Teams/Meet). Included in the Google Calendar "
            "event description when Calendar sync runs. Use POST /interviews/google-meet-link "
            "to generate a Meet URL first if needed."
        ),
    )
    attendee_emails: Optional[List[str]] = Field(
        default=None,
        description=(
            "Extra people to invite on the Google Calendar event (e.g. interviewers). "
            "You can use several strings, and each string may contain multiple addresses "
            "separated by commas or semicolons (e.g. [\"a@b.com, c@d.com\"]). "
            "Candidate and scheduling HR are added automatically when their emails exist."
        ),
    )
    hr_remarks: Optional[str] = None
    notes: Optional[str] = None
    display_timezone: Optional[str] = Field(
        default=None,
        alias="timezone",
        validation_alias="timezone",
        description=(
            "IANA timezone used only for interview email display, e.g. "
            "'Asia/Karachi' or 'America/New_York'. Defaults to UTC. "
            "Accepts 'timezone' field from frontend for backwards compatibility."
        ),
    )
    interview_type: InterviewType

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("display_timezone", mode="before")
    @classmethod
    def validate_display_timezone(cls, v):
        if v is None or v == "":
            return INTERVIEW_EMAIL_IANA
        return validate_timezone_name(str(v).strip())

    @field_validator("attendee_emails", mode="before")
    @classmethod
    def normalize_attendee_emails(cls, v):
        if v is None:
            return None
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, list):
            raise ValueError(
                "attendee_emails must be a list of strings, or one comma/semicolon-separated string."
            )
        parts: List[str] = []
        for x in v:
            if x is None:
                continue
            s = str(x).strip()
            if not s:
                continue
            # One element can be "a@x.com, b@y.com" or "a@x.com; b@y.com"
            for piece in s.replace(";", ",").split(","):
                p = piece.strip()
                if p:
                    parts.append(p)
        if len(parts) > 30:
            raise ValueError("At most 30 attendee emails after splitting commas/semicolons.")
        return parts or None

    @field_validator("interview_type", mode="before")
    @classmethod
    def normalize_interview_type(cls, v: str) -> str:
        if isinstance(v, str):
            return v.lower()
        return v


class InterviewCreateResponse(BaseModel):
    interview: InterviewOut
    google_calendar_status: Optional[str] = Field(
        default=None,
        description=(
            "calendar_created | disabled | not_configured | failed"
        ),
    )
    google_calendar_message: Optional[str] = Field(
        default=None,
        description="Error or hint when calendar sync failed or was skipped.",
    )


class InterviewUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    interview_date: Optional[datetime] = Field(
        default=None,
        description=(
            "If set: prefer UTC (ISO-8601 with Z). Stored as UTC; naive values are treated as UTC wall clock (legacy)."
        ),
    )
    duration: Optional[int] = None
    meeting_link: Optional[str] = None
    status: Optional[str] = None
    hr_remarks: Optional[str] = None
    interview_type: Optional[InterviewType] = None
    display_timezone: Optional[str] = Field(
        default=None,
        alias="timezone",
        validation_alias="timezone",
        description=(
            "IANA timezone used only for interview update email display. "
            "Defaults to UTC when omitted. Accepts 'timezone' from frontend."
        ),
    )
    attendee_emails: Optional[List[str]] = Field(
        default=None,
        description=(
            "Optional. If this key is present in the JSON body, the full Calendar invitee list is rebuilt "
            "from candidate + HR + these emails (same format as create). Send an empty list [] to clear "
            "extra interviewers and keep only candidate and HR. If you omit this key on PATCH, a Calendar "
            "time/title/duration update leaves existing invitees unchanged on the event."
        ),
    )

    @field_validator("display_timezone", mode="before")
    @classmethod
    def validate_display_timezone(cls, v):
        if v is None or v == "":
            return INTERVIEW_EMAIL_IANA
        return validate_timezone_name(str(v).strip())

    @field_validator("attendee_emails", mode="before")
    @classmethod
    def normalize_attendee_emails_update(cls, v):
        if v is None:
            return None
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, list):
            raise ValueError(
                "attendee_emails must be a list of strings, or one comma/semicolon-separated string."
            )
        parts: List[str] = []
        for x in v:
            if x is None:
                continue
            s = str(x).strip()
            if not s:
                continue
            for piece in s.replace(";", ",").split(","):
                p = piece.strip()
                if p:
                    parts.append(p)
        if len(parts) > 30:
            raise ValueError("At most 30 attendee emails after splitting commas/semicolons.")
        # Preserve [] so "attendee_emails": [] is distinct from omitting the field (None).
        return parts

    @field_validator("interview_type", mode="before")
    @classmethod
    def normalize_interview_type(cls, v: str) -> str:
        if isinstance(v, str):
            return v.lower()
        return v


class ActionEnum(str, Enum):
    accept = "accept"
    decline = "decline"


class RespondRequest(BaseModel):
    """Candidate accept/decline request."""
    action: ActionEnum
    accept_decline_link: Optional[str] = None
    notes: Optional[str] = None
    hr_remarks: Optional[str] = None
    message: Optional[str] = None


class HRRemarkCreate(BaseModel):
    """Schema for adding a remark to an interview by HR or manager."""
    hr_id: str
    hr_remarks: str
    application_id: str


class ResendInvitationRequest(BaseModel):
    application_id: str


class InterviewRemarkIn(BaseModel):
    remark: str
    status: Optional[str] = None


class InterviewRemarkOut(BaseModel):
    id: str
    interview_id: str
    user_id: str
    user_role: str
    remark: str
    created_at: datetime
    status: Optional[str]


class InterviewStatusUpdate(BaseModel):
    """Schema for updating interview status."""
    status_id: int = 1
    remarks: Optional[str] = None




class InterviewStatusHistoryOut(BaseModel):
    """Single status change record."""
    id: str
    interview_id: str
    status: str
    remarks: Optional[str] = None
    created_at: datetime
    created_by: str
    
    class Config:
        from_attributes = True


class InterviewStatusTimelineResponse(BaseModel):
    """Complete timeline with current status and history."""
    interview_id: str
    current_status: str
    history: List[InterviewStatusHistoryOut]
    
    class Config:
        from_attributes = True
