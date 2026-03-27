from app.services.recommendation_service import RecommendationService


def test_build_generated_recommendation_candidates_includes_savings_and_governance_items() -> None:
    service = RecommendationService()

    account_rows = [
        {
            "cloud_account_id": 24,
            "cloud_provider": "OCI",
            "account_name": "Prod OCI",
        }
    ]
    resource_rows = [
        {
            "resource_id": 101,
            "cloud_account_id": 24,
            "cloud_provider": "OCI",
            "account_name": "Prod OCI",
            "resource_type": "Compute Instance",
            "resource_name": "oci-vm-01",
            "resource_identifier": "ocid1.instance.oc1..example",
            "region_code": "ap-hyderabad-1",
            "service_name": "Compute",
            "lifecycle_state": "STOPPED",
            "tags_json": "{}",
            "resource_metadata_json": '{"cpu_utilization": 4, "network": 0.2, "shape": "VM.Standard3.Flex"}',
            "public_ip_address": "198.51.100.10",
            "private_ip_address": "10.0.0.5",
            "subnet_identifier": "subnet-1",
            "subnet_type": "PUBLIC",
            "network_exposure_level": "PUBLIC",
            "load_balancer_visibility": None,
            "bucket_public_access": None,
            "db_endpoint_exposure": None,
            "owner_tag": None,
            "environment_tag": "prod",
            "cost_center_tag": None,
            "application_tag": "portal",
            "business_unit_tag": "digital",
            "canonical_resource_category": "COMPUTE",
            "canonical_service_category": "COMPUTE",
            "canonical_exposure_category": "PUBLIC",
            "canonical_ownership_json": None,
            "updated_at": None,
        }
    ]
    daily_cost_rows = [
        {
            "cloud_account_id": 24,
            "cloud_provider": "OCI",
            "account_name": "Prod OCI",
            "usage_date": "2026-03-24",
            "currency_code": "USD",
            "total_cost": 300.0,
        }
    ]
    monthly_account_cost_rows = [
        {
            "cloud_account_id": 24,
            "cloud_provider": "OCI",
            "account_name": "Prod OCI",
            "month_start": "2026-01-01",
            "currency_code": "USD",
            "total_cost": 950.0,
        },
        {
            "cloud_account_id": 24,
            "cloud_provider": "OCI",
            "account_name": "Prod OCI",
            "month_start": "2026-02-01",
            "currency_code": "USD",
            "total_cost": 1000.0,
        },
        {
            "cloud_account_id": 24,
            "cloud_provider": "OCI",
            "account_name": "Prod OCI",
            "month_start": "2026-03-01",
            "currency_code": "USD",
            "total_cost": 1020.0,
        },
    ]
    service_comparison_rows = [
        {
            "cloud_account_id": 24,
            "cloud_provider": "OCI",
            "account_name": "Prod OCI",
            "month_start": "2026-03-01",
            "service_name": "Compute",
            "canonical_service_category": "COMPUTE",
            "canonical_pricing_model": None,
            "currency_code": "USD",
            "total_cost": 800.0,
        },
        {
            "cloud_account_id": 24,
            "cloud_provider": "OCI",
            "account_name": "Prod OCI",
            "month_start": "2026-03-01",
            "service_name": "Database",
            "canonical_service_category": "DATABASE",
            "canonical_pricing_model": None,
            "currency_code": "USD",
            "total_cost": 250.0,
        },
    ]

    items = service.build_generated_recommendation_candidates(
        account_rows=account_rows,
        resource_rows=resource_rows,
        daily_cost_rows=daily_cost_rows,
        monthly_account_cost_rows=monthly_account_cost_rows,
        service_comparison_rows=service_comparison_rows,
    )

    recommendation_types = {item["recommendation_type"] for item in items}

    assert "OVERSIZED_COMPUTE" in recommendation_types
    assert "COMMITMENT_PLANNING" in recommendation_types
    assert "FIX_OWNERSHIP_TAGS" in recommendation_types
    assert "REVIEW_PUBLIC_EXPOSURE" in recommendation_types
    assert any(item["estimated_monthly_savings"] > 0 for item in items)
