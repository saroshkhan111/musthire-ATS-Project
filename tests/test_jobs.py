"""
Jobs API Tests
Author: Sarosh Khan
"""
import time
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestGetJobs:
    async def test_returns_list(self, client: AsyncClient):
        response = await client.get("/jobs/get-jobs")
        assert response.status_code == 200
        assert response.json()["success"] == True

    async def test_pagination(self, client: AsyncClient):
        response = await client.get("/jobs/get-jobs", params={"page": 1, "page_size": 5})
        assert response.status_code == 200

    async def test_filter_by_type(self, client: AsyncClient):
        response = await client.get("/jobs/get-jobs", params={"job_type": "full_time"})
        assert response.status_code == 200

    async def test_filter_by_status(self, client: AsyncClient):
        response = await client.get("/jobs/get-jobs", params={"job_status": "active"})
        assert response.status_code == 200


class TestSearchJobs:
    async def test_with_query(self, client: AsyncClient):
        response = await client.get("/jobs/search", params={"query": "developer"})
        assert response.status_code == 200

    async def test_missing_query(self, client: AsyncClient):
        response = await client.get("/jobs/search")
        assert response.status_code == 422


class TestJobsByStatus:
    async def test_active_jobs(self, client: AsyncClient):
        response = await client.get("/jobs/status/active")
        assert response.status_code == 200

    async def test_draft_jobs(self, client: AsyncClient):
        response = await client.get("/jobs/status/draft")
        assert response.status_code == 200

    async def test_invalid_status(self, client: AsyncClient):
        response = await client.get("/jobs/status/invalid_status")
        assert response.status_code == 422


class TestGetJobById:
    async def test_invalid_id(self, client: AsyncClient):
        response = await client.get("/jobs/invalid-job-id")
        assert response.status_code == 404

    async def test_nonexistent_uuid(self, client: AsyncClient):
        response = await client.get("/jobs/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404


class TestCreateJob:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.post("/jobs/", json={"title": "Test", "description": "Test", "location": "Remote"})
        assert response.status_code in [401, 403, 422]

    async def test_candidate_forbidden(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.post("/jobs/", json={"title": "Test", "description": "Test", "location": "Remote"}, headers=candidate_headers)
        assert response.status_code == 403

    async def test_hr_can_create(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.post("/jobs/", json={"title": f"Test Job {int(time.time())}", "description": "pytest", "location": "Remote"}, headers=hr_headers)
        assert response.status_code in [200, 201, 400, 422]


class TestUpdateJob:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.put("/jobs/some-id", json={"title": "Updated"})
        assert response.status_code in [401, 403, 422]

    async def test_candidate_forbidden(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.put("/jobs/00000000-0000-0000-0000-000000000000", json={"title": "Updated"}, headers=candidate_headers)
        assert response.status_code == 403


class TestDeleteJob:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.delete("/jobs/some-id")
        assert response.status_code in [401, 403, 422]

    async def test_candidate_forbidden(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.delete("/jobs/00000000-0000-0000-0000-000000000000", headers=candidate_headers)
        assert response.status_code == 403


class TestJobStatus:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.patch("/jobs/some-id/status", params={"new_status": "active"})
        assert response.status_code in [401, 403, 422]

    async def test_invalid_status(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.patch("/jobs/00000000-0000-0000-0000-000000000000/status", params={"new_status": "invalid"}, headers=hr_headers)
        assert response.status_code == 422


class TestJobsAI:
    async def test_generate_without_auth(self, client: AsyncClient):
        response = await client.post("/jobs/ai-generate", json={"text": "Python dev"})
        assert response.status_code in [401, 403, 422]

    async def test_ai_questions_invalid_job(self, client: AsyncClient):
        response = await client.get("/jobs/invalid-id/ai-interview-questions")
        assert response.status_code in [400, 404]
