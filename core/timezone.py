"""
Central timezone utility for the application.

All datetime values must be stored in UTC. This module provides helpers to:
  - Get current UTC time (always use now_utc() instead of datetime.utcnow() or datetime.now())
  - Convert user-provided local datetime to UTC before saving to DB
  - Convert UTC datetime back to local timezone for display
  - Format datetime for email with both local and UTC representations

**Interview / API contract (product default):**
  - The frontend sends ``interview_date`` as **UTC** (ISO-8601 with ``Z`` or an explicit UTC offset).
  - The backend normalizes to UTC via ``interview_datetime_to_utc`` (aware → ``astimezone(UTC)``).
  - Clients do **not** send an IANA timezone; emails use :data:`INTERVIEW_EMAIL_IANA` (``UTC``) for the
    "local" line so both lines stay unambiguous. **Legacy** naive datetimes are treated as **UTC wall
    clock** (same IANA), not a regional zone.
  - Display in the candidate's local TZ remains a **frontend** responsibility for UI; the API/DB stay UTC.
"""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

APP_TZ = timezone.utc

# Fallback used when the client does not provide a display timezone.
INTERVIEW_EMAIL_IANA = "UTC"


def now_utc() -> datetime:
    """Return current UTC-aware datetime. Use this everywhere instead of datetime.utcnow()."""
    return datetime.now(tz=APP_TZ)


def validate_timezone_name(timezone_name: str) -> str:
    """Validate and return an IANA timezone name."""
    try:
        ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        raise ValueError(f"Unknown timezone: '{timezone_name}'. Use IANA format e.g. 'Asia/Karachi'.")
    return timezone_name


def interview_datetime_to_utc(
    dt: datetime,
    naive_timezone_name: str = INTERVIEW_EMAIL_IANA,
) -> datetime:
    """
    Normalize ``interview_date`` (or similar) to UTC for ``TIMESTAMPTZ`` storage.

    - **Timezone-aware** (e.g. ISO string with ``Z`` from the client): convert that **instant**
      to UTC only — ``naive_timezone_name`` is **not** applied (avoids double conversion when the FE
      already sent UTC).
    - **Naive** (legacy): treat as wall-clock time in ``naive_timezone_name`` (default ``UTC``) and
      convert via :func:`to_utc`.
    """
    if dt.tzinfo is None:
        return to_utc(dt, naive_timezone_name)
    return dt.astimezone(APP_TZ)


def to_utc(dt: datetime, timezone_name: str) -> datetime:
    """
    Convert a naive or tz-aware datetime from the given timezone to UTC.

    Example:
        Nigeria (Africa/Lagos) 10:00 → 09:00 UTC
        Pakistan (Asia/Karachi) 10:00 → 05:00 UTC
    """
    tz = ZoneInfo(validate_timezone_name(timezone_name))

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(APP_TZ)


def to_local(dt: datetime, timezone_name: str) -> datetime:
    """Convert a UTC-aware datetime to the given local timezone for display."""
    tz = ZoneInfo(validate_timezone_name(timezone_name))

    return dt.astimezone(tz)


def format_for_email(dt_utc: datetime, timezone_name: str) -> dict:
    """
    Return formatted time strings for email display.
    Shows both the user's local time and UTC so there is no ambiguity.

    Returns a dict with keys:
      local_str  – e.g. "Thursday, May 01, 2025 at 10:00 AM (Africa/Lagos)"
      utc_str    – e.g. "Thursday, May 01, 2025 at 09:00 AM UTC"
      local_dt   – datetime object in local tz
      utc_dt     – datetime object in UTC
    """
    timezone_name = validate_timezone_name(timezone_name or INTERVIEW_EMAIL_IANA)
    utc_dt = interview_datetime_to_utc(dt_utc)
    local_dt = to_local(utc_dt, timezone_name)
    return {
        "local_str": f"{local_dt.strftime('%A, %B %d, %Y at %I:%M %p')} ({timezone_name})",
        "utc_str": f"{utc_dt.strftime('%A, %B %d, %Y at %I:%M %p')} UTC",
        "local_dt": local_dt,
        "utc_dt": utc_dt,
    }
