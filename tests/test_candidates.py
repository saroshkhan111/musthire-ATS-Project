"""
Candidates API Tests
Author: Sarosh Khan
"""
from types import SimpleNamespace

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestGetCandidates:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/candidates/")
        assert response.status_code in [401, 403, 422]

    async def test_hr_can_access(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/candidates/", headers=hr_headers)
        assert response.status_code == 200

    async def test_pagination(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/candidates/", params={"page": 1, "page_size": 10}, headers=hr_headers)
        assert response.status_code == 200

    async def test_search(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/candidates/", params={"search": "test"}, headers=hr_headers)
        assert response.status_code == 200


class TestGetCandidateById:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/candidates/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]

    async def test_invalid_id(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/candidates/invalid-id", headers=hr_headers)
        assert response.status_code in [400, 404, 422]


class TestCreateCandidate:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.post("/candidates/", json={"first_name": "Test", "last_name": "User", "email": "t@t.com"})
        assert response.status_code in [401, 403, 422]

    async def test_missing_fields(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.post("/candidates/", json={}, headers=hr_headers)
        assert response.status_code == 422


class TestUpdateCandidate:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.put("/candidates/00000000-0000-0000-0000-000000000000", json={"first_name": "Updated"})
        assert response.status_code in [401, 403, 422]


class TestDeleteCandidate:
    async def test_without_auth(self, client: AsyncClient):
        response = await client.delete("/candidates/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]

    async def test_soft_delete_no_auth(self, client: AsyncClient):
        response = await client.put("/candidates/soft-delete/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]


class TestCandidateFiles:
    async def test_get_resume_invalid_user(self, client: AsyncClient):
        response = await client.get("/candidates/get-candidate-resume/invalid-user")
        assert response.status_code in [400, 404, 422]

    async def test_profile_url_no_auth(self, client: AsyncClient):
        response = await client.get("/candidates/get-profile-image-presigned-url")
        assert response.status_code in [401, 403, 422]

    async def test_delete_resume_no_auth(self, client: AsyncClient):
        response = await client.delete("/candidates/delete-resume")
        assert response.status_code in [401, 403, 422]

    async def test_delete_profile_no_auth(self, client: AsyncClient):
        response = await client.delete("/candidates/delete-profile-image")
        assert response.status_code in [401, 403, 422]

    async def test_delete_resume_soft_deletes_even_if_only_resume(self, monkeypatch):
        from modules.candidate import crud as candidate_crud
        from modules.candidate import models as candidate_models

        calls = []

        async def fake_db(query, params=None, **kwargs):
            calls.append((query, params, kwargs))
            if "SELECT id FROM mh_candidates WHERE user_id = %s" in query:
                return SimpleNamespace(success=True, data={"id": "candidate-1"})
            if "SELECT id, is_primary, is_deleted" in query:
                return SimpleNamespace(
                    success=True,
                    data={"id": "resume-1", "is_primary": True, "is_deleted": False},
                )
            if query == candidate_models.DELETE_CANDIDATE_RESUME_QUERY:
                return SimpleNamespace(success=True, data=None, message=None)
            if "ORDER BY created_at ASC" in query:
                return SimpleNamespace(success=True, data=None)
            raise AssertionError(f"Unexpected query: {query}")

        monkeypatch.setattr(candidate_crud, "async_execute_db_action", fake_db)

        result = await candidate_crud.delete_resume("user-1", "resume-1")

        assert result.success is True
        assert result.message == "Resume deleted successfully"
        assert any(query == candidate_models.DELETE_CANDIDATE_RESUME_QUERY for query, _, _ in calls)
        assert not any("mh_applications" in query for query, _, _ in calls)
        assert not any("COUNT(*)" in query for query, _, _ in calls)

    async def test_delete_resume_already_deleted_is_idempotent(self, monkeypatch):
        from modules.candidate import crud as candidate_crud
        from modules.candidate import models as candidate_models

        calls = []

        async def fake_db(query, params=None, **kwargs):
            calls.append((query, params, kwargs))
            if "SELECT id FROM mh_candidates WHERE user_id = %s" in query:
                return SimpleNamespace(success=True, data={"id": "candidate-1"})
            if "SELECT id, is_primary, is_deleted" in query:
                return SimpleNamespace(
                    success=True,
                    data={"id": "resume-1", "is_primary": False, "is_deleted": True},
                )
            raise AssertionError(f"Unexpected query: {query}")

        monkeypatch.setattr(candidate_crud, "async_execute_db_action", fake_db)

        result = await candidate_crud.delete_resume("user-1", "resume-1")

        assert result.success is True
        assert result.message == "Resume already deleted"
        assert not any(query == candidate_models.DELETE_CANDIDATE_RESUME_QUERY for query, _, _ in calls)

    async def test_delete_primary_resume_promotes_next_active_resume(self, monkeypatch):
        from modules.candidate import crud as candidate_crud
        from modules.candidate import models as candidate_models

        calls = []

        async def fake_db(query, params=None, **kwargs):
            calls.append((query, params, kwargs))
            if "SELECT id FROM mh_candidates WHERE user_id = %s" in query:
                return SimpleNamespace(success=True, data={"id": "candidate-1"})
            if "SELECT id, is_primary, is_deleted" in query:
                return SimpleNamespace(
                    success=True,
                    data={"id": "resume-1", "is_primary": True, "is_deleted": False},
                )
            if query == candidate_models.DELETE_CANDIDATE_RESUME_QUERY:
                return SimpleNamespace(success=True, data=None, message=None)
            if "ORDER BY created_at ASC" in query:
                return SimpleNamespace(success=True, data={"id": "resume-2"})
            if query == candidate_models.SET_PRIMARY_RESUME_QUERY_ON:
                return SimpleNamespace(success=True, data=None, message=None)
            raise AssertionError(f"Unexpected query: {query}")

        monkeypatch.setattr(candidate_crud, "async_execute_db_action", fake_db)

        result = await candidate_crud.delete_resume("user-1", "resume-1")

        assert result.success is True
        assert any(
            query == candidate_models.SET_PRIMARY_RESUME_QUERY_ON
            and params == ("resume-2", "candidate-1")
            for query, params, _ in calls
        )
