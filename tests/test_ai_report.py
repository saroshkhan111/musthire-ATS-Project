"""AI interview assessment report API tests."""
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestInterviewReport:
    async def test_without_auth_redirects_or_denied(self, client: AsyncClient):
        response = await client.get(
            "/ai-report/report/00000000-0000-0000-0000-000000000000/00000000-0000-0000-0000-000000000001",
            follow_redirects=False,
        )
        assert response.status_code in [302, 503]

    async def test_invalid_uuid(self, client: AsyncClient):
        response = await client.get(
            "/ai-report/report/invalid-uuid/00000000-0000-0000-0000-000000000001"
        )
        assert response.status_code == 422

    async def test_report_link_requires_auth(self, client: AsyncClient):
        response = await client.get(
            "/ai-report/link",
            params={
                "application_id": "00000000-0000-0000-0000-000000000000",
                "interview_id": "00000000-0000-0000-0000-000000000001",
            },
        )
        assert response.status_code in [401, 403, 422]
