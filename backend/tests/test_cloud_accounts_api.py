from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_current_user
from app.main import app
from app.models.user import User
from app.schemas.cloud_account import CloudAccountListResponse, CloudAccountResponse
from app.services.cloud_account_service import CloudAccountService


def make_user() -> User:
    return User(
        user_id=101,
        email="phase4.user@multicloud.local",
        full_name="Phase Four User",
        password_hash="$2b$12$exampleexampleexampleexampleexampleexampleexample",
        is_active="Y",
        created_at=datetime.now(timezone.utc),
    )


def make_account(account_id: int = 1) -> CloudAccountResponse:
    now = datetime.now(timezone.utc)
    return CloudAccountResponse(
        cloud_account_id=account_id,
        user_id=101,
        cloud_provider="AWS",
        account_name="Production AWS Account",
        account_identifier=f"aws-prod-{account_id:03d}",
        tenant_identifier="tenant-prod-aws",
        region_code="us-east-1",
        credentials_ref="vault://cloud/aws/prod",
        credentials_algorithm="FERNET",
        status="ACTIVE",
        created_at=now,
        updated_at=now,
    )


class DummyCloudAccountService:
    async def create_account(self, user_id: int, actor_email: str, payload):
        assert user_id == 101
        assert actor_email == "phase4.user@multicloud.local"
        assert payload.cloud_provider == "AWS"
        return make_account(1)

    async def list_accounts(self, user_id: int):
        assert user_id == 101
        return [make_account(1)]

    async def delete_account(self, cloud_account_id: int, user_id: int, actor_email: str) -> None:
        assert cloud_account_id == 1
        assert user_id == 101
        assert actor_email == "phase4.user@multicloud.local"


@pytest.mark.asyncio
async def test_create_cloud_account_returns_encrypted_metadata_only() -> None:
    async def override_current_user() -> User:
        return make_user()

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[CloudAccountService] = DummyCloudAccountService
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/cloud-accounts",
                json={
                    "cloud_provider": "AWS",
                    "account_name": "Production AWS Account",
                    "account_identifier": "aws-prod-001",
                    "tenant_identifier": "tenant-prod-aws",
                    "region_code": "us-east-1",
                    "credentials_ref": "vault://cloud/aws/prod",
                    "credentials": {
                        "access_key_id": "AKIAEXAMPLE123",
                        "secret_access_key": "secret-example-value",
                    },
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    payload = response.json()
    assert payload["cloud_provider"] == "AWS"
    assert payload["credentials_algorithm"] == "FERNET"
    assert "credentials" not in payload
    assert "credentials_encrypted" not in payload


@pytest.mark.asyncio
async def test_list_cloud_accounts_returns_expected_items() -> None:
    async def override_current_user() -> User:
        return make_user()

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[CloudAccountService] = DummyCloudAccountService
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/api/v1/cloud-accounts")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = CloudAccountListResponse.model_validate(response.json())
    assert len(payload.items) == 1
    assert payload.items[0].cloud_provider == "AWS"
    assert payload.items[0].credentials_algorithm == "FERNET"


@pytest.mark.asyncio
async def test_delete_cloud_account_returns_no_content() -> None:
    async def override_current_user() -> User:
        return make_user()

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[CloudAccountService] = DummyCloudAccountService
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.delete("/api/v1/cloud-accounts/1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 204
    assert response.text == ""
