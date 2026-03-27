from datetime import date, datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_current_user
from app.main import app
from app.models.cost import CostData, MonthlyCostSummary
from app.models.user import User
from app.services.cost_service import CostService


def make_user() -> User:
    return User(
        user_id=101,
        email="phase6.user@multicloud.local",
        full_name="Phase Six User",
        password_hash="$2b$12$exampleexampleexampleexampleexampleexampleexample",
        is_active="Y",
        created_at=datetime.now(timezone.utc),
    )


def make_cost(cost_data_id: int = 1) -> CostData:
    return CostData(
        cost_data_id=cost_data_id,
        cloud_account_id=1,
        resource_id=None,
        billing_period_start=date(2026, 3, 1),
        billing_period_end=date(2026, 3, 31),
        usage_date=date(2026, 3, 15),
        service_name="AmazonEC2",
        cost_category="DAILY",
        currency_code="USD",
        usage_quantity=24.0,
        usage_unit="Hrs",
        cost_amount=12.34,
        canonical_service_category="COMPUTE",
        canonical_pricing_model="CONSUMPTION",
        canonical_unit_family="COMPUTE_TIME",
        canonical_dimension_json='{"cost_category":"DAILY","provider":"AWS","service_name":"AmazonEC2","usage_unit":"Hrs"}',
        raw_payload="{}",
        created_at=datetime.now(timezone.utc),
    )


class DummyCostService:
    async def discover_cost_data(self, cloud_account_id: int, user_id: int, month_start=None):
        assert cloud_account_id == 1
        assert user_id == 101
        return {
            "message": "Cost ingestion completed",
            "inserted_count": 5,
            "total_cost": 123.45,
            "billing_period_start": date(2026, 3, 1),
            "billing_period_end": date(2026, 3, 31),
        }

    async def list_cost_data(self, user_id: int, cloud_account_id=None, month_start=None):
        assert user_id == 101
        return [make_cost(1), make_cost(2)]

    async def aggregate_monthly_cost(self, user_id: int, month_start: date, cloud_account_id=None):
        assert user_id == 101
        assert month_start == date(2026, 3, 1)
        return [
            MonthlyCostSummary(
                cloud_provider="AWS",
                account_name="Production AWS Account",
                service_name="AmazonEC2",
                canonical_service_category="COMPUTE",
                currency_code="USD",
                total_monthly_cost=123.45,
                total_usage_quantity=245.0,
            )
        ]


@pytest.mark.asyncio
async def test_discover_cost_data_returns_insert_count() -> None:
    async def override_current_user() -> User:
        return make_user()

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[CostService] = DummyCostService
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post("/api/v1/cloud-accounts/1/cost/discover?month_start=2026-03-01")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["inserted_count"] == 5
    assert payload["total_cost"] == 123.45


@pytest.mark.asyncio
async def test_list_cost_data_returns_rows() -> None:
    async def override_current_user() -> User:
        return make_user()

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[CostService] = DummyCostService
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/api/v1/cost-data?cloud_account_id=1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) == 2
    assert payload["items"][0]["service_name"] == "AmazonEC2"
    assert payload["items"][0]["canonical_service_category"] == "COMPUTE"


@pytest.mark.asyncio
async def test_monthly_summary_returns_aggregated_rows() -> None:
    async def override_current_user() -> User:
        return make_user()

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[CostService] = DummyCostService
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/api/v1/cost-data/monthly-summary?month_start=2026-03-01")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) == 1
    assert payload["items"][0]["total_monthly_cost"] == 123.45
    assert payload["items"][0]["canonical_service_category"] == "COMPUTE"
