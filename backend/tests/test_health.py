import pytest
import oracledb
from httpx import ASGITransport, AsyncClient

from app.main import app, create_app


@pytest.mark.asyncio
async def test_health_endpoint() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "multicloud-bill-tracker-api"


@pytest.mark.asyncio
async def test_health_endpoint_still_works_when_startup_job_recovery_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail_recovery(self) -> int:
        raise oracledb.DatabaseError("startup oracle unavailable")

    monkeypatch.setattr("app.main.JobService.recover_orphaned_jobs", fail_recovery)

    test_app = create_app()
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
