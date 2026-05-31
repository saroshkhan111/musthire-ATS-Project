"""
Authentication API Tests
Author: Sarosh Khan
"""
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


class TestLogin:
    async def test_valid_hr_login(self, client: AsyncClient):
        response = await client.post("/auth/login", json={"email": "nevas36782@fergetic.com", "password": "1234"})
        assert response.status_code == 200
        assert response.json()["success"] == True
        assert "access_token" in response.json().get("data", {})

    async def test_valid_candidate_login(self, client: AsyncClient):
        response = await client.post("/auth/login", json={"email": "khansarosh902@gmail.com", "password": "1234"})
        assert response.status_code == 200

    async def test_wrong_password(self, client: AsyncClient):
        response = await client.post("/auth/login", json={"email": "nevas36782@fergetic.com", "password": "wrong"})
        assert response.status_code in [400, 401, 403]

    async def test_nonexistent_email(self, client: AsyncClient):
        response = await client.post("/auth/login", json={"email": "notexist@test.com", "password": "1234"})
        assert response.status_code in [400, 401, 404]

    async def test_missing_email(self, client: AsyncClient):
        response = await client.post("/auth/login", json={"password": "1234"})
        assert response.status_code == 422

    async def test_missing_password(self, client: AsyncClient):
        response = await client.post("/auth/login", json={"email": "test@test.com"})
        assert response.status_code == 422

    async def test_empty_body(self, client: AsyncClient):
        response = await client.post("/auth/login", json={})
        assert response.status_code == 422


class TestRegister:
    async def test_missing_email(self, client: AsyncClient):
        response = await client.post("/auth/register", json={"password": "Test1234!", "username": "test"})
        assert response.status_code == 422

    async def test_missing_password(self, client: AsyncClient):
        response = await client.post("/auth/register", json={"email": "test@test.com", "username": "test"})
        assert response.status_code == 422

    async def test_missing_username(self, client: AsyncClient):
        response = await client.post("/auth/register", json={"email": "test@test.com", "password": "Test1234!"})
        assert response.status_code == 422

    async def test_duplicate_email(self, client: AsyncClient):
        response = await client.post("/auth/register", json={"email": "nevas36782@fergetic.com", "password": "Test!", "username": "dup"})
        assert response.status_code in [400, 409, 422]


class TestGetUser:
    async def test_with_valid_token(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/auth/get-user", headers=hr_headers)
        assert response.status_code == 200

    async def test_without_token(self, client: AsyncClient):
        response = await client.get("/auth/get-user")
        assert response.status_code in [401, 403, 422]

    async def test_invalid_token(self, client: AsyncClient):
        response = await client.get("/auth/get-user", headers={"Authorization": "Bearer invalid"})
        assert response.status_code in [401, 403]


class TestForgotPassword:
    async def test_existing_email(self, client: AsyncClient):
        response = await client.post("/auth/forgot-password", params={"email": "nevas36782@fergetic.com"})
        assert response.status_code == 200

    async def test_missing_email(self, client: AsyncClient):
        response = await client.post("/auth/forgot-password")
        assert response.status_code == 422


class TestRefreshToken:
    async def test_invalid_token(self, client: AsyncClient):
        response = await client.post("/auth/refresh-token", params={"refresh_token": "invalid"})
        assert response.status_code in [400, 401, 403] or response.json().get("success") == False

    async def test_missing_token(self, client: AsyncClient):
        response = await client.post("/auth/refresh-token")
        assert response.status_code == 422


class TestGetAllUsers:
    async def test_with_auth(self, client: AsyncClient, hr_headers):
        if not hr_headers:
            pytest.skip("HR token not available")
        response = await client.get("/auth/get-all-users", headers=hr_headers)
        assert response.status_code == 200

    async def test_without_auth(self, client: AsyncClient):
        response = await client.get("/auth/get-all-users")
        assert response.status_code in [401, 403, 422]


class TestAdminEndpoints:
    async def test_get_users_no_auth(self, client: AsyncClient):
        response = await client.get("/auth/admin/get-all-users")
        assert response.status_code in [401, 403, 422]

    async def test_create_user_no_auth(self, client: AsyncClient):
        response = await client.post("/auth/admin/create-user", json={"email": "t@t.com", "password": "T!", "username": "t", "role": "candidate", "is_active": True, "is_email_verified": True, "is_profile_complete": False})
        assert response.status_code in [401, 403, 422]

    async def test_update_user_no_auth(self, client: AsyncClient):
        response = await client.put("/auth/admin/update-user/00000000-0000-0000-0000-000000000000", json={"username": "upd"})
        assert response.status_code in [401, 403, 422]

    async def test_delete_user_no_auth(self, client: AsyncClient):
        response = await client.delete("/auth/admin/delete-user/00000000-0000-0000-0000-000000000000")
        assert response.status_code in [401, 403, 422]
