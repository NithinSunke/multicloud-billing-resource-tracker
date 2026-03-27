from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from typing import Optional

from app.api.deps import get_current_user
from app.main import app
from app.models.resource import Resource
from app.models.user import User
from app.services.resource_service import ResourceService


def make_user() -> User:
    return User(
        user_id=101,
        email="phase5.user@multicloud.local",
        full_name="Phase Five User",
        password_hash="$2b$12$exampleexampleexampleexampleexampleexampleexample",
        is_active="Y",
        created_at=datetime.now(timezone.utc),
    )


def make_resource(resource_id: int = 1) -> Resource:
    now = datetime.now(timezone.utc)
    return Resource(
        resource_id=resource_id,
        cloud_account_id=1,
        resource_type="Compute Instance",
        resource_name="test-instance-01",
        resource_identifier="i-1234567890abcdef0",
        region_code="us-east-1a",
        service_name="EC2",
        lifecycle_state="RUNNING",
        tags_json='{"environment":"test"}',
        resource_metadata_json='{"public_ip_addresses":["198.51.100.10"],"subnet_type":"PUBLIC","network_exposure_level":"PUBLIC"}',
        public_ip_address="198.51.100.10",
        private_ip_address="10.0.1.25",
        subnet_identifier="subnet-12345",
        subnet_type="PUBLIC",
        network_exposure_level="PUBLIC",
        load_balancer_visibility=None,
        bucket_public_access=None,
        db_endpoint_exposure=None,
        owner_tag="platform-team",
        environment_tag="test",
        cost_center_tag="cc-101",
        application_tag="tracker",
        business_unit_tag="engineering",
        canonical_resource_category="COMPUTE",
        canonical_service_category="COMPUTE_INSTANCE",
        canonical_exposure_category="PUBLIC",
        canonical_ownership_json='{"application":"tracker","business_unit":"engineering","cost_center":"cc-101","environment":"test","owner":"platform-team"}',
        created_at=now,
        updated_at=now,
    )


class DummyResourceService:
    async def discover_resources(self, cloud_account_id: int, user_id: Optional[int] = None) -> dict:
        assert cloud_account_id == 1
        assert user_id == 101
        return {
            "message": "Resource discovery completed",
            "resource_count": 3,
            "run_id": 9001,
            "status": "SUCCESS",
            "errors": [],
        }

    async def list_resources(self, user_id: int, cloud_account_id: Optional[int] = None):
        assert user_id == 101
        assert cloud_account_id in {None, 1}
        return [make_resource(1), make_resource(2)]


@pytest.mark.asyncio
async def test_discover_resources_returns_count() -> None:
    async def override_current_user() -> User:
        return make_user()

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[ResourceService] = DummyResourceService
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post("/api/v1/cloud-accounts/1/discover")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Resource discovery completed"
    assert payload["resource_count"] == 3
    assert payload["run_id"] == 9001


@pytest.mark.asyncio
async def test_list_resources_returns_items() -> None:
    async def override_current_user() -> User:
        return make_user()

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[ResourceService] = DummyResourceService
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/api/v1/resources?cloud_account_id=1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) == 2
    assert payload["items"][0]["service_name"] == "EC2"
    assert payload["items"][0]["public_ip_address"] == "198.51.100.10"
    assert payload["items"][0]["owner_tag"] == "platform-team"
