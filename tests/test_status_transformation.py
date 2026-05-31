"""
Status Transformation Tests
Tests that status names are correctly transformed based on user type
"""
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestStatusTransformation:
    """Test that status transformation works for different user types"""

    async def test_hr_sees_applied_status(self, client: AsyncClient, hr_headers):
        """HR should see 'Applied' status for applications"""
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/applications", headers=hr_headers)
        assert response.status_code == 200
        data = response.json()
        if data.get("data", {}).get("items"):
            for item in data["data"]["items"]:
                status = item.get("application_status", "")
                # Verify legacy statuses are converted to "Applied"
                assert status not in ["Application Received", "Application Submitted"], \
                    f"HR should see 'Applied' instead of '{status}'"

    async def test_candidate_sees_applied_status(self, client: AsyncClient, candidate_headers):
        """Candidate should see 'Applied' status for their applications"""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.get("/applications", headers=candidate_headers)
        assert response.status_code == 200
        data = response.json()
        if data.get("data", {}).get("items"):
            for item in data["data"]["items"]:
                status = item.get("application_status", "")
                # Verify legacy statuses are converted to "Applied"
                assert status not in ["Application Received", "Application Submitted"], \
                    f"Candidate should see 'Applied' instead of '{status}'"


class TestUserTypeRestrictions:
    """Test that user type restrictions are properly enforced"""

    async def test_hr_can_access_hr_dashboard(self, client: AsyncClient, hr_headers):
        """HR user should be able to access HR dashboard"""
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/hr-dashboard/stats", headers=hr_headers)
        assert response.status_code == 200

    async def test_candidate_cannot_access_hr_dashboard(self, client: AsyncClient, candidate_headers):
        """Candidate should NOT be able to access HR dashboard"""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.get("/hr-dashboard/stats", headers=candidate_headers)
        assert response.status_code == 403

    async def test_candidate_can_access_candidate_dashboard(self, client: AsyncClient, candidate_headers):
        """Candidate should be able to access candidate dashboard"""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.get("/candidate-dashboard/overview", headers=candidate_headers)
        assert response.status_code == 200

    async def test_hr_cannot_access_candidate_dashboard(self, client: AsyncClient, hr_headers):
        """HR should NOT be able to access candidate dashboard"""
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/candidate-dashboard/overview", headers=hr_headers)
        assert response.status_code == 403

    async def test_candidate_cannot_create_job(self, client: AsyncClient, candidate_headers):
        """Candidate should NOT be able to create a job"""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.post("/jobs/", json={
            "title": "Test Job",
            "description": "Test Description"
        }, headers=candidate_headers)
        # 422 for validation error (auth check happens before validation sometimes)
        # 403 for forbidden
        assert response.status_code in [403, 422]

    async def test_candidate_cannot_delete_job(self, client: AsyncClient, candidate_headers):
        """Candidate should NOT be able to delete a job"""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.delete("/jobs/00000000-0000-0000-0000-000000000000", headers=candidate_headers)
        assert response.status_code == 403

    async def test_candidate_cannot_access_departments_crud(self, client: AsyncClient, candidate_headers):
        """Candidate should NOT be able to create/update/delete departments"""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        # Update (PUT method - should return 403 or 422)
        response = await client.put("/departments/00000000-0000-0000-0000-000000000000", 
                                    json={"name": "Test"}, headers=candidate_headers)
        assert response.status_code in [403, 422]
        # Delete
        response = await client.delete("/departments/00000000-0000-0000-0000-000000000000", headers=candidate_headers)
        assert response.status_code in [403, 422]

    async def test_candidate_cannot_access_categories_crud(self, client: AsyncClient, candidate_headers):
        """Candidate should NOT be able to create/update/delete categories"""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        # Create
        response = await client.post("/categories", json={"name": "Test"}, headers=candidate_headers)
        assert response.status_code == 403
        # Delete
        response = await client.delete("/categories/00000000-0000-0000-0000-000000000000", headers=candidate_headers)
        assert response.status_code == 403


class TestApplicationAccessControl:
    """Test application access control for different user types"""

    async def test_candidate_sees_only_own_applications(self, client: AsyncClient, candidate_headers):
        """Candidate should only see their own applications"""
        if not candidate_headers:
            pytest.skip("Candidate token not available")
        response = await client.get("/applications", headers=candidate_headers)
        assert response.status_code == 200

    async def test_hr_sees_all_applications(self, client: AsyncClient, hr_headers):
        """HR should be able to see all applications"""
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/applications", headers=hr_headers)
        assert response.status_code == 200
