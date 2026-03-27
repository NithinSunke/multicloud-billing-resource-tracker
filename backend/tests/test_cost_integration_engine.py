from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.core.credentials_crypto import credential_cipher
from app.models.cloud_account import CloudAccount
from app.services.cost_service import CostService


def make_account(provider: str = "AWS") -> CloudAccount:
    return CloudAccount(
        cloud_account_id=1,
        user_id=101,
        cloud_provider=provider,
        account_name="Test Cost Account",
        account_identifier="acct-001",
        tenant_identifier=None,
        region_code="us-east-1",
        credentials_ref="vault://cloud/test",
        credentials_encrypted=credential_cipher.encrypt(
            {
                "access_key_id": "AKIAEXAMPLE123",
                "secret_access_key": "secret-example-value",
                "region": "us-east-1",
            }
        ),
        credentials_algorithm="FERNET",
        status="ACTIVE",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


class FakeCursor:
    def __init__(self) -> None:
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def execute(self, sql, params=None):
        self.calls.append((sql, params))


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self._cursor = cursor
        self.committed = False

    def cursor(self) -> FakeCursor:
        return self._cursor

    async def commit(self) -> None:
        self.committed = True


class FakeConnectionManager:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, exc_type, exc, tb):
        return None


@pytest.mark.asyncio
async def test_discover_cost_data_replaces_rows_and_inserts_rollups() -> None:
    service = CostService()
    account = make_account("AWS")
    cursor = FakeCursor()
    connection = FakeConnection(cursor)

    with patch.object(CostService, "_get_cloud_account", AsyncMock(return_value=account)):
        with patch.object(
            CostService,
            "_fetch_aws_daily_costs",
            AsyncMock(
                return_value=[
                    {
                        "billing_period_start": date(2026, 3, 1),
                        "billing_period_end": date(2026, 3, 31),
                        "usage_date": date(2026, 3, 1),
                        "service_name": "AmazonEC2",
                        "cost_category": "DAILY",
                        "currency_code": "USD",
                        "usage_quantity": 10.0,
                        "usage_unit": "Hrs",
                        "cost_amount": 15.25,
                        "canonical_service_category": "COMPUTE",
                        "canonical_pricing_model": "CONSUMPTION",
                        "canonical_unit_family": "COMPUTE_TIME",
                        "canonical_dimension_json": "{}",
                        "raw_payload": "{}",
                    },
                    {
                        "billing_period_start": date(2026, 3, 1),
                        "billing_period_end": date(2026, 3, 31),
                        "usage_date": date(2026, 3, 2),
                        "service_name": "AmazonS3",
                        "cost_category": "DAILY",
                        "currency_code": "USD",
                        "usage_quantity": 20.0,
                        "usage_unit": "GB-Mo",
                        "cost_amount": 5.75,
                        "canonical_service_category": "STORAGE",
                        "canonical_pricing_model": "CONSUMPTION",
                        "canonical_unit_family": "STORAGE_CAPACITY",
                        "canonical_dimension_json": "{}",
                        "raw_payload": "{}",
                    },
                ]
            ),
        ):
            with patch("app.services.cost_service.oracle_pool.connection", return_value=FakeConnectionManager(connection)):
                result = await service.discover_cost_data(1, user_id=101, month_start=date(2026, 3, 1))

    assert result["inserted_count"] == 5
    assert result["total_cost"] == 21.0
    assert connection.committed is True
    assert len(cursor.calls) == 6
    assert "DELETE FROM mct_cost_data" in cursor.calls[0][0]
    assert sum(1 for sql, _ in cursor.calls if "mct_cost_pkg.insert_cost_data" in sql) == 5


def test_expand_cost_rollups_creates_daily_service_and_monthly_rows() -> None:
    service = CostService()
    rows = service._expand_cost_rollups(
        billing_period_start=date(2026, 3, 1),
        billing_period_end=date(2026, 3, 31),
        daily_costs=[
            service._build_daily_cost_row(
                billing_period_start=date(2026, 3, 1),
                billing_period_end=date(2026, 3, 31),
                usage_date=date(2026, 3, 1),
                cloud_provider="AWS",
                service_name="AmazonEC2",
                currency_code="USD",
                usage_quantity=10,
                usage_unit="Hrs",
                cost_amount=15,
                raw_payload={},
            )
        ],
    )

    assert len(rows) == 3
    categories = sorted(row["cost_category"] for row in rows)
    assert categories == ["DAILY", "MONTHLY", "SERVICE"]
    assert rows[0]["canonical_service_category"] == "COMPUTE"
