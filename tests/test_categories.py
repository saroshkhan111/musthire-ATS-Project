"""
Categories API Tests
Author: Sarosh Khan
"""
import time
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestGetCategories:
    async def test_returns_list(self, client: AsyncClient):
        response = await client.get("/categories")
        assert response.status_code == 200

    async def test_invalid_id(self, client: AsyncClient):
        response = await client.get("/categories/invalid-id")
        assert response.status_code in [400, 404, 422]


class TestCreateCategory:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.post("/categories", json={"name": "Test"})
        assert response.status_code in [401, 403, 422]

    async def test_hr_can_create(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.post("/categories", json={"name": f"Test Cat {int(time.time())}"}, headers=hr_headers)
        assert response.status_code in [200, 201, 400, 409]

    async def test_candidate_forbidden(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.post("/categories", json={"name": "Test"}, headers=candidate_headers)
        assert response.status_code == 403

    async def test_missing_name(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.post("/categories", json={}, headers=hr_headers)
        assert response.status_code == 422


class TestUpdateCategory:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.put("/categories/some-id", json={"name": "Updated"})
        assert response.status_code in [401, 403, 422]

    async def test_candidate_forbidden(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.put("/categories/00000000-0000-0000-0000-000000000000", json={"name": "Updated"}, headers=candidate_headers)
        assert response.status_code == 403

    async def test_invalid_id(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.put("/categories/invalid-id", json={"name": "Updated"}, headers=hr_headers)
        assert response.status_code in [400, 404, 422]


class TestDeleteCategory:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.delete("/categories/some-id")
        assert response.status_code in [401, 403, 422]

    async def test_candidate_forbidden(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.delete("/categories/00000000-0000-0000-0000-000000000000", headers=candidate_headers)
        assert response.status_code == 403

    async def test_invalid_id(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.delete("/categories/invalid-id", headers=hr_headers)
        assert response.status_code in [400, 404, 422]
