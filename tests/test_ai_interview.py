"""
AI Interview API Tests
Author: Sarosh Khan
"""
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestUpdateAIQuestions:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.put("/ai-interview/00000000-0000-0000-0000-000000000000", json={"answer": "Test", "score": 85})
        assert response.status_code in [401, 403, 422]

    async def test_missing_answer(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.put("/ai-interview/00000000-0000-0000-0000-000000000000", json={"score": 85}, headers=hr_headers)
        assert response.status_code == 422

    async def test_missing_score(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.put("/ai-interview/00000000-0000-0000-0000-000000000000", json={"answer": "Test"}, headers=hr_headers)
        assert response.status_code == 422

    async def test_invalid_uuid(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.put("/ai-interview/invalid-uuid", json={"answer": "Test", "score": 85}, headers=hr_headers)
        assert response.status_code == 422


class TestDeleteAIQuestions:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.delete("/ai-interview/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]

    async def test_invalid_uuid(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.delete("/ai-interview/invalid-uuid", headers=hr_headers)
        assert response.status_code == 422


class TestRandomQuestions:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/ai-interview/00000000-0000-0000-0000-000000000000/random-questions")
        assert response.status_code in [401, 403, 422]


class TestSubmitAnswer:
    async def test_missing_file(self, client: AsyncClient):
        response = await client.post("/ai-interview/submit_answer", data={"application_id": "00000000-0000-0000-0000-000000000000", "interview_id": "00000000-0000-0000-0000-000000000001", "question": "What is Python?", "difficulty": "medium"})
        assert response.status_code in [400, 422]

    async def test_missing_application_id(self, client: AsyncClient):
        files = {"audio_file": ("test.mp3", b"fake", "audio/mpeg")}
        response = await client.post("/ai-interview/submit_answer", data={"interview_id": "00000000-0000-0000-0000-000000000001", "question": "What is Python?", "difficulty": "medium"}, files=files)
        assert response.status_code == 422

    async def test_missing_question(self, client: AsyncClient):
        files = {"audio_file": ("test.mp3", b"fake", "audio/mpeg")}
        response = await client.post("/ai-interview/submit_answer", data={"application_id": "00000000-0000-0000-0000-000000000000", "interview_id": "00000000-0000-0000-0000-000000000001", "difficulty": "medium"}, files=files)
        assert response.status_code == 422


class TestInterviewScores:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/ai-interview/scores/00000000-0000-0000-0000-000000000000/00000000-0000-0000-0000-000000000001")
        assert response.status_code in [401, 403, 422]

    async def test_invalid_app_id(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/ai-interview/scores/invalid-uuid/00000000-0000-0000-0000-000000000001", headers=hr_headers)
        assert response.status_code == 422


class TestAIInterviewLink:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get(
            "/ai-interview/ai-interview-link",
            params={
                "application_id": "00000000-0000-0000-0000-000000000000",
                "interview_id": "00000000-0000-0000-0000-000000000001",
                "job_id": "00000000-0000-0000-0000-000000000002",
            },
        )
        assert response.status_code in [401, 403, 422]

    async def test_missing_params(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/ai-interview/ai-interview-link", headers=hr_headers)
        assert response.status_code == 422


class TestInterviewRedirect:
    async def test_missing_token(self, client: AsyncClient):
        response = await client.get("/ai-interview/interview-redirect")
        assert response.status_code == 422

    async def test_invalid_token(self, client: AsyncClient):
        response = await client.get("/ai-interview/interview-redirect", params={"token": "invalid-token"})
        assert response.status_code in [400, 401, 403, 404]


class TestMarkAIInterview:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.post("/ai-interview/mark-ai-interview", params={"application_id": "00000000-0000-0000-0000-000000000000", "interview_id": "00000000-0000-0000-0000-000000000001"})
        assert response.status_code in [401, 403, 422]

    async def test_missing_application_id(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.post("/ai-interview/mark-ai-interview", params={"interview_id": "00000000-0000-0000-0000-000000000001"}, headers=hr_headers)
        assert response.status_code == 422
