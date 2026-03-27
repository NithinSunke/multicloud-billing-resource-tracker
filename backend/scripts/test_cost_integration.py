#!/usr/bin/env python3
"""
Phase 6 Validation: Cost & Billing Integration Test
"""
import asyncio
import os
import sys
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.credentials_crypto import credential_cipher
from app.models.cloud_account import CloudAccount
from app.services.cost_service import CostService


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


def make_mock_account() -> CloudAccount:
    return CloudAccount(
        cloud_account_id=1,
        user_id=101,
        cloud_provider="AWS",
        account_name="Mock AWS Account",
        account_identifier="aws-mock-001",
        tenant_identifier=None,
        region_code="us-east-1",
        credentials_ref="vault://cloud/aws/mock",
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


async def main() -> None:
    print("🚀 Phase 6: Cost & Billing Integration Validation")
    print("=" * 52)

    service = CostService()
    cursor = FakeCursor()
    connection = FakeConnection(cursor)
    mock_account = make_mock_account()
    mock_costs = [
        {
            "billing_period_start": date(2026, 3, 1),
            "billing_period_end": date(2026, 3, 31),
            "usage_date": date(2026, 3, 1),
            "service_name": "AmazonEC2",
            "cost_category": "DAILY",
            "currency_code": "USD",
            "usage_quantity": 24.0,
            "usage_unit": "Hrs",
            "cost_amount": 12.50,
            "raw_payload": "{}",
        },
        {
            "billing_period_start": date(2026, 3, 1),
            "billing_period_end": date(2026, 3, 31),
            "usage_date": date(2026, 3, 2),
            "service_name": "AmazonS3",
            "cost_category": "DAILY",
            "currency_code": "USD",
            "usage_quantity": 120.0,
            "usage_unit": "GB-Mo",
            "cost_amount": 3.75,
            "raw_payload": "{}",
        },
    ]

    with patch.object(CostService, "_get_cloud_account", AsyncMock(return_value=mock_account)):
        with patch.object(CostService, "_fetch_aws_daily_costs", AsyncMock(return_value=mock_costs)):
            with patch("app.services.cost_service.oracle_pool.connection", return_value=FakeConnectionManager(connection)):
                result = await service.discover_cost_data(1, user_id=101, month_start=date(2026, 3, 1))

    assert result["inserted_count"] == 5, f"Expected 5 cost rows, got {result['inserted_count']}"
    assert result["total_cost"] == 16.25, f"Expected total cost 16.25, got {result['total_cost']}"
    assert connection.committed is True, "Expected DB commit after cost persistence"
    assert len(cursor.calls) == 6, f"Expected 1 delete + 5 inserts, got {len(cursor.calls)} statements"

    print("✅ Mock cost fetch completed")
    print("✅ Cost data inserted into mocked DB transaction")
    print("✅ Monthly/service rollups generated")
    print()
    print("Expected Phase 6 outcome:")
    print("- Cost data available in DB")
    print("- Aggregation working")


if __name__ == "__main__":
    asyncio.run(main())
