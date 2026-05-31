"""
Applications API Tests
Author: Sarosh Khan
"""
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestGetApplications:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/applications")
        assert response.status_code in [401, 403, 422]

    async def test_hr_can_access(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/applications", headers=hr_headers)
        assert response.status_code == 200

    async def test_candidate_can_access(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.get("/applications", headers=candidate_headers)
        assert response.status_code == 200

    async def test_pagination(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/applications", params={"page": 1, "page_size": 10}, headers=hr_headers)
        assert response.status_code == 200

    async def test_filter_by_status(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/applications", params={"status": "pending"}, headers=hr_headers)
        assert response.status_code == 200


class TestGetApplicationById:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/applications/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]

    async def test_invalid_id(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/applications/invalid-id", headers=hr_headers)
        assert response.status_code in [400, 404, 422, 500]

    async def test_nonexistent(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/applications/00000000-0000-0000-0000-000000000000", headers=hr_headers)
        assert response.status_code == 404


class TestCreateApplication:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.post("/applications", json={"job_id": "00000000-0000-0000-0000-000000000000"})
        assert response.status_code in [401, 403, 422]


class TestUpdateApplication:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.put("/applications/00000000-0000-0000-0000-000000000000", json={"status": "reviewed"})
        assert response.status_code in [401, 403, 422]


class TestDeleteApplication:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.delete("/applications/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]


class TestStatusList:
    async def test_returns_list(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/status-list", headers=hr_headers)
        assert response.status_code == 200


class TestStatusOperations:
    async def test_get_history_no_auth(self, client: AsyncClient):
        response = await client.get("/00000000-0000-0000-0000-000000000000/status-history")
        assert response.status_code in [401, 403, 404, 422]

    async def test_add_status_no_auth(self, client: AsyncClient):
        response = await client.post("/00000000-0000-0000-0000-000000000000/status", json={"status": "reviewed"})
        assert response.status_code in [401, 403, 404, 422]
