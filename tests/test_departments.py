"""
Departments API Tests
Author: Sarosh Khan
"""
import time
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestGetDepartments:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/departments")
        assert response.status_code in [401, 403, 422]

    async def test_hr_can_access(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/departments", headers=hr_headers)
        assert response.status_code == 200


class TestGetDepartmentById:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/departments/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]

    async def test_nonexistent(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/departments/00000000-0000-0000-0000-000000000000", headers=hr_headers)
        assert response.status_code in [404, 422]

    async def test_invalid_format(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/departments/invalid-id", headers=hr_headers)
        assert response.status_code == 422


class TestCreateDepartment:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.post("/departments", json={"name": "Test"})
        assert response.status_code in [401, 403, 422]

    async def test_hr_can_create(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.post("/departments", json={"name": f"Test Dept {int(time.time())}"}, headers=hr_headers)
        assert response.status_code in [200, 201, 400, 409]

    async def test_candidate_forbidden(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.post("/departments", json={"name": "Test"}, headers=candidate_headers)
        assert response.status_code == 403

    async def test_missing_name(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.post("/departments", json={}, headers=hr_headers)
        assert response.status_code == 422


class TestUpdateDepartment:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.put("/departments/some-id", json={"name": "Updated"})
        assert response.status_code in [401, 403, 422]

    async def test_candidate_forbidden(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.put("/departments/00000000-0000-0000-0000-000000000000", json={"name": "Updated"}, headers=candidate_headers)
        assert response.status_code in [403, 422]

    async def test_nonexistent(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.put("/departments/00000000-0000-0000-0000-000000000000", json={"name": "Updated"}, headers=hr_headers)
        assert response.status_code in [404, 422]


class TestDeleteDepartment:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.delete("/departments/some-id")
        assert response.status_code in [401, 403, 422]

    async def test_candidate_forbidden(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.delete("/departments/00000000-0000-0000-0000-000000000000", headers=candidate_headers)
        assert response.status_code in [403, 422]

    async def test_nonexistent(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.delete("/departments/00000000-0000-0000-0000-000000000000", headers=hr_headers)
        assert response.status_code in [404, 422]
