from datetime import datetime, timezone
import sys
import types
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.credentials_crypto import credential_cipher
from app.models.cloud_account import CloudAccount
from app.services.resource_service import ResourceDiscoveryError, ResourceService


def make_account(provider: str = "AWS") -> CloudAccount:
    return CloudAccount(
        cloud_account_id=1,
        user_id=101,
        cloud_provider=provider,
        account_name="Test Account",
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
async def test_discover_aws_resources_returns_compute_storage_and_network() -> None:
    service = ResourceService()
    account = make_account("AWS")

    mock_ec2 = MagicMock()
    mock_s3 = MagicMock()

    mock_ec2.describe_instances.return_value = {
        "Reservations": [
            {
                "Instances": [
                    {
                        "InstanceId": "i-1234567890abcdef0",
                        "State": {"Name": "running"},
                        "Placement": {"AvailabilityZone": "us-east-1a"},
                        "Tags": [{"Key": "Name", "Value": "Test Instance"}],
                    }
                ]
            }
        ]
    }
    mock_ec2.describe_vpcs.return_value = {
        "Vpcs": [
            {
                "VpcId": "vpc-12345",
                "Tags": [{"Key": "Name", "Value": "Test VPC"}],
            }
        ]
    }
    mock_s3.list_buckets.return_value = {"Buckets": [{"Name": "test-bucket"}]}
    mock_s3.get_bucket_location.return_value = {"LocationConstraint": "us-east-1"}

    session_instance = MagicMock()
    session_instance.client.side_effect = lambda service_name: {
        "ec2": mock_ec2,
        "s3": mock_s3,
    }[service_name]

    fake_boto3 = types.SimpleNamespace(Session=MagicMock(return_value=session_instance))

    with patch.dict(sys.modules, {"boto3": fake_boto3}):
        resources = await service._discover_aws_resources(
            account,
            {
                "access_key_id": "AKIAEXAMPLE123",
                "secret_access_key": "secret-example-value",
                "region": "us-east-1",
            },
        )

    assert len(resources) == 3
    assert resources[0]["resource_type"] == "Compute Instance"
    assert resources[0]["resource_name"] == "Test Instance"
    assert resources[1]["resource_type"] == "Storage Bucket"
    assert resources[1]["resource_name"] == "test-bucket"
    assert resources[2]["resource_type"] == "Network"
    assert resources[2]["resource_name"] == "Test VPC"


@pytest.mark.asyncio
async def test_discover_resources_replaces_rows_and_commits() -> None:
    service = ResourceService()
    account = make_account("AWS")

    with patch.object(ResourceService, "_get_cloud_account", AsyncMock(return_value=account)):
        with patch.object(ResourceService, "_create_discovery_run", AsyncMock(return_value=501)):
            with patch.object(ResourceService, "_complete_discovery_run", AsyncMock()) as complete_run_mock:
                with patch.object(ResourceService, "_replace_resources", AsyncMock()) as replace_mock:
                    with patch.object(
                        ResourceService,
                        "_discover_aws_resources",
                        AsyncMock(
                            return_value=[
                                {
                                    "resource_type": "Compute Instance",
                                    "resource_name": "Test Instance",
                                    "resource_identifier": "i-123",
                                    "region_code": "us-east-1a",
                                    "service_name": "EC2",
                                    "lifecycle_state": "RUNNING",
                                    "tags_json": '{"Name":"Test Instance"}',
                                    "resource_metadata_json": '{"public_ip_addresses":["198.51.100.10"],"subnet_type":"PUBLIC","network_exposure_level":"PUBLIC"}',
                                    "public_ip_address": "198.51.100.10",
                                    "private_ip_address": "10.0.1.8",
                                    "subnet_identifier": "subnet-123",
                                    "subnet_type": "PUBLIC",
                                    "network_exposure_level": "PUBLIC",
                                    "load_balancer_visibility": None,
                                    "bucket_public_access": None,
                                    "db_endpoint_exposure": None,
                                    "owner_tag": "platform-team",
                                    "environment_tag": "test",
                                    "cost_center_tag": "cc-101",
                                    "application_tag": "tracker",
                                    "business_unit_tag": "engineering",
                                    "canonical_resource_category": "COMPUTE",
                                    "canonical_service_category": "COMPUTE_INSTANCE",
                                    "canonical_exposure_category": "PUBLIC",
                                    "canonical_ownership_json": '{"owner":"platform-team"}',
                                },
                                {
                                    "resource_type": "Storage Bucket",
                                    "resource_name": "test-bucket",
                                    "resource_identifier": "test-bucket",
                                    "region_code": "us-east-1",
                                    "service_name": "S3",
                                    "lifecycle_state": "AVAILABLE",
                                    "tags_json": "{}",
                                    "resource_metadata_json": '{"bucket_public_access":"PRIVATE"}',
                                    "public_ip_address": None,
                                    "private_ip_address": None,
                                    "subnet_identifier": None,
                                    "subnet_type": None,
                                    "network_exposure_level": None,
                                    "load_balancer_visibility": None,
                                    "bucket_public_access": "PRIVATE",
                                    "db_endpoint_exposure": None,
                                    "owner_tag": None,
                                    "environment_tag": None,
                                    "cost_center_tag": None,
                                    "application_tag": None,
                                    "business_unit_tag": None,
                                    "canonical_resource_category": "STORAGE",
                                    "canonical_service_category": "OBJECT_STORAGE",
                                    "canonical_exposure_category": "PRIVATE",
                                    "canonical_ownership_json": '{"owner":null}',
                                },
                            ]
                        ),
                    ):
                        result = await service.discover_resources(1, user_id=101)

    assert result["resource_count"] == 2
    assert result["run_id"] == 501
    replace_mock.assert_awaited_once()
    complete_run_mock.assert_awaited_once_with(501, "SUCCESS", 2, [])


def test_build_resource_extracts_metadata_and_business_tags() -> None:
    service = ResourceService()

    resource = service._build_resource(
        resource_type="Compute Instance",
        resource_name="web-01",
        resource_identifier="i-123",
        region_code="us-east-1a",
        service_name="EC2",
        lifecycle_state="RUNNING",
        tags=[
            {"Key": "Owner", "Value": "platform-team"},
            {"Key": "Environment", "Value": "prod"},
            {"Key": "CostCenter", "Value": "cc-44"},
            {"Key": "Application", "Value": "portal"},
            {"Key": "BusinessUnit", "Value": "digital"},
        ],
        metadata={
            "public_ip_addresses": ["198.51.100.10"],
            "private_ip_addresses": ["10.0.0.10"],
            "subnet_identifier": "subnet-123",
            "subnet_type": "public",
            "network_exposure_level": "public",
        },
    )

    assert resource["public_ip_address"] == "198.51.100.10"
    assert resource["private_ip_address"] == "10.0.0.10"
    assert resource["subnet_type"] == "PUBLIC"
    assert resource["network_exposure_level"] == "PUBLIC"
    assert resource["owner_tag"] == "platform-team"
    assert resource["environment_tag"] == "prod"
    assert resource["cost_center_tag"] == "cc-44"
    assert resource["application_tag"] == "portal"
    assert resource["business_unit_tag"] == "digital"
    assert resource["normalized_tags_map"]["Owner"] == "platform-team"
    assert resource["relationship_hints"][0]["relationship_type"] == "DEPLOYED_IN_SUBNET"


def test_build_resource_extracts_nested_public_ip_signals() -> None:
    service = ResourceService()

    resource = service._build_resource(
        resource_type="Compute Instance",
        resource_name="vm-01",
        resource_identifier="vm-01",
        region_code="eastus",
        service_name="Virtual Machines",
        lifecycle_state="RUNNING",
        tags={},
        metadata={
            "network": {
                "publicIpAddress": "198.51.100.40",
                "privateIpAddress": "10.0.0.40",
            },
            "security_exposure": {
                "network_exposure_level": "PUBLIC",
            },
            "subnetId": "subnet-40",
        },
    )

    assert resource["public_ip_address"] == "198.51.100.40"
    assert resource["private_ip_address"] == "10.0.0.40"
    assert resource["network_exposure_level"] == "PUBLIC"
    assert resource["subnet_identifier"] == "subnet-40"


def test_oci_extract_ip_values_reads_nested_payloads() -> None:
    payload = {
        "primaryVnic": {
            "publicIp": "198.51.100.50",
            "privateIp": "10.0.0.50",
        },
        "secondary": [
            {"publicIpAddress": "198.51.100.51"},
            {"privateIpAddress": "10.0.0.51"},
        ],
    }

    assert ResourceService._oci_extract_ip_values(payload, "public") == ["198.51.100.50", "198.51.100.51"]
    assert ResourceService._oci_extract_ip_values(payload, "private") == ["10.0.0.50", "10.0.0.51"]


def test_map_oci_search_result_marks_public_ip_resources_public() -> None:
    service = ResourceService()
    item = types.SimpleNamespace(
        resource_type="PublicIp",
        display_name="web-public-ip",
        identifier="ocid1.publicip.oc1..example",
        lifecycle_state="AVAILABLE",
        freeform_tags={},
        defined_tags={},
        system_tags={},
        additional_details={
            "ipAddress": "140.238.10.10",
        },
    )

    resource = service._map_oci_search_result(item, "eu-zurich-1")

    assert resource is not None
    assert resource["resource_type"] == "Public IP"
    assert resource["public_ip_address"] == "140.238.10.10"
    assert resource["network_exposure_level"] == "PUBLIC"
    assert resource["canonical_exposure_category"] == "PUBLIC"


def test_map_oci_search_result_marks_public_subnet_public() -> None:
    service = ResourceService()
    item = types.SimpleNamespace(
        resource_type="Subnet",
        display_name="public-app-subnet",
        identifier="ocid1.subnet.oc1..example",
        lifecycle_state="AVAILABLE",
        freeform_tags={},
        defined_tags={},
        system_tags={},
        additional_details={
            "prohibitPublicIpOnVnic": False,
        },
    )

    resource = service._map_oci_search_result(item, "eu-zurich-1")

    assert resource is not None
    assert resource["resource_type"] == "Subnet"
    assert resource["subnet_type"] == "PUBLIC"
    assert resource["network_exposure_level"] == "PUBLIC"


def test_map_oci_search_result_marks_public_api_gateway_public() -> None:
    service = ResourceService()
    item = types.SimpleNamespace(
        resource_type="ApiGateway",
        display_name="orders-gateway",
        identifier="ocid1.apigateway.oc1..example",
        lifecycle_state="ACTIVE",
        freeform_tags={},
        defined_tags={},
        system_tags={},
        additional_details={
            "endpointType": "PUBLIC",
        },
    )

    resource = service._map_oci_search_result(item, "eu-zurich-1")

    assert resource is not None
    assert resource["resource_type"] == "API Gateway"
    assert resource["network_exposure_level"] == "PUBLIC"
    assert resource["load_balancer_visibility"] == "PUBLIC"
    assert resource["canonical_exposure_category"] == "PUBLIC"


def test_map_oci_search_result_marks_public_db_endpoint_public() -> None:
    service = ResourceService()
    item = types.SimpleNamespace(
        resource_type="AutonomousDatabase",
        display_name="finance-atp",
        identifier="ocid1.autonomousdatabase.oc1..example",
        lifecycle_state="AVAILABLE",
        freeform_tags={},
        defined_tags={},
        system_tags={},
        additional_details={
            "publicIp": "129.146.20.20",
        },
    )

    resource = service._map_oci_search_result(item, "eu-zurich-1")

    assert resource is not None
    assert resource["resource_type"] == "Autonomous Database"
    assert resource["public_ip_address"] == "129.146.20.20"
    assert resource["db_endpoint_exposure"] == "PUBLIC"
    assert resource["canonical_exposure_category"] == "PUBLIC"


def test_oci_collect_instance_network_metadata_reuses_compartment_attachment_cache() -> None:
    service = ResourceService()
    attachment_one = types.SimpleNamespace(instance_id="ocid1.instance.a", vnic_id="ocid1.vnic.a")
    attachment_two = types.SimpleNamespace(instance_id="ocid1.instance.b", vnic_id="ocid1.vnic.b")
    subnet = types.SimpleNamespace(prohibit_public_ip_on_vnic=False, display_name="public-subnet")

    compute_client = MagicMock()
    network_client = MagicMock()
    network_client.get_vnic.side_effect = [
        types.SimpleNamespace(data=types.SimpleNamespace(public_ip="140.0.0.10", private_ip="10.0.0.10", subnet_id="subnet-1", nsg_ids=[])),
        types.SimpleNamespace(data=types.SimpleNamespace(public_ip=None, private_ip="10.0.0.11", subnet_id="subnet-1", nsg_ids=[])),
    ]
    network_client.get_subnet.return_value = types.SimpleNamespace(data=subnet)

    fake_pagination = types.SimpleNamespace(
        list_call_get_all_results=MagicMock(return_value=types.SimpleNamespace(data=[attachment_one, attachment_two]))
    )
    context = service._build_oci_instance_network_context(compute_client, network_client)

    with patch.dict(sys.modules, {"oci": types.SimpleNamespace(pagination=fake_pagination)}):
        metadata_a = service._oci_collect_instance_network_metadata(
            compute_client=compute_client,
            network_client=network_client,
            compartment_id="ocid1.compartment.x",
            instance_ocid="ocid1.instance.a",
            instance_network_context=context,
        )
        metadata_b = service._oci_collect_instance_network_metadata(
            compute_client=compute_client,
            network_client=network_client,
            compartment_id="ocid1.compartment.x",
            instance_ocid="ocid1.instance.b",
            instance_network_context=context,
        )

    assert fake_pagination.list_call_get_all_results.call_count == 1
    assert network_client.get_subnet.call_count == 1
    assert metadata_a["public_ip_addresses"] == ["140.0.0.10"]
    assert metadata_b["private_ip_addresses"] == ["10.0.0.11"]
    assert metadata_a["subnet_type"] == "PUBLIC"


def test_build_provider_credentials_merges_account_fields() -> None:
    service = ResourceService()

    azure_account = CloudAccount(
        cloud_account_id=2,
        user_id=101,
        cloud_provider="AZURE",
        account_name="Azure Account",
        account_identifier="sub-123",
        tenant_identifier="tenant-456",
        region_code="eastus",
        credentials_ref=None,
        credentials_encrypted="unused",
        credentials_algorithm="FERNET",
        status="ACTIVE",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    gcp_account = CloudAccount(
        cloud_account_id=3,
        user_id=101,
        cloud_provider="GCP",
        account_name="GCP Account",
        account_identifier="project-123",
        tenant_identifier="svc@project.iam.gserviceaccount.com",
        region_code="us-central1",
        credentials_ref=None,
        credentials_encrypted="unused",
        credentials_algorithm="FERNET",
        status="ACTIVE",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    oci_account = CloudAccount(
        cloud_account_id=4,
        user_id=101,
        cloud_provider="OCI",
        account_name="OCI Account",
        account_identifier="ocid1.tenancy.oc1..example",
        tenant_identifier="ocid1.user.oc1..example",
        region_code="ap-hyderabad-1",
        credentials_ref=None,
        credentials_encrypted="unused",
        credentials_algorithm="FERNET",
        status="ACTIVE",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    azure_credentials = service._build_provider_credentials(
        azure_account,
        {"client_id": "client-1", "client_secret": "secret-1"},
    )
    gcp_credentials = service._build_provider_credentials(
        gcp_account,
        {"private_key_id": "key-1", "private_key": "secret-key"},
    )
    oci_credentials = service._build_provider_credentials(
        oci_account,
        {"fingerprint": "fp", "private_key": "oci-private-key"},
    )

    assert azure_credentials["subscription_id"] == "sub-123"
    assert azure_credentials["tenant_id"] == "tenant-456"
    assert gcp_credentials["project_id"] == "project-123"
    assert gcp_credentials["client_email"] == "svc@project.iam.gserviceaccount.com"
    assert oci_credentials["tenancy_ocid"] == "ocid1.tenancy.oc1..example"
    assert oci_credentials["user_ocid"] == "ocid1.user.oc1..example"


def test_normalize_multiline_secret_converts_escaped_newlines() -> None:
    value = "-----BEGIN PRIVATE KEY-----\\nline-two\\n-----END PRIVATE KEY-----\\n"

    normalized = ResourceService._normalize_multiline_secret(value)

    assert normalized == "-----BEGIN PRIVATE KEY-----\nline-two\n-----END PRIVATE KEY-----\n"


@pytest.mark.asyncio
async def test_discover_aws_resources_raises_detailed_error_when_all_calls_fail() -> None:
    service = ResourceService()
    account = make_account("AWS")

    mock_ec2 = MagicMock()
    mock_s3 = MagicMock()
    mock_ec2.describe_instances.side_effect = Exception("AuthFailure")
    mock_ec2.describe_vpcs.side_effect = Exception("UnauthorizedOperation")
    mock_s3.list_buckets.side_effect = Exception("AccessDenied")

    session_instance = MagicMock()
    session_instance.client.side_effect = lambda service_name: {
        "ec2": mock_ec2,
        "s3": mock_s3,
    }[service_name]

    fake_boto3 = types.SimpleNamespace(Session=MagicMock(return_value=session_instance))

    with patch.dict(sys.modules, {"boto3": fake_boto3}):
        with pytest.raises(ResourceDiscoveryError) as exc_info:
            await service._discover_aws_resources(
                account,
                {
                    "access_key_id": "AKIAEXAMPLE123",
                    "secret_access_key": "secret-example-value",
                    "region": "us-east-1",
                },
            )

    assert "AWS discovery failed." in str(exc_info.value)
    assert "EC2: AuthFailure" in str(exc_info.value)
