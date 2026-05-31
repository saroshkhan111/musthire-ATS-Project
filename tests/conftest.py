"""
Test Configuration & Fixtures
Author: Sarosh Khan
"""
import os
import sys
import pytest
from httpx import AsyncClient, ASGITransport

api_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, api_dir)
os.chdir(api_dir)

import importlib.util
spec = importlib.util.spec_from_file_location("api_module", os.path.join(api_dir, "api.py"))
api_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api_module)
app = api_module.app

HR_EMAIL = "nevas36782@fergetic.com"
HR_PASSWORD = "1234"
CANDIDATE_EMAIL = "khansarosh902@gmail.com"
CANDIDATE_PASSWORD = "1234"


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    passed = len(terminalreporter.stats.get('passed', []))
    failed = len(terminalreporter.stats.get('failed', []))
    terminalreporter.write_sep("=", "TEST RESULTS", bold=True)
    if passed:
        terminalreporter.write_line(f"\nPASSED: {passed}", green=True, bold=True)
    if failed:
        terminalreporter.write_line(f"\nFAILED: {failed}", red=True, bold=True)
        for report in terminalreporter.stats.get('failed', []):
            terminalreporter.write_line(f"  - {report.nodeid}", red=True)


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"



@pytest.fixture(scope="session")
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture(scope="session")
async def hr_token(client: AsyncClient):
    response = await client.post("/auth/login", json={"email": HR_EMAIL, "password": HR_PASSWORD})
    data = response.json()
    if response.status_code == 200 and data.get("data"):
        return data["data"].get("access_token")
    return None


@pytest.fixture(scope="session")
async def candidate_token(client: AsyncClient):
    response = await client.post("/auth/login", json={"email": CANDIDATE_EMAIL, "password": CANDIDATE_PASSWORD})
    data = response.json()
    if response.status_code == 200 and data.get("data"):
        return data["data"].get("access_token")
    return None


@pytest.fixture
def hr_headers(hr_token):
    return {"Authorization": f"Bearer {hr_token}"} if hr_token else {}


@pytest.fixture
def candidate_headers(candidate_token):
    return {"Authorization": f"Bearer {candidate_token}"} if candidate_token else {}
