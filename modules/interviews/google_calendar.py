"""
Create and update Google Calendar events for interviews. Create uses a calendar
invite without Google Meet by default; Meet is available via the standalone
`create_standalone_google_meet_link` / POST /interviews/google-meet-link flow.
Events are tagged with a private extended property (mustHireInterviewId) so
PUT /interviews/{id} can find and update the same event without a database column.

Two ways to authenticate (use one):

1) OAuth refresh token (recommended): events appear on that Google account's calendar
   and Meet links work reliably for Google Workspace. Set GOOGLE_CALENDAR_REFRESH_TOKEN
   plus GOOGLE_OAUTH_CLIENT_ID / GOOGLE_OAUTH_CLIENT_SECRET. The refresh token must be
   obtained with scope https://www.googleapis.com/auth/calendar.

2) Service account: set GOOGLE_CALENDAR_SERVICE_ACCOUNT_JSON. For events to show on a
   person's calendar, use Workspace domain-wide delegation and
   GOOGLE_CALENDAR_IMPERSONATE_USER.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional, Tuple, Union

from email_validator import EmailNotValidError, validate_email

from core.config import settings
from modules.interviews.schemas import format_interview_type_label
from db.postgresql import async_execute_db_action
from core.schemas import ServiceResult
from dependencies.logger import logger

_CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar"
# Private extended property on each interview event (lookup via events.list, no DB storage).
INTERVIEW_PRIVATE_EXT_KEY = "mustHireInterviewId"


def normalize_calendar_attendee_email(raw: Optional[str]) -> Optional[str]:
    """
    Return a normalized RFC-like address Google Calendar accepts, or None if invalid.
    Does not DNS-check deliverability (avoids latency / offline failures).
    """
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or "@" not in s:
        return None
    try:
        validated = validate_email(s, check_deliverability=False)
        return validated.normalized.lower()
    except EmailNotValidError:
        return None


def filter_valid_calendar_attendee_emails(emails: list[str]) -> list[str]:
    """Dedupe case-insensitively; drop invalid addresses (logged)."""
    seen: set[str] = set()
    out: list[str] = []
    for raw in emails:
        norm = normalize_calendar_attendee_email(raw)
        if not norm:
            if (raw or "").strip():
                logger.warning(
                    f"Skipping invalid calendar attendee email (Google Calendar would reject it): {str(raw).strip()!r}"
                )
            continue
        if norm in seen:
            continue
        seen.add(norm)
        out.append(norm)
    return out

# Swagger/OpenAPI often sends the literal "string"; clients may send placeholders.
_PLACEHOLDER_MEETING_LINKS = frozenset(
    {
        "string",
        "example",
        "meeting_link",
        "n/a",
        "na",
        "-",
        "none",
        "null",
        "undefined",
        "http://example.com",
        "https://example.com",
    }
)


def merge_interview_attendee_emails(
    cand_email: str,
    hr_email: Optional[str],
    extra: Optional[list[str]],
) -> list[str]:
    """
    Build a deduplicated attendee list for Calendar: candidate, HR, then extra emails.
    Order preserved; invalid addresses are omitted (see normalize_calendar_attendee_email).
    """
    seen: set[str] = set()
    out: list[str] = []

    def add(raw: Optional[str]) -> None:
        norm = normalize_calendar_attendee_email(raw)
        if not norm or norm in seen:
            if raw and str(raw).strip() and not norm:
                logger.warning(
                    f"Skipping invalid calendar attendee email: {str(raw).strip()!r}"
                )
            return
        seen.add(norm)
        out.append(norm)

    add(cand_email)
    add(hr_email)
    for raw in extra or []:
        add(raw)
    return out


def normalize_meeting_link_input(raw: Optional[str]) -> Optional[str]:
    """
    Return a real meeting URL/text, or None if empty or a known placeholder.
    None means: sync to Google Calendar without Meet when configured (unless Meet is added elsewhere).
    """
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if s.lower() in _PLACEHOLDER_MEETING_LINKS:
        return None
    return s


@dataclass
class GoogleCalendarResult:
    meet_link: Optional[str] = None
    error: Optional[str] = None
    skipped_reason: Optional[str] = None
    calendar_created: bool = False
    calendar_updated: bool = False
    not_found: bool = False
    event_id: Optional[str] = None


def has_calendar_credentials() -> bool:
    """True if OAuth refresh + client id/secret, or service account JSON, is present."""
    rt = (getattr(settings, "GOOGLE_CALENDAR_REFRESH_TOKEN", None) or "").strip()
    cid = (getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", None) or "").strip()
    csec = (getattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", None) or "").strip()
    if rt and cid and csec:
        return True
    sa = (getattr(settings, "GOOGLE_CALENDAR_SERVICE_ACCOUNT_JSON", None) or "").strip()
    return bool(sa)


def should_run_google_calendar() -> bool:
    """
    True when Calendar may run: credentials present and GOOGLE_CALENDAR_DISABLED is false.
    """
    if getattr(settings, "GOOGLE_CALENDAR_DISABLED", False):
        return False
    if has_calendar_credentials():
        return True
    return bool(getattr(settings, "GOOGLE_CALENDAR_ENABLED", False))


def calendar_integration_blocked_result() -> Optional[GoogleCalendarResult]:
    """
    If Calendar must not run yet, return the result to surface to the API; otherwise None.
    Separates explicit disable vs missing env (clearer than a single \"disabled\" message).
    """
    if getattr(settings, "GOOGLE_CALENDAR_DISABLED", False):
        return GoogleCalendarResult(
            skipped_reason="disabled",
            error=(
                "GOOGLE_CALENDAR_DISABLED is true. Set GOOGLE_CALENDAR_DISABLED=false or remove it, "
                "then restart the API."
            ),
        )
    if not has_calendar_credentials():
        return GoogleCalendarResult(
            skipped_reason="not_configured",
            error=(
                "Google Calendar credentials are missing in this process: set "
                "GOOGLE_CALENDAR_REFRESH_TOKEN with GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET "
                "(same OAuth client used for the refresh token), or set GOOGLE_CALENDAR_SERVICE_ACCOUNT_JSON. "
                "Ensure .env is loaded (restart uvicorn after edits)."
            ),
        )
    return None


def _load_service_account_info() -> dict[str, Any]:
    raw = (settings.GOOGLE_CALENDAR_SERVICE_ACCOUNT_JSON or "").strip()
    if not raw:
        raise ValueError("GOOGLE_CALENDAR_SERVICE_ACCOUNT_JSON is empty")
    if raw.startswith("{"):
        return json.loads(raw)
    path = Path(raw)
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    raise ValueError(
        "GOOGLE_CALENDAR_SERVICE_ACCOUNT_JSON must be a path to a JSON key file or raw JSON"
    )


def _to_rfc3339_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def _meet_uri_from_event(event: dict[str, Any]) -> Optional[str]:
    if not event:
        return None
    link = event.get("hangoutLink")
    if link:
        return link
    cd = event.get("conferenceData") or {}
    for ep in cd.get("entryPoints") or []:
        if ep.get("entryPointType") == "video" and ep.get("uri"):
            return ep["uri"]
    for ep in cd.get("entryPoints") or []:
        if ep.get("uri"):
            return ep["uri"]
    return None


def _get_http_error_message(exc: BaseException) -> str:
    try:
        from googleapiclient.errors import HttpError

        if isinstance(exc, HttpError):
            content = exc.content
            if content:
                body = json.loads(content.decode("utf-8", errors="replace"))
                err = body.get("error") or {}
                msg = err.get("message")
                if msg:
                    return msg
            return str(exc) or repr(exc)
    except Exception:
        pass
    return str(exc)


def _build_credentials() -> Tuple[Optional[Any], Optional[GoogleCalendarResult]]:
    """Return (credentials, error_result)."""
    rt = (getattr(settings, "GOOGLE_CALENDAR_REFRESH_TOKEN", None) or "").strip()
    cid = (getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", None) or "").strip()
    csec = (getattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", None) or "").strip()

    if rt and cid and csec:
        try:
            from google.oauth2.credentials import Credentials
            from google.auth.transport.requests import Request

            # scopes=None: do not send scope on refresh. Requesting a scope the refresh
            # token was not minted for causes invalid_scope (e.g. token only had sign-in scopes).
            creds = Credentials(
                token=None,
                refresh_token=rt,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=cid,
                client_secret=csec,
                scopes=None,
            )
            creds.refresh(Request())
            logger.info("Google Calendar: using OAuth refresh token credentials")
            return creds, None
        except Exception as e:
            logger.error(
                f"Google Calendar OAuth refresh failed: {e}",
                exc_info=bool(settings.LOCAL),
            )
            err_text = _get_http_error_message(e)
            if "invalid_scope" in str(e).lower() or "invalid_scope" in err_text.lower():
                err_text = (
                    "OAuth refresh failed (invalid_scope). The refresh token must be issued "
                    "with Calendar access: add scope https://www.googleapis.com/auth/calendar "
                    "to your Google Cloud OAuth consent screen, re-authorize, and save a new "
                    "GOOGLE_CALENDAR_REFRESH_TOKEN. Use the same GOOGLE_OAUTH_CLIENT_ID/SECRET "
                    "as that OAuth client."
                )
            else:
                err_text = f"OAuth refresh failed: {err_text}. If Calendar calls fail with 403, "
                err_text += "ensure the token includes https://www.googleapis.com/auth/calendar."
            return None, GoogleCalendarResult(error=err_text)

    try:
        info = _load_service_account_info()
    except Exception as e:
        return None, GoogleCalendarResult(error=str(e))

    try:
        from google.oauth2 import service_account

        credentials = service_account.Credentials.from_service_account_info(
            info,
            scopes=[_CALENDAR_SCOPE],
        )
        impersonate = (getattr(settings, "GOOGLE_CALENDAR_IMPERSONATE_USER", None) or "").strip()
        if impersonate:
            credentials = credentials.with_subject(impersonate)
        logger.info("Google Calendar: using service account credentials")
        return credentials, None
    except Exception as e:
        return None, GoogleCalendarResult(error=str(e))


def _create_event_sync(
    summary: str,
    description: str,
    start: datetime,
    end: datetime,
    attendee_emails: list[str],
    *,
    include_google_meet: bool = True,
    interview_id: Optional[str] = None,
) -> GoogleCalendarResult:
    try:
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError
    except ImportError as e:
        return GoogleCalendarResult(
            error=f"Google Calendar dependencies missing: {e}. Install google-api-python-client."
        )

    credentials, err = _build_credentials()
    if err or not credentials:
        return err or GoogleCalendarResult(error="Could not load Google Calendar credentials")

    calendar_id = (getattr(settings, "GOOGLE_CALENDAR_CALENDAR_ID", None) or "primary").strip() or "primary"

    unique_emails = filter_valid_calendar_attendee_emails(attendee_emails)
    attendees = [{"email": e} for e in unique_emails]

    body: dict[str, Any] = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": _to_rfc3339_utc(start), "timeZone": "UTC"},
        "end": {"dateTime": _to_rfc3339_utc(end), "timeZone": "UTC"},
        "reminders": {"useDefault": True},
        "guestsCanInviteOthers": False,
    }
    if include_google_meet:
        body["conferenceData"] = {
            "createRequest": {
                "requestId": str(uuid.uuid4()),
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        }
    if attendees:
        body["attendees"] = attendees
    if interview_id:
        iid = str(interview_id).strip()
        if iid:
            body["extendedProperties"] = {
                "private": {INTERVIEW_PRIVATE_EXT_KEY: iid},
            }

    try:
        service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        insert_req = (
            service.events()
            .insert(
                calendarId=calendar_id,
                body=body,
                conferenceDataVersion=1 if include_google_meet else 0,
                sendUpdates="all",
            )
        )
        created = insert_req.execute()
        if not include_google_meet:
            eid = (created or {}).get("id")
            return GoogleCalendarResult(
                meet_link=None,
                calendar_created=True,
                event_id=str(eid) if eid else None,
            )

        meet = _meet_uri_from_event(created)
        # Meet link sometimes appears only on a follow-up GET (API timing).
        if not meet and created.get("id"):
            try:
                refreshed = (
                    service.events()
                    .get(
                        calendarId=calendar_id,
                        eventId=created["id"],
                        conferenceDataVersion=1,
                    )
                    .execute()
                )
                meet = _meet_uri_from_event(refreshed)
            except HttpError as e:
                logger.warning(
                    f"Google Calendar event get after insert: {_get_http_error_message(e)}"
                )

        if meet:
            # So the link is visible inside the calendar event body as well.
            try:
                service.events().patch(
                    calendarId=calendar_id,
                    eventId=created["id"],
                    body={
                        "description": (description + "\n\nGoogle Meet: " + meet).strip(),
                    },
                    sendUpdates="all",
                ).execute()
            except HttpError as e:
                logger.warning(
                    f"Google Calendar patch description: {_get_http_error_message(e)}"
                )

            eid = (created or {}).get("id")
            return GoogleCalendarResult(
                meet_link=meet,
                calendar_created=True,
                event_id=str(eid) if eid else None,
            )

        return GoogleCalendarResult(
            error="Calendar event was created but Google did not return a Meet link. "
            "Use a Google Workspace account with Meet, or check Admin console Meet settings."
        )
    except Exception as e:
        msg = _get_http_error_message(e)
        logger.error(
            f"Google Calendar API error: {msg}",
            exc_info=bool(settings.LOCAL),
        )
        return GoogleCalendarResult(error=msg)


async def _load_application_invite_row(
    application_id: str,
) -> tuple[Optional[dict], Optional[GoogleCalendarResult]]:
    app_result = await async_execute_db_action(
        """
        SELECT
            j.title AS job_title,
            TRIM(CONCAT(COALESCE(c.first_name, ''), ' ', COALESCE(c.last_name, ''))) AS candidate_name,
            COALESCE(NULLIF(TRIM(c.email), ''), NULLIF(TRIM(u.email), '')) AS candidate_email
        FROM mh_applications a
        LEFT JOIN mh_users u ON a.user_id = u.id
        LEFT JOIN mh_candidates c ON a.candidate_id = c.id
        LEFT JOIN mh_jobs j ON a.job_id = j.id
        WHERE a.id = %s
        """,
        (application_id,),
        fetchone=True,
        ServiceResult=ServiceResult,
    )
    if not app_result.success or not app_result.data:
        return None, GoogleCalendarResult(
            error="Application not found for Google Calendar invite."
        )
    return app_result.data, None


def _build_invite_fields(
    row: dict,
    interview_date: datetime,
    duration_minutes: int,
    interview_type: Any,
    notes: Optional[str],
    hr_email: Optional[str],
    extra_attendee_emails: Optional[list[str]],
    manual_meeting_link: Optional[str],
) -> Union[
    GoogleCalendarResult,
    tuple[str, str, datetime, list[str]],
]:
    job_title = (row.get("job_title") or "Position").strip()
    cand_name = (row.get("candidate_name") or "Candidate").strip()
    cand_email = (row.get("candidate_email") or "").strip()

    itype = format_interview_type_label(interview_type)
    summary = f"{itype} interview — {cand_name} ({job_title})"

    parts = [
        f"Interview type: {itype}",
        f"Role: {job_title}",
        f"Candidate: {cand_name}",
    ]
    if notes:
        parts.append(f"Notes: {notes}")
    ml = (manual_meeting_link or "").strip()
    if ml:
        parts.append(f"Meeting link: {ml}")
    description = "\n".join(parts)

    duration_minutes = max(1, int(duration_minutes or 30))
    end = interview_date + timedelta(minutes=duration_minutes)

    attendees = merge_interview_attendee_emails(
        cand_email,
        hr_email,
        extra_attendee_emails,
    )

    if not attendees:
        return GoogleCalendarResult(
            error=(
                "No valid attendee emails for the calendar invite. "
                "Fix candidate/HR emails on the application (must be real addresses), "
                "or pass valid attendee_emails."
            ),
        )

    return (summary, description, end, attendees)


def _find_event_id_by_interview_id_sync(interview_id: str) -> Optional[str]:
    """
    Find a calendar event by private extended property mustHireInterviewId=<interview_id>.
    Returns None if not found or on API error (caller may create a new event).
    """
    try:
        from googleapiclient.discovery import build
    except ImportError:
        return None

    credentials, err = _build_credentials()
    if err or not credentials:
        return None

    calendar_id = (getattr(settings, "GOOGLE_CALENDAR_CALENDAR_ID", None) or "primary").strip() or "primary"
    prop = f"{INTERVIEW_PRIVATE_EXT_KEY}={interview_id}"
    try:
        service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        # Omit timeMin/timeMax: privateExtendedProperty is unique (interview id), so no
        # calendar-wide date window is needed; avoids an arbitrary hardcoded range.
        result = (
            service.events()
            .list(
                calendarId=calendar_id,
                privateExtendedProperty=prop,
                maxResults=10,
                singleEvents=True,
            )
            .execute()
        )
    except Exception as e:
        logger.warning(
            "Google Calendar: event lookup by interview id failed: %s",
            _get_http_error_message(e),
            exc_info=bool(settings.LOCAL),
        )
        return None
    items = result.get("items") or []
    if not items:
        return None
    eid = (items[0] or {}).get("id")
    return str(eid) if eid else None


def _sync_interview_update_or_create(
    interview_id: str,
    summary: str,
    description: str,
    start: datetime,
    end: datetime,
    attendee_emails: list[str],
    *,
    include_google_meet: bool,
    replace_attendees: bool = True,
) -> GoogleCalendarResult:
    eid = _find_event_id_by_interview_id_sync(interview_id)
    if eid:
        r = _update_event_sync(
            eid,
            summary=summary,
            description=description,
            start=start,
            end=end,
            attendee_emails=attendee_emails,
            patch_attendees=replace_attendees,
        )
        if r.calendar_updated:
            return r
        if r.not_found:
            return _create_event_sync(
                summary=summary,
                description=description,
                start=start,
                end=end,
                attendee_emails=attendee_emails,
                include_google_meet=include_google_meet,
                interview_id=interview_id,
            )
        return r
    return _create_event_sync(
        summary=summary,
        description=description,
        start=start,
        end=end,
        attendee_emails=attendee_emails,
        include_google_meet=include_google_meet,
        interview_id=interview_id,
    )


def _update_event_sync(
    event_id: str,
    summary: str,
    description: str,
    start: datetime,
    end: datetime,
    attendee_emails: list[str],
    *,
    patch_attendees: bool = True,
) -> GoogleCalendarResult:
    try:
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError
    except ImportError as e:
        return GoogleCalendarResult(
            error=f"Google Calendar dependencies missing: {e}. Install google-api-python-client."
        )

    credentials, err = _build_credentials()
    if err or not credentials:
        return err or GoogleCalendarResult(error="Could not load Google Calendar credentials")

    calendar_id = (getattr(settings, "GOOGLE_CALENDAR_CALENDAR_ID", None) or "primary").strip() or "primary"
    body: dict[str, Any] = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": _to_rfc3339_utc(start), "timeZone": "UTC"},
        "end": {"dateTime": _to_rfc3339_utc(end), "timeZone": "UTC"},
        "reminders": {"useDefault": True},
        "guestsCanInviteOthers": False,
    }
    if patch_attendees:
        unique_emails = filter_valid_calendar_attendee_emails(attendee_emails)
        attendees = [{"email": e} for e in unique_emails]
        if attendees:
            body["attendees"] = attendees
    try:
        service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        service.events().patch(
            calendarId=calendar_id,
            eventId=event_id,
            body=body,
            sendUpdates="all",
        ).execute()
        return GoogleCalendarResult(calendar_updated=True, event_id=event_id)
    except Exception as e:
        try:
            from googleapiclient.errors import HttpError

            if isinstance(e, HttpError) and getattr(e.resp, "status", None) == 404:
                return GoogleCalendarResult(not_found=True)
        except Exception:
            pass
        msg = _get_http_error_message(e)
        logger.error(
            f"Google Calendar event update: {msg}",
            exc_info=bool(settings.LOCAL),
        )
        return GoogleCalendarResult(error=msg)


async def try_create_interview_calendar_event(
    *,
    application_id: str,
    interview_id: Optional[str] = None,
    interview_date: datetime,
    duration_minutes: int,
    interview_type: Any,
    notes: Optional[str],
    hr_email: Optional[str],
    extra_attendee_emails: Optional[list[str]] = None,
    manual_meeting_link: Optional[str] = None,
    include_google_meet: bool = False,
) -> GoogleCalendarResult:
    """
    Create a Google Calendar event for the interview.
    When include_google_meet is True, attach a Google Meet conference and return meet_link.
    When False (default), create a normal calendar invite without Meet.
    If manual_meeting_link is set (e.g. Meet from POST /interviews/google-meet-link), it is added to the event description so invitees see the link.
    When interview_id is set, a private extended property (mustHireInterviewId) is written so
    PUT /interviews/{id} can update this event without storing the Calendar event id in the DB.
    """
    blocked = calendar_integration_blocked_result()
    if blocked:
        return blocked

    row, err = await _load_application_invite_row(application_id)
    if err or not row:
        return err or GoogleCalendarResult(error="Application not found for Google Calendar invite.")
    built = _build_invite_fields(
        row,
        interview_date=interview_date,
        duration_minutes=duration_minutes,
        interview_type=interview_type,
        notes=notes,
        hr_email=hr_email,
        extra_attendee_emails=extra_attendee_emails,
        manual_meeting_link=manual_meeting_link,
    )
    if isinstance(built, GoogleCalendarResult):
        return built
    summary, description, end, attendees = built

    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        None,
        lambda: _create_event_sync(
            summary=summary,
            description=description,
            start=interview_date,
            end=end,
            attendee_emails=attendees,
            include_google_meet=include_google_meet,
            interview_id=interview_id,
        ),
    )


async def try_update_interview_calendar_event(
    *,
    interview_id: str,
    application_id: str,
    interview_date: datetime,
    duration_minutes: int,
    interview_type: Any,
    notes: Optional[str],
    hr_email: Optional[str],
    extra_attendee_emails: Optional[list[str]] = None,
    manual_meeting_link: Optional[str] = None,
    include_google_meet: bool = False,
    replace_calendar_attendees: bool = True,
) -> GoogleCalendarResult:
    """
    Update the Google Calendar event for this interview: find it by private property
    mustHireInterviewId, patch it, or create if missing (e.g. first sync after create had no id tag).
    If replace_calendar_attendees is False, the event PATCH omits the attendees list so Google
    leaves existing participants unchanged (use when the API client did not send ``attendee_emails``).
    """
    blocked = calendar_integration_blocked_result()
    if blocked:
        return blocked

    row, err = await _load_application_invite_row(application_id)
    if err or not row:
        return err or GoogleCalendarResult(error="Application not found for Google Calendar invite.")
    built = _build_invite_fields(
        row,
        interview_date=interview_date,
        duration_minutes=duration_minutes,
        interview_type=interview_type,
        notes=notes,
        hr_email=hr_email,
        extra_attendee_emails=(
            extra_attendee_emails if replace_calendar_attendees else None
        ),
        manual_meeting_link=manual_meeting_link,
    )
    if isinstance(built, GoogleCalendarResult):
        return built
    summary, description, end, attendees = built

    loop = asyncio.get_running_loop()
    rc = replace_calendar_attendees
    return await loop.run_in_executor(
        None,
        lambda: _sync_interview_update_or_create(
            interview_id=interview_id,
            summary=summary,
            description=description,
            start=interview_date,
            end=end,
            attendee_emails=attendees,
            include_google_meet=include_google_meet,
            replace_attendees=rc,
        ),
    )


async def create_standalone_google_meet_link(
    *,
    title: Optional[str] = None,
    duration_minutes: int = 30,
) -> GoogleCalendarResult:
    """
    Create a minimal Calendar event with Meet and return only the Meet URL.
    Does not require an application or attendee emails; use the URL as meeting_link when creating an interview.
    """
    blocked = calendar_integration_blocked_result()
    if blocked:
        return blocked

    summary = (title or "Interview").strip() or "Interview"
    duration_minutes = max(1, int(duration_minutes or 30))
    start = datetime.now(timezone.utc) + timedelta(minutes=1)
    end = start + timedelta(minutes=duration_minutes)
    description = (
        "Google Meet link for scheduling. "
        "You can edit or remove this calendar event after copying the link."
    )

    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        None,
        lambda: _create_event_sync(
            summary=summary,
            description=description,
            start=start,
            end=end,
            attendee_emails=[],
            include_google_meet=True,
        ),
    )
