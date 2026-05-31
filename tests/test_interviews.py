"""
Interviews API Tests
Author: Sarosh Khan
"""
import pytest
from datetime import datetime, timezone as dt_timezone
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


# =============================================================================
# TIMEZONE UTILITY UNIT TESTS
# =============================================================================

class TestTimezoneUtils:
    """Verify core/timezone.py converts datetimes correctly to UTC."""

    def test_pakistan_naive_to_utc(self):
        """Pakistan 10:00 AM (Asia/Karachi, UTC+5) → 05:00 UTC"""
        from core.timezone import to_utc
        dt = datetime(2025, 5, 1, 10, 0, 0)
        result = to_utc(dt, "Asia/Karachi")
        assert result.hour == 5
        assert result.tzinfo is not None

    def test_nigeria_naive_to_utc(self):
        """Nigeria 10:00 AM (Africa/Lagos, UTC+1) → 09:00 UTC"""
        from core.timezone import to_utc
        dt = datetime(2025, 5, 1, 10, 0, 0)
        result = to_utc(dt, "Africa/Lagos")
        assert result.hour == 9
        assert result.tzinfo is not None

    def test_utc_input_unchanged(self):
        """UTC datetime should remain at same hour after conversion."""
        from core.timezone import to_utc
        dt = datetime(2025, 5, 1, 9, 0, 0)
        result = to_utc(dt, "UTC")
        assert result.hour == 9

    def test_now_utc_is_aware(self):
        """now_utc() must always return a timezone-aware datetime."""
        from core.timezone import now_utc
        dt = now_utc()
        assert dt.tzinfo is not None

    def test_no_naive_datetime_from_now_utc(self):
        """now_utc() must never return a naive datetime."""
        from core.timezone import now_utc
        dt = now_utc()
        assert dt.utcoffset() is not None

    def test_invalid_timezone_raises(self):
        """Invalid timezone name must raise ValueError."""
        from core.timezone import to_utc
        with pytest.raises(ValueError, match="Unknown timezone"):
            to_utc(datetime(2025, 5, 1, 10, 0, 0), "Invalid/Zone")

    def test_format_for_email_contains_both_times(self):
        """format_for_email must return both local_str and utc_str."""
        from core.timezone import to_utc, format_for_email
        dt_local = datetime(2025, 5, 1, 10, 0, 0)
        dt_utc = to_utc(dt_local, "Asia/Karachi")
        result = format_for_email(dt_utc, "Asia/Karachi")
        assert "UTC" in result["utc_str"]
        assert "Asia/Karachi" in result["local_str"]
        assert "10:00 AM" in result["local_str"]
        assert "05:00 AM" in result["utc_str"]

    def test_format_for_email_new_york_dst(self):
        """IANA zones should apply DST rules automatically for email display."""
        from core.timezone import format_for_email

        dt_utc = datetime(2025, 7, 1, 15, 0, 0, tzinfo=dt_timezone.utc)
        result = format_for_email(dt_utc, "America/New_York")

        assert "America/New_York" in result["local_str"]
        assert "11:00 AM" in result["local_str"]
        assert "03:00 PM" in result["utc_str"]

    def test_cross_region_pakistan_hr_nigeria_candidate(self):
        """
        Pakistan HR schedules at 10:00 AM PKT.
        Nigeria candidate must see 06:00 AM WAT (UTC+1).
        UTC stored must be 05:00.
        """
        from core.timezone import to_utc, to_local
        hr_local = datetime(2025, 5, 1, 10, 0, 0)
        stored_utc = to_utc(hr_local, "Asia/Karachi")
        assert stored_utc.hour == 5

        candidate_local = to_local(stored_utc, "Africa/Lagos")
        assert candidate_local.hour == 6

    def test_interview_datetime_aware_utc_skips_local_reinterpretation(self):
        """FE sends UTC (Z); backend must not reinterpret that instant using a regional zone."""
        from core.timezone import interview_datetime_to_utc

        dt = datetime(2026, 4, 22, 15, 30, 0, tzinfo=dt_timezone.utc)
        result = interview_datetime_to_utc(dt)
        assert result.utcoffset().total_seconds() == 0
        assert result.hour == 15
        assert result.minute == 30

    def test_interview_datetime_naive_treated_as_utc_wall_clock(self):
        """Legacy naive datetime is interpreted as UTC wall clock (default)."""
        from core.timezone import interview_datetime_to_utc

        dt = datetime(2025, 5, 1, 10, 0, 0)
        result = interview_datetime_to_utc(dt)
        assert result.hour == 10
        assert result.utcoffset().total_seconds() == 0

    def test_create_schema_accepts_display_timezone(self):
        """Interview create payload accepts a valid IANA display timezone."""
        from modules.interviews.schemas import InterviewCreate

        payload = InterviewCreate(
            application_id="00000000-0000-0000-0000-000000000000",
            interview_date=datetime(2025, 5, 1, 5, 0, 0, tzinfo=dt_timezone.utc),
            interview_type="technical",
            display_timezone="Asia/Karachi",
        )

        assert payload.display_timezone == "Asia/Karachi"

    def test_create_schema_rejects_invalid_display_timezone(self):
        """Invalid IANA display timezone should fail request validation."""
        from pydantic import ValidationError
        from modules.interviews.schemas import InterviewCreate

        with pytest.raises(ValidationError):
            InterviewCreate(
                application_id="00000000-0000-0000-0000-000000000000",
                interview_date=datetime(2025, 5, 1, 5, 0, 0, tzinfo=dt_timezone.utc),
                interview_type="technical",
                display_timezone="Invalid/Zone",
            )

    def test_update_schema_rejects_invalid_display_timezone(self):
        """Interview update payload also validates display timezone."""
        from pydantic import ValidationError
        from modules.interviews.schemas import InterviewUpdate

        with pytest.raises(ValidationError):
            InterviewUpdate(display_timezone="Invalid/Zone")


class TestInterviewStatusList:
    async def test_returns_data(self, client: AsyncClient):
        response = await client.get("/interviews/status-list")
        assert response.status_code == 200


class TestListInterviews:
    async def test_missing_hr_id(self, client: AsyncClient):
        # Endpoint requires authentication, so 401 is expected without token
        response = await client.get("/interviews")
        assert response.status_code in [401, 422]

    async def test_with_hr_id(self, client: AsyncClient):
        # Endpoint requires authentication, so 401 is expected without token
        response = await client.get("/interviews", params={"hr_id": "00000000-0000-0000-0000-000000000000"})
        assert response.status_code in [200, 401, 404]


class TestGetInterviewById:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/interviews/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]

    async def test_nonexistent(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/interviews/00000000-0000-0000-0000-000000000000", headers=hr_headers)
        assert response.status_code == 404


class TestCreateInterview:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.post("/interviews", json={"application_id": "00000000-0000-0000-0000-000000000000", "scheduled_at": "2024-12-01T10:00:00"})
        assert response.status_code in [401, 403, 422]

    async def test_missing_fields(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.post("/interviews", json={}, headers=hr_headers)
        assert response.status_code == 422

    async def test_candidate_forbidden_wrong_body_still_403(
        self, client: AsyncClient, candidate_headers: dict
    ):
        """Candidate + invalid JSON shape must return 403, not 422."""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.post(
            "/interviews",
            json={
                "candidate_id": "00000000-0000-0000-0000-000000000000",
                "job_id": "00000000-0000-0000-0000-000000000001",
                "scheduled_at": "2026-01-01T10:00:00",
                "interview_type": "video",
            },
            headers=candidate_headers,
        )
        assert response.status_code == 403

    async def test_candidate_forbidden_valid_body_403(
        self, client: AsyncClient, candidate_headers: dict
    ):
        """Candidate + valid InterviewCreate body must still return 403."""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.post(
            "/interviews",
            json={
                "application_id": "00000000-0000-0000-0000-000000000000",
                "interview_date": "2026-01-01T10:00:00Z",
                "duration": 30,
                "interview_type": "hr",
            },
            headers=candidate_headers,
        )
        assert response.status_code == 403


class TestUpdateInterview:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.put("/interviews/00000000-0000-0000-0000-000000000000", json={"status": "completed"})
        assert response.status_code in [401, 403, 422]


class TestDeleteInterview:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.delete("/interviews/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]

    async def test_nonexistent(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.delete("/interviews/00000000-0000-0000-0000-000000000000", headers=hr_headers)
        assert response.status_code == 404


class TestInterviewRemarks:
    async def test_get_remarks_no_auth(self, client: AsyncClient):
        response = await client.get("/interviews/00000000-0000-0000-0000-000000000000/remarks")
        assert response.status_code in [401, 403, 422]

    async def test_add_remark_no_auth(self, client: AsyncClient):
        response = await client.post("/interviews/00000000-0000-0000-0000-000000000000/remarks", json={"content": "Test"})
        assert response.status_code in [401, 403, 422]

    async def test_add_remark_missing_content(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.post("/interviews/00000000-0000-0000-0000-000000000000/remarks", json={}, headers=hr_headers)
        assert response.status_code == 422


class TestInterviewStatus:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.post("/interviews/00000000-0000-0000-0000-000000000000/status", json={"status": "completed"})
        assert response.status_code in [401, 403, 422]


class TestInterviewHistory:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/interviews/00000000-0000-0000-0000-000000000000/status-history")
        assert response.status_code in [401, 403, 422]
