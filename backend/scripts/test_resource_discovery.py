#!/usr/bin/env python3
"""
Phase 5 Validation: Resource Discovery Engine Test
"""
import asyncio
import os
import sys
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.credentials_crypto import credential_cipher
from app.models.cloud_account import CloudAccount
from app.services.resource_service import ResourceService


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
    print("🚀 Phase 5: Resource Discovery Engine Validation")
    print("=" * 50)

    service = ResourceService()
    cursor = FakeCursor()
    connection = FakeConnection(cursor)
    mock_account = make_mock_account()

    mock_resources = [
        {
            "resource_type": "Compute Instance",
            "resource_name": "test-instance-01",
            "resource_identifier": "i-1234567890abcdef0",
            "region_code": "us-east-1a",
            "service_name": "EC2",
            "lifecycle_state": "RUNNING",
            "tags_json": '{"environment":"test"}',
        },
        {
            "resource_type": "Storage Bucket",
            "resource_name": "test-bucket",
            "resource_identifier": "test-bucket",
            "region_code": "us-east-1",
            "service_name": "S3",
            "lifecycle_state": "AVAILABLE",
            "tags_json": "{}",
        },
        {
            "resource_type": "Network",
            "resource_name": "test-vpc",
            "resource_identifier": "vpc-12345",
            "region_code": "us-east-1",
            "service_name": "VPC",
            "lifecycle_state": "AVAILABLE",
            "tags_json": "{}",
        },
    ]

    with patch.object(ResourceService, "_get_cloud_account", AsyncMock(return_value=mock_account)):
            with patch.object(ResourceService, "_discover_aws_resources", AsyncMock(return_value=mock_resources)):
                with patch("app.services.resource_service.oracle_pool.connection", return_value=FakeConnectionManager(connection)):
                    result = await service.discover_resources(1, user_id=101)

    assert result["resource_count"] == 3, f"Expected 3 resources, got {result['resource_count']}"
    assert connection.committed is True, "Expected DB commit after resource persistence"
    assert len(cursor.calls) == 4, f"Expected 1 delete + 3 inserts, got {len(cursor.calls)} statements"
    assert "DELETE FROM mct_resources" in cursor.calls[0][0]
    assert sum(1 for sql, _ in cursor.calls if "INSERT INTO mct_resources" in sql) == 3

    print("✅ Mock provider discovery completed")
    print("✅ Resources inserted into mocked DB transaction")
    print("✅ Resource count verified")
    print()
    print("Expected Phase 5 outcome:")
    print("- Resources visible in DB")
    print("- API returns resource list")


if __name__ == "__main__":
    asyncio.run(main())
