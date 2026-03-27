from datetime import date, datetime, timezone

from app.services.analytics_service import AnalyticsService


def test_build_inventory_analytics_moves_resource_intelligence_backend() -> None:
    service = AnalyticsService()
    account_rows = [
        {
            "cloud_account_id": 1,
            "cloud_provider": "AWS",
            "account_name": "Prod AWS",
            "region_code": "us-east-1",
            "status": "ACTIVE",
            "updated_at": datetime.now(timezone.utc),
        }
    ]
    resource_rows = [
        {
            "resource_id": 101,
            "cloud_account_id": 1,
            "cloud_provider": "AWS",
            "account_name": "Prod AWS",
            "resource_type": "Compute Instance",
            "resource_name": "web-01",
            "resource_identifier": "i-101",
            "region_code": "us-east-1a",
            "service_name": "EC2",
            "lifecycle_state": "STOPPED",
            "tags_json": "{}",
            "resource_metadata_json": "{}",
            "public_ip_address": None,
            "private_ip_address": "10.0.0.10",
            "subnet_identifier": "subnet-1",
            "subnet_type": "PRIVATE",
            "network_exposure_level": "PRIVATE",
            "load_balancer_visibility": None,
            "bucket_public_access": None,
            "db_endpoint_exposure": None,
            "owner_tag": None,
            "environment_tag": None,
            "cost_center_tag": None,
            "application_tag": None,
            "business_unit_tag": None,
            "canonical_resource_category": "COMPUTE",
            "canonical_service_category": "COMPUTE_INSTANCE",
            "canonical_exposure_category": "PRIVATE",
            "canonical_ownership_json": None,
            "updated_at": datetime.now(timezone.utc),
        },
        {
            "resource_id": 102,
            "cloud_account_id": 1,
            "cloud_provider": "AWS",
            "account_name": "Prod AWS",
            "resource_type": "Storage Bucket",
            "resource_name": "public-site-bucket",
            "resource_identifier": "bucket-1",
            "region_code": "us-east-1",
            "service_name": "S3",
            "lifecycle_state": "AVAILABLE",
            "tags_json": '{"public":"true"}',
            "resource_metadata_json": "{}",
            "public_ip_address": None,
            "private_ip_address": None,
            "subnet_identifier": None,
            "subnet_type": None,
            "network_exposure_level": None,
            "load_balancer_visibility": None,
            "bucket_public_access": "PUBLIC",
            "db_endpoint_exposure": None,
            "owner_tag": "platform-team",
            "environment_tag": "prod",
            "cost_center_tag": "cc-1",
            "application_tag": "portal",
            "business_unit_tag": "digital",
            "canonical_resource_category": "STORAGE",
            "canonical_service_category": "OBJECT_STORAGE",
            "canonical_exposure_category": "PUBLIC",
            "canonical_ownership_json": None,
            "updated_at": datetime.now(timezone.utc),
        },
    ]

    payload = service.build_inventory_analytics(account_rows, resource_rows)

    assert payload["category_cards"][0]["count"] == 1
    assert payload["category_cards"][1]["count"] == 1
    assert payload["idle_resources"]["total_count"] == 1
    assert payload["public_exposure"]["total_count"] == 1
    assert payload["idle_resources"]["groups"][0]["items"][0]["resource_name"] == "web-01"
    assert payload["public_exposure"]["items"][0]["resource_name"] == "public-site-bucket"


def test_identify_public_exposure_reads_nested_metadata_fallbacks() -> None:
    service = AnalyticsService()

    exposure = service.identify_public_exposure(
        {
            "resource_id": 301,
            "cloud_account_id": 10,
            "cloud_provider": "AZURE",
            "account_name": "Azure Prod",
            "resource_type": "Compute Instance",
            "resource_name": "app-vm-01",
            "resource_identifier": "vm-301",
            "region_code": "eastus",
            "service_name": "Virtual Machines",
            "lifecycle_state": "RUNNING",
            "tags_json": "{}",
            "resource_metadata_json": '{"network":{"publicIpAddress":"198.51.100.30"},"security_exposure":{"network_exposure_level":"PUBLIC"}}',
            "public_ip_address": None,
            "private_ip_address": None,
            "subnet_identifier": None,
            "subnet_type": None,
            "network_exposure_level": None,
            "load_balancer_visibility": None,
            "bucket_public_access": None,
            "db_endpoint_exposure": None,
            "owner_tag": "team-a",
            "environment_tag": "prod",
            "cost_center_tag": "cc-1",
            "application_tag": "portal",
            "business_unit_tag": "digital",
            "canonical_resource_category": "COMPUTE",
            "canonical_service_category": "COMPUTE_INSTANCE",
            "canonical_exposure_category": "UNKNOWN",
            "canonical_ownership_json": None,
            "updated_at": datetime.now(timezone.utc),
        }
    )

    assert exposure is not None
    assert exposure["severity"] == "high"
    assert "198.51.100.30" in exposure["reason"]


def test_build_service_cost_by_account_uses_canonical_labels() -> None:
    service = AnalyticsService()
    account_rows = [
        {
            "cloud_account_id": 1,
            "cloud_provider": "AWS",
            "account_name": "Prod AWS",
            "region_code": "us-east-1",
            "status": "ACTIVE",
            "updated_at": datetime.now(timezone.utc),
        }
    ]
    service_cost_rows = [
        {
            "cloud_account_id": 1,
            "cloud_provider": "AWS",
            "account_name": "Prod AWS",
            "service_name": "AmazonEC2",
            "canonical_service_category": "COMPUTE",
            "currency_code": "USD",
            "total_cost": 120.0,
        },
        {
            "cloud_account_id": 1,
            "cloud_provider": "AWS",
            "account_name": "Prod AWS",
            "service_name": "AmazonEBS",
            "canonical_service_category": "STORAGE",
            "currency_code": "USD",
            "total_cost": 40.0,
        },
    ]

    payload = service.build_service_cost_by_account(account_rows, service_cost_rows)

    assert payload[0]["services"][0]["service_label"] == "Compute"
    assert payload[0]["services"][0]["total_cost"] == 120.0
    assert payload[0]["services"][1]["service_label"] == "Storage"


def test_build_savings_pipeline_excludes_zero_savings_governance_rows() -> None:
    service = AnalyticsService()

    payload = service._build_savings_pipeline(
        [
            {
                "recommendation_type": "FIX_OWNERSHIP_TAGS",
                "status": "OPEN",
                "estimated_monthly_savings": 0,
            },
            {
                "recommendation_type": "OVERSIZED_COMPUTE",
                "status": "OPEN",
                "estimated_monthly_savings": 225.5,
            },
            {
                "recommendation_type": "COMMITMENT_PLANNING",
                "status": "ACCEPTED",
                "estimated_monthly_savings": 410.0,
            },
        ]
    )

    assert payload["open_count"] == 1
    assert payload["accepted_count"] == 1
    assert payload["estimated_monthly_savings"] == 635.5
    assert len(payload["top_recommendations"]) == 2


def test_build_account_health_uses_backend_analytics_status() -> None:
    service = AnalyticsService()
    now = datetime.now(timezone.utc)
    account_rows = [
        {
            "cloud_account_id": 1,
            "cloud_provider": "OCI",
            "account_name": "OCI Prod",
            "region_code": "us-phoenix-1",
            "status": "ACTIVE",
            "updated_at": now,
        }
    ]
    resource_rows = []
    cost_rows = []

    payload = service.build_account_health(account_rows, resource_rows, cost_rows, date.today().replace(day=1))

    assert payload[0]["freshness_status"] == "NO_DISCOVERY"
    assert payload[0]["resource_count"] == 0


def test_available_state_is_not_counted_as_idle() -> None:
    service = AnalyticsService()

    assert service.is_idle_resource("AVAILABLE") is False
    assert service.is_idle_resource("STOPPED") is True


def test_service_aware_idle_detection_keeps_available_database_out_of_idle() -> None:
    service = AnalyticsService()
    row = {
        "resource_type": "Database System",
        "service_name": "Database",
        "resource_name": "dbcs-host",
        "resource_identifier": "dbcs-1",
        "lifecycle_state": "AVAILABLE",
        "canonical_resource_category": "DATABASE",
        "resource_metadata_json": "{}",
    }

    assert service.is_idle_resource(row) is False


def test_service_aware_idle_detection_allows_unattached_storage() -> None:
    service = AnalyticsService()
    row = {
        "resource_type": "Block Volume",
        "service_name": "Block Storage",
        "resource_name": "data-volume-01",
        "resource_identifier": "vol-1",
        "lifecycle_state": "AVAILABLE",
        "canonical_resource_category": "STORAGE",
        "resource_metadata_json": '{"attachment_state":"UNATTACHED"}',
    }

    assert service.is_idle_resource(row) is True


def test_nat_gateway_public_ip_is_not_treated_as_idle() -> None:
    service = AnalyticsService()
    row = {
        "resource_type": "Public IP",
        "service_name": "Networking",
        "resource_name": "IP for NAT gateway: ocid1.natgateway.oc1.ap-hyderabad-1.example",
        "resource_identifier": "ocid1.publicip.oc1..example",
        "lifecycle_state": "AVAILABLE",
        "canonical_resource_category": "NETWORK",
        "private_ip_address": None,
        "resource_metadata_json": '{"network_exposure_level":"PUBLIC","subnet_type":"PUBLIC"}',
    }

    assert service.is_idle_resource(row) is False


def test_build_optimization_insights_scores_idle_and_cost_signals() -> None:
    service = AnalyticsService()
    now = datetime.now(timezone.utc)
    resource_rows = [
        {
            "resource_id": 201,
            "cloud_account_id": 7,
            "cloud_provider": "AWS",
            "account_name": "Prod AWS",
            "resource_type": "Compute Instance",
            "resource_name": "batch-worker-01",
            "resource_identifier": "i-201",
            "region_code": "us-east-1",
            "service_name": "EC2",
            "lifecycle_state": "STOPPED",
            "tags_json": "{}",
            "resource_metadata_json": '{"cpu_utilization_avg": 6, "network_avg_mbps": 0.4, "instance_type": "m5.2xlarge"}',
            "public_ip_address": None,
            "private_ip_address": "10.0.0.20",
            "subnet_identifier": "subnet-1",
            "subnet_type": "PRIVATE",
            "network_exposure_level": "PRIVATE",
            "load_balancer_visibility": None,
            "bucket_public_access": None,
            "db_endpoint_exposure": None,
            "owner_tag": "team-a",
            "environment_tag": "prod",
            "cost_center_tag": "cc-1",
            "application_tag": "jobs",
            "business_unit_tag": "ops",
            "canonical_resource_category": "COMPUTE",
            "canonical_service_category": "COMPUTE_INSTANCE",
            "canonical_exposure_category": "PRIVATE",
            "canonical_ownership_json": None,
            "updated_at": now,
        }
    ]
    daily_cost_rows = [
        {"cloud_account_id": 7, "cloud_provider": "AWS", "account_name": "Prod AWS", "usage_date": "2026-03-20", "currency_code": "USD", "service_name": "AmazonEC2", "canonical_service_category": "COMPUTE", "total_cost": 100.0},
        {"cloud_account_id": 7, "cloud_provider": "AWS", "account_name": "Prod AWS", "usage_date": "2026-03-21", "currency_code": "USD", "service_name": "AmazonEC2", "canonical_service_category": "COMPUTE", "total_cost": 110.0},
        {"cloud_account_id": 7, "cloud_provider": "AWS", "account_name": "Prod AWS", "usage_date": "2026-03-22", "currency_code": "USD", "service_name": "AmazonEC2", "canonical_service_category": "COMPUTE", "total_cost": 95.0},
        {"cloud_account_id": 7, "cloud_provider": "AWS", "account_name": "Prod AWS", "usage_date": "2026-03-23", "currency_code": "USD", "service_name": "AmazonEC2", "canonical_service_category": "COMPUTE", "total_cost": 260.0},
    ]
    monthly_account_cost_rows = [
        {"cloud_account_id": 7, "cloud_provider": "AWS", "account_name": "Prod AWS", "month_start": "2026-01-01", "currency_code": "USD", "total_cost": 1200.0},
        {"cloud_account_id": 7, "cloud_provider": "AWS", "account_name": "Prod AWS", "month_start": "2026-02-01", "currency_code": "USD", "total_cost": 1250.0},
        {"cloud_account_id": 7, "cloud_provider": "AWS", "account_name": "Prod AWS", "month_start": "2026-03-01", "currency_code": "USD", "total_cost": 1750.0},
    ]
    service_comparison_rows = [
        {"cloud_account_id": 7, "cloud_provider": "AWS", "account_name": "Prod AWS", "month_start": "2026-02-01", "service_name": "AmazonEC2", "canonical_service_category": "COMPUTE", "canonical_pricing_model": "CONSUMPTION", "currency_code": "USD", "total_cost": 600.0},
        {"cloud_account_id": 7, "cloud_provider": "AWS", "account_name": "Prod AWS", "month_start": "2026-03-01", "service_name": "AmazonEC2", "canonical_service_category": "COMPUTE", "canonical_pricing_model": "CONSUMPTION", "currency_code": "USD", "total_cost": 1050.0},
    ]

    payload = service.build_optimization_insights(
        resource_rows,
        daily_cost_rows,
        monthly_account_cost_rows,
        service_comparison_rows,
    )

    assert payload["idle_resource_scoring"]["high_risk_count"] == 1
    assert payload["idle_resource_scoring"]["resources"][0]["resource_name"] == "batch-worker-01"
    assert payload["cost_anomalies"]["total_count"] >= 1
    assert payload["rightsizing_recommendations"]["items"][0]["recommendation_type"] == "OVERSIZED_COMPUTE"
    assert payload["commitment_planning"]["candidate_count"] == 1


def test_build_cost_anomalies_detects_daily_spend_drop() -> None:
    service = AnalyticsService()
    daily_rows = [
        {"cloud_account_id": 25, "cloud_provider": "OCI", "account_name": "office account", "usage_date": "2026-03-19", "currency_code": "USD", "service_name": "ALL_SERVICES", "canonical_service_category": "OTHER_SERVICES", "total_cost": 2767.56},
        {"cloud_account_id": 25, "cloud_provider": "OCI", "account_name": "office account", "usage_date": "2026-03-20", "currency_code": "USD", "service_name": "ALL_SERVICES", "canonical_service_category": "OTHER_SERVICES", "total_cost": 2763.52},
        {"cloud_account_id": 25, "cloud_provider": "OCI", "account_name": "office account", "usage_date": "2026-03-21", "currency_code": "USD", "service_name": "ALL_SERVICES", "canonical_service_category": "OTHER_SERVICES", "total_cost": 2760.17},
        {"cloud_account_id": 25, "cloud_provider": "OCI", "account_name": "office account", "usage_date": "2026-03-22", "currency_code": "USD", "service_name": "ALL_SERVICES", "canonical_service_category": "OTHER_SERVICES", "total_cost": 2759.78},
        {"cloud_account_id": 25, "cloud_provider": "OCI", "account_name": "office account", "usage_date": "2026-03-23", "currency_code": "USD", "service_name": "ALL_SERVICES", "canonical_service_category": "OTHER_SERVICES", "total_cost": 1772.85},
    ]

    anomalies = service.build_cost_anomalies(daily_rows, [], [])

    assert anomalies[0]["anomaly_type"] == "DAILY_SPEND_DROP"
    assert anomalies[0]["account_name"] == "office account"
    assert anomalies[0]["change_percent"] < 0


def test_build_executive_insights_falls_back_to_live_anomalies() -> None:
    service = AnalyticsService()
    payload = service.build_executive_insights(
        total_cost_rows=[],
        budget_rows=[],
        top_account_rows=[],
        top_service_rows=[],
        alert_rows=[],
        recommendation_rows=[],
        live_anomaly_rows=[
            {
                "anomaly_type": "DAILY_SPEND_DROP",
                "severity": "MEDIUM",
                "cloud_provider": "OCI",
                "account_name": "office account",
                "baseline_amount": 2760.0,
                "current_amount": 1772.0,
                "message": "Latest daily spend is materially below the recent daily baseline.",
            }
        ],
    )

    assert len(payload["anomaly_alerts"]) == 1
    assert payload["anomaly_alerts"][0]["alert_type"] == "DAILY_SPEND_DROP"
