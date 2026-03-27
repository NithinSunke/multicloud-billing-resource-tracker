from app.services.normalization_backfill_service import NormalizationBackfillService
from app.services.normalization_service import NormalizationService


def test_normalize_resource_maps_common_cloud_shapes() -> None:
    normalized = NormalizationService.normalize_resource(
        cloud_provider="AWS",
        resource_type="EC2 Instance",
        service_name="Amazon EC2",
        metadata={
            "public_ip_addresses": ["198.51.100.10"],
            "subnet_type": "PUBLIC",
            "network_exposure_level": "PUBLIC",
        },
        ownership={
            "owner_tag": "platform-team",
            "environment_tag": "prod",
            "cost_center_tag": "cc-100",
            "application_tag": "portal",
            "business_unit_tag": "digital",
        },
    )

    assert normalized["canonical_resource_category"] == "COMPUTE"
    assert normalized["canonical_service_category"] == "COMPUTE_INSTANCE"
    assert normalized["canonical_exposure_category"] == "PUBLIC"
    assert '"owner": "platform-team"' in normalized["canonical_ownership_json"]


def test_normalize_cost_maps_pricing_and_unit_dimensions() -> None:
    normalized = NormalizationService.normalize_cost(
        cloud_provider="AZURE",
        service_name="Virtual Machines",
        usage_unit="Hrs",
        raw_payload={"pricingModel": "OnDemand"},
        cost_category="DAILY",
    )

    assert normalized["canonical_service_category"] == "COMPUTE"
    assert normalized["canonical_pricing_model"] == "CONSUMPTION"
    assert normalized["canonical_unit_family"] == "COMPUTE_TIME"
    assert '"provider": "AZURE"' in normalized["canonical_dimension_json"]


def test_backfill_metadata_overlay_uses_explicit_columns() -> None:
    service = NormalizationBackfillService()
    metadata = service._build_resource_metadata(
        (
            1,
            "OCI",
            "Load Balancer",
            "Load Balancer",
            "{}",
            "{}",
            "203.0.113.5",
            "10.0.0.10",
            "subnet-1",
            "PUBLIC",
            "PUBLIC",
            "PUBLIC",
            None,
            None,
            "owner-a",
            "prod",
            "cc-1",
            "app-a",
            "bu-a",
        )
    )

    assert metadata["public_ip_addresses"] == ["203.0.113.5"]
    assert metadata["private_ip_addresses"] == ["10.0.0.10"]
    assert metadata["subnet_type"] == "PUBLIC"
    assert metadata["load_balancer_visibility"] == "PUBLIC"


def test_normalization_extracts_nested_public_ip_and_exposure_signals() -> None:
    signals = NormalizationService.extract_resource_metadata_signals(
        {
            "nic": {
                "publicIpAddress": "198.51.100.25",
                "privateIpAddress": "10.0.0.25",
            },
            "security_exposure": {
                "network_exposure_level": "PUBLIC",
            },
            "subnetId": "subnet-25",
        }
    )

    assert signals["public_ip_addresses"] == ["198.51.100.25"]
    assert signals["private_ip_addresses"] == ["10.0.0.25"]
    assert signals["network_exposure_level"] == "PUBLIC"
    assert signals["subnet_identifier"] == "subnet-25"
