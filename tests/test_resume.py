"""
Resume API Tests
Author: Sarosh Khan
"""
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestUploadResume:
    async def test_requires_auth(self, client: AsyncClient):
        files = {"file": ("resume.pdf", b"fake content", "application/pdf")}
        response = await client.post("/resume/upload-resume", files=files)
        assert response.status_code in (401, 403)

    async def test_missing_file(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("No candidate token")
        response = await client.post(
            "/resume/upload-resume",
            data={"user_id": "00000000-0000-0000-0000-000000000000"},
            headers=candidate_headers,
        )
        assert response.status_code == 422

    async def test_missing_user_id_uses_token_user(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("No candidate token")
        files = {"file": ("resume.pdf", b"fake content", "application/pdf")}
        response = await client.post("/resume/upload-resume", files=files, headers=candidate_headers)
        assert response.status_code != 422


class TestDeleteResume:
    async def test_requires_auth(self, client: AsyncClient):
        response = await client.delete("/resume/delete-resume")
        assert response.status_code in (401, 403)

    async def test_wrong_user_id_forbidden_for_candidate(self, client: AsyncClient, candidate_headers):
        if not candidate_headers:
            pytest.skip("No candidate token")
        response = await client.delete(
            "/resume/delete-resume",
            params={"user_id": "00000000-0000-0000-0000-000000000001"},
            headers=candidate_headers,
        )
        assert response.status_code == 403

    async def test_invalid_user_without_auth(self, client: AsyncClient):
        response = await client.delete(
            "/resume/delete-resume", params={"user_id": "invalid-user"}
        )
        assert response.status_code in (401, 403)


class TestCompareResume:
    async def test_empty_body(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("No HR token")
        response = await client.post(
            "/resume/compare-resume-with-job-description",
            json={},
            headers=hr_headers,
        )
        assert response.status_code == 422

    async def test_missing_resume_url(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("No HR token")
        response = await client.post(
            "/resume/compare-resume-with-job-description",
            json={"job_id": "00000000-0000-0000-0000-000000000000"},
            headers=hr_headers,
        )
        assert response.status_code == 422

    async def test_missing_job_id(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("No HR token")
        response = await client.post(
            "/resume/compare-resume-with-job-description",
            json={"resume_url": "https://example.com/resume.pdf"},
            headers=hr_headers,
        )
        assert response.status_code == 422

    async def test_valid_format(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("No HR token")
        response = await client.post(
            "/resume/compare-resume-with-job-description",
            json={
                "resume_url": "https://example.com/resume.pdf",
                "job_id": "00000000-0000-0000-0000-000000000000",
            },
            headers=hr_headers,
        )
        assert response.status_code != 422


class TestGetExtractedData:
    async def test_invalid_uuid_format(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("No HR token")
        response = await client.get("/resumes/invalid-uuid/extracted-data", headers=hr_headers)
        assert response.status_code == 400
        assert "Invalid resume_id format" in response.json().get("detail", "")

    async def test_nonexistent_resume(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("No HR token")
        response = await client.get("/resumes/00000000-0000-0000-0000-000000000000/extracted-data", headers=hr_headers)
        assert response.status_code == 404

    async def test_unauthorized_access(self, client: AsyncClient):
        response = await client.get("/resumes/00000000-0000-0000-0000-000000000000/extracted-data")
        assert response.status_code == 403
