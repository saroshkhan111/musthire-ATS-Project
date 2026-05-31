"""Manager and HR parity tests."""

from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

import pytest
from httpx import AsyncClient
from core.permissions import get_permissions_for_role
from dependencies.token_manager import token_manager
from modules.utils.cfrf_token import create_csrf_token

pytestmark = pytest.mark.anyio


def _create_fake_user_token(role: str) -> str:
    user_data = {
        "id": str(uuid.uuid4()),
        "email": f"{role}@parity.test",
        "username": f"{role}_parity_user",
        "role": role,
        "is_active": True,
        "is_email_verified": True,
        "is_profile_complete": True,
        "permissions": get_permissions_for_role(role),
    }
    return token_manager.create_access_token(data=user_data)


@pytest.fixture
def hr_headers_fake():
    return {
        "Authorization": f"Bearer {_create_fake_user_token('hr')}",
        "X-CSRF-Token": create_csrf_token(),
    }


@pytest.fixture
def manager_headers_fake():
    return {
        "Authorization": f"Bearer {_create_fake_user_token('manager')}",
        "X-CSRF-Token": create_csrf_token(),
    }


@pytest.fixture
def candidate_headers_fake():
    return {
        "Authorization": f"Bearer {_create_fake_user_token('candidate')}",
        "X-CSRF-Token": create_csrf_token(),
    }


async def _assert_same_status_code(
    client: AsyncClient,
    method: str,
    url: str,
    hr_headers: dict,
    manager_headers: dict,
    **kwargs,
):
    hr_response = await client.request(method, url, headers=hr_headers, **kwargs)
    manager_response = await client.request(method, url, headers=manager_headers, **kwargs)

    assert hr_response.status_code == manager_response.status_code, (
        f"HR returned {hr_response.status_code} while Manager returned "
        f"{manager_response.status_code} for {method} {url}"
    )
    assert manager_response.status_code != 403, f"Manager must not be forbidden for {method} {url}"


class TestManagerPermissionsEquality:
    """Manager and HR should now have the same effective permissions."""

    def test_manager_permissions_match_hr_exactly(self):
        from core.permissions import ROLE_PERMISSIONS

        assert ROLE_PERMISSIONS["manager"] == ROLE_PERMISSIONS["hr"]

    def test_hr_and_manager_share_dashboard_permissions(self):
        from core.permissions import ROLE_PERMISSIONS, Permission

        hr_perms = ROLE_PERMISSIONS["hr"]
        manager_perms = ROLE_PERMISSIONS["manager"]

        assert Permission.DASH_HR in hr_perms
        assert Permission.DASH_MANAGER in hr_perms
        assert Permission.DASH_HR in manager_perms
        assert Permission.DASH_MANAGER in manager_perms

    def test_interview_delete_permission_exists_for_hr_and_manager(self):
        from core.permissions import ROLE_PERMISSIONS, Permission

        assert Permission.INT_DELETE in ROLE_PERMISSIONS["hr"]
        assert Permission.INT_DELETE in ROLE_PERMISSIONS["manager"]
        assert Permission.INT_DELETE in ROLE_PERMISSIONS["admin"]

    def test_admin_permissions_still_include_admin_only_capabilities(self):
        from core.permissions import ROLE_PERMISSIONS, Permission

        admin_perms = ROLE_PERMISSIONS["admin"]
        assert Permission.USERS_CREATE in admin_perms
        assert Permission.USERS_VIEW in admin_perms
        assert Permission.USERS_UPDATE in admin_perms
        assert Permission.USERS_DELETE in admin_perms
        assert Permission.DASH_ADMIN in admin_perms


class TestManagerHrRouteParity:
    """Key APIs should behave the same for HR and Manager."""

    async def test_departments_create_parity(self, client: AsyncClient, hr_headers_fake: dict, manager_headers_fake: dict):
        await _assert_same_status_code(
            client,
            "POST",
            "/departments",
            hr_headers_fake,
            manager_headers_fake,
            json={"name": "Parity Department", "description": "permission parity test"},
        )

    async def test_categories_create_parity(self, client: AsyncClient, hr_headers_fake: dict, manager_headers_fake: dict):
        await _assert_same_status_code(
            client,
            "POST",
            "/categories",
            hr_headers_fake,
            manager_headers_fake,
            json={"name": "parity-category", "description": "permission parity test"},
        )

    async def test_hr_dashboard_parity(self, client: AsyncClient, hr_headers_fake: dict, manager_headers_fake: dict):
        await _assert_same_status_code(client, "GET", "/hr-dashboard/stats", hr_headers_fake, manager_headers_fake)

    async def test_manager_dashboard_parity(self, client: AsyncClient, hr_headers_fake: dict, manager_headers_fake: dict):
        await _assert_same_status_code(
            client,
            "GET",
            "/Manager-dashboard/recruiters",
            hr_headers_fake,
            manager_headers_fake,
            params={"start_date": "2024-01-01", "end_date": "2024-12-31"},
        )

    async def test_application_reprocess_parity(self, client: AsyncClient, hr_headers_fake: dict, manager_headers_fake: dict):
        await _assert_same_status_code(
            client,
            "POST",
            "/applications/reprocess-scores",
            hr_headers_fake,
            manager_headers_fake,
            params={"lookback_hours": 0},
        )

    async def test_interview_create_parity(self, client: AsyncClient, hr_headers_fake: dict, manager_headers_fake: dict):
        await _assert_same_status_code(
            client,
            "POST",
            "/interviews",
            hr_headers_fake,
            manager_headers_fake,
            json={
                "application_id": "00000000-0000-0000-0000-000000000000",
                "interview_date": "2026-01-01T10:00:00",
                "duration": 30,
                "interview_type": "hr",
            },
        )

    async def test_interview_update_parity(
        self,
        client: AsyncClient,
        hr_headers_fake: dict,
        manager_headers_fake: dict,
        monkeypatch,
    ):
        from modules.interviews import routes as interview_routes

        monkeypatch.setattr(
            interview_routes,
            "update_interview_db",
            lambda db, interview_id, body: SimpleNamespace(
                id=interview_id,
                application_id="00000000-0000-0000-0000-000000000000",
                interview_date=datetime.now(timezone.utc),
                duration=body.duration or 30,
                meeting_link=None,
                notes=None,
                interview_type="hr",
                status="scheduled",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                hr_remarks=None,
            ),
        )
        monkeypatch.setattr(
            interview_routes,
            "get_interview",
            lambda db, interview_id: {"interview_date": None, "notes": None},
        )

        async def _noop_send_interview_updated_email(**kwargs):
            return None

        monkeypatch.setattr(
            interview_routes.mailer,
            "send_interview_updated_email",
            _noop_send_interview_updated_email,
        )

        await _assert_same_status_code(
            client,
            "PUT",
            "/interviews/00000000-0000-0000-0000-000000000000",
            hr_headers_fake,
            manager_headers_fake,
            json={"duration": 45},
        )

    async def test_interview_status_update_parity(
        self,
        client: AsyncClient,
        hr_headers_fake: dict,
        manager_headers_fake: dict,
        monkeypatch,
    ):
        from modules.interviews import routes as interview_routes

        monkeypatch.setattr(
            interview_routes,
            "update_interview_status_db",
            lambda db, interview_id, status_id, current_user_id, remarks=None: SimpleNamespace(
                id=interview_id,
                application_id="00000000-0000-0000-0000-000000000000",
                interview_date=datetime.now(timezone.utc),
                duration=30,
                meeting_link=None,
                notes=None,
                interview_type="hr",
                status="accepted",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                hr_remarks=remarks,
            ),
        )

        await _assert_same_status_code(
            client,
            "POST",
            "/interviews/00000000-0000-0000-0000-000000000000/status",
            hr_headers_fake,
            manager_headers_fake,
            json={"status_id": 2, "remarks": "status update"},
        )

    async def test_interview_delete_parity(
        self,
        client: AsyncClient,
        hr_headers_fake: dict,
        manager_headers_fake: dict,
        monkeypatch,
    ):
        from modules.interviews import routes as interview_routes

        monkeypatch.setattr(interview_routes, "delete_interview", lambda db, interview_id: False)

        await _assert_same_status_code(
            client,
            "DELETE",
            "/interviews/00000000-0000-0000-0000-000000000000",
            hr_headers_fake,
            manager_headers_fake,
        )


class TestRegressionCoverage:
    """Unrelated roles should not gain HR/Manager capabilities."""

    async def test_candidate_cannot_create_departments(self, client: AsyncClient, candidate_headers_fake: dict):
        response = await client.post(
            "/departments",
            json={"name": "Candidate Blocked", "description": "should fail"},
            headers=candidate_headers_fake,
        )
        assert response.status_code == 403

    async def test_candidate_cannot_create_interviews(self, client: AsyncClient, candidate_headers_fake: dict):
        response = await client.post(
            "/interviews",
            json={
                "application_id": "00000000-0000-0000-0000-000000000000",
                "interview_date": "2026-01-01T10:00:00",
                "duration": 30,
                "interview_type": "hr",
            },
            headers=candidate_headers_fake,
        )
        assert response.status_code == 403
