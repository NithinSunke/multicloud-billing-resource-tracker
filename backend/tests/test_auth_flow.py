import pytest
from httpx import ASGITransport, AsyncClient
import oracledb

from app.main import app
from app.services.auth_service import AuthService


class DummyAuthService:
    async def authenticate_user(self, email: str, password: str):
        return None


class FailingAuthService:
    async def authenticate_user(self, email: str, password: str):
        raise oracledb.DatabaseError("db down")


@pytest.mark.asyncio
async def test_login_requires_existing_user() -> None:
    app.dependency_overrides[AuthService] = DummyAuthService
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "missing@example.com", "password": "Password#123"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


@pytest.mark.asyncio
async def test_login_maps_oracle_errors_to_service_unavailable() -> None:
    app.dependency_overrides[AuthService] = FailingAuthService
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "phase.user@example.com", "password": "Password#123"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["detail"] == "Authentication service is temporarily unavailable"


@pytest.mark.asyncio
async def test_protected_route_rejects_missing_token() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing authentication token"


@pytest.mark.asyncio
async def test_register_preflight_allows_private_network_frontend_origin() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.options(
            "/api/v1/auth/register",
            headers={
                "Origin": "http://192.168.1.17:4300",
                "Access-Control-Request-Method": "POST",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://192.168.1.17:4300"
