from datetime import date, datetime

import pytest

from app.core.config import settings
from app.services.dashboard_service import DashboardService


@pytest.mark.asyncio
async def test_get_dashboard_metrics_builds_top_costly_services_from_filtered_service_rows() -> None:
    service = DashboardService()
    now = datetime.utcnow()

    async def fake_fetch_account_rows(user_id: int, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "region_code": "eu-zurich-1",
                "status": "ACTIVE",
                "latest_discovery_ui_status": "COMPLETED",
                "latest_discovery_progress": 100,
                "last_successful_sync_at": now,
                "last_discovery_run_status": "COMPLETED",
                "updated_at": now,
            }
        ]

    async def fake_fetch_resource_rows(user_id: int, cloud_account_id):
        return [
            {
                "resource_id": 8556,
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "resource_type": "Compute Instance",
                "resource_name": "test",
                "resource_identifier": "ocid1.instance.oc1..example",
                "region_code": "eu-zurich-1",
                "service_name": "Compute",
                "lifecycle_state": "STOPPED",
                "tags_json": "{}",
                "resource_metadata_json": "{}",
                "public_ip_address": "140.238.211.242",
                "private_ip_address": "10.0.0.34",
                "subnet_identifier": "ocid1.subnet.oc1..example",
                "subnet_type": "PUBLIC",
                "network_exposure_level": "PUBLIC",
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
                "canonical_exposure_category": "PUBLIC",
                "canonical_ownership_json": None,
                "updated_at": now,
            }
        ]

    async def fake_fetch_cost_freshness_rows(user_id: int, cloud_account_id):
        return []

    async def fake_fetch_service_cost_rows(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "service_name": "Compute",
                "canonical_service_category": "COMPUTE",
                "currency_code": "USD",
                "total_cost": 1772.8568,
            },
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "service_name": "Block Storage",
                "canonical_service_category": "STORAGE",
                "currency_code": "USD",
                "total_cost": 124.3301,
            },
        ]

    async def fake_fetch_top_costly_accounts(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "currency_code": "USD",
                "total_cost": 1897.1869,
            }
        ]

    async def fake_fetch_top_costly_services(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "service_name": "Compute",
                "canonical_service_category": "COMPUTE",
                "currency_code": "USD",
                "total_cost": 1772.8568,
            },
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "service_name": "Block Storage",
                "canonical_service_category": "STORAGE",
                "currency_code": "USD",
                "total_cost": 124.3301,
            },
        ]

    async def fake_fetch_daily_cost_analytics_rows(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "usage_date": "2026-03-23",
                "currency_code": "USD",
                "total_cost": 1772.8568,
            }
        ]

    async def fake_fetch_monthly_account_cost_rows(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "month_start": "2026-03-01",
                "currency_code": "USD",
                "total_cost": 1897.1869,
            }
        ]

    async def fake_fetch_service_cost_comparison_rows(user_id: int, month_start: date, cloud_account_id):
        return []

    async def fake_fetch_alert_rows(user_id: int, cloud_account_id):
        return []

    async def fake_fetch_recommendation_rows(user_id: int, cloud_account_id):
        return []

    async def fake_fetch_account_security_rows(user_id: int, cloud_account_id):
        return []

    async def fake_sync_generated_recommendations(**kwargs):
        return {"inserted": 0, "updated": 0, "skipped": 0}

    service._fetch_account_rows = fake_fetch_account_rows  # type: ignore[method-assign]
    service._fetch_resource_rows = fake_fetch_resource_rows  # type: ignore[method-assign]
    service._fetch_cost_freshness_rows = fake_fetch_cost_freshness_rows  # type: ignore[method-assign]
    service._fetch_service_cost_rows = fake_fetch_service_cost_rows  # type: ignore[method-assign]
    service._fetch_top_costly_accounts = fake_fetch_top_costly_accounts  # type: ignore[method-assign]
    service._fetch_top_costly_services = fake_fetch_top_costly_services  # type: ignore[method-assign]
    service._fetch_daily_cost_analytics_rows = fake_fetch_daily_cost_analytics_rows  # type: ignore[method-assign]
    service._fetch_monthly_account_cost_rows = fake_fetch_monthly_account_cost_rows  # type: ignore[method-assign]
    service._fetch_service_cost_comparison_rows = fake_fetch_service_cost_comparison_rows  # type: ignore[method-assign]
    service._fetch_alert_rows = fake_fetch_alert_rows  # type: ignore[method-assign]
    service._fetch_recommendation_rows = fake_fetch_recommendation_rows  # type: ignore[method-assign]
    service._fetch_account_security_rows = fake_fetch_account_security_rows  # type: ignore[method-assign]
    service.recommendation_service.sync_generated_recommendations = fake_sync_generated_recommendations  # type: ignore[method-assign]

    payload = await service.get_dashboard_metrics(
        user_id=21,
        month_start=date(2026, 3, 1),
    )

    assert payload["executive_insights"]["top_costly_services"] == [
        {
            "service_label": "Compute",
            "currency_code": "USD",
            "total_cost": 1772.8568,
            "canonical_service_category": "COMPUTE",
        },
        {
            "service_label": "Storage",
            "currency_code": "USD",
            "total_cost": 124.3301,
            "canonical_service_category": "STORAGE",
        },
    ]


@pytest.mark.asyncio
async def test_get_dashboard_metrics_converts_mixed_currency_costs_to_usd() -> None:
    service = DashboardService()
    now = datetime.utcnow()
    original_rates = dict(settings.currency_rates_to_usd)
    original_display_currency = settings.dashboard_display_currency_code
    settings.currency_rates_to_usd = {"USD": 1.0, "SGD": 0.7850}
    settings.dashboard_display_currency_code = "USD"

    async def fake_fetch_account_rows(user_id: int, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "region_code": "eu-zurich-1",
                "status": "ACTIVE",
                "latest_discovery_ui_status": "COMPLETED",
                "latest_discovery_progress": 100,
                "last_successful_sync_at": now,
                "last_discovery_run_status": "COMPLETED",
                "updated_at": now,
            },
            {
                "cloud_account_id": 31,
                "cloud_provider": "AZURE",
                "account_name": "Azure Finance",
                "region_code": "eastus",
                "status": "ACTIVE",
                "latest_discovery_ui_status": "COMPLETED",
                "latest_discovery_progress": 100,
                "last_successful_sync_at": now,
                "last_discovery_run_status": "COMPLETED",
                "updated_at": now,
            },
        ]

    async def fake_fetch_resource_rows(user_id: int, cloud_account_id):
        return []

    async def fake_fetch_cost_freshness_rows(user_id: int, cloud_account_id):
        return []

    async def fake_fetch_service_cost_rows(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "service_name": "Compute",
                "canonical_service_category": "COMPUTE",
                "currency_code": "USD",
                "total_cost": 100.0,
            },
            {
                "cloud_account_id": 31,
                "cloud_provider": "AZURE",
                "account_name": "Azure Finance",
                "service_name": "Virtual Machines",
                "canonical_service_category": "COMPUTE",
                "currency_code": "SGD",
                "total_cost": 100.0,
            },
        ]

    async def fake_fetch_top_costly_accounts(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "currency_code": "USD",
                "total_cost": 100.0,
            },
            {
                "cloud_account_id": 31,
                "cloud_provider": "AZURE",
                "account_name": "Azure Finance",
                "currency_code": "SGD",
                "total_cost": 100.0,
            },
        ]

    async def fake_fetch_top_costly_services(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "canonical_service_category": "COMPUTE",
                "service_name": "Compute",
                "currency_code": "USD",
                "total_cost": 100.0,
            },
            {
                "cloud_account_id": 31,
                "cloud_provider": "AZURE",
                "account_name": "Azure Finance",
                "canonical_service_category": "COMPUTE",
                "service_name": "Virtual Machines",
                "currency_code": "SGD",
                "total_cost": 100.0,
            },
        ]

    async def fake_fetch_daily_cost_analytics_rows(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "usage_date": "2026-03-23",
                "currency_code": "USD",
                "service_name": "Compute",
                "canonical_service_category": "COMPUTE",
                "total_cost": 100.0,
            },
            {
                "cloud_account_id": 31,
                "cloud_provider": "AZURE",
                "account_name": "Azure Finance",
                "usage_date": "2026-03-23",
                "currency_code": "SGD",
                "service_name": "Virtual Machines",
                "canonical_service_category": "COMPUTE",
                "total_cost": 100.0,
            },
        ]

    async def fake_fetch_monthly_account_cost_rows(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 25,
                "cloud_provider": "OCI",
                "account_name": "Office OCI",
                "month_start": "2026-03-01",
                "currency_code": "USD",
                "total_cost": 100.0,
            },
            {
                "cloud_account_id": 31,
                "cloud_provider": "AZURE",
                "account_name": "Azure Finance",
                "month_start": "2026-03-01",
                "currency_code": "SGD",
                "total_cost": 100.0,
            },
        ]

    async def fake_fetch_service_cost_comparison_rows(user_id: int, month_start: date, cloud_account_id):
        return [
            {
                "cloud_account_id": 31,
                "cloud_provider": "AZURE",
                "account_name": "Azure Finance",
                "month_start": "2026-03-01",
                "service_name": "Virtual Machines",
                "canonical_service_category": "COMPUTE",
                "canonical_pricing_model": "PAYG",
                "currency_code": "SGD",
                "total_cost": 100.0,
            }
        ]

    async def fake_fetch_alert_rows(user_id: int, cloud_account_id):
        return []

    async def fake_fetch_recommendation_rows(user_id: int, cloud_account_id):
        return []

    async def fake_fetch_account_security_rows(user_id: int, cloud_account_id):
        return []

    async def fake_sync_generated_recommendations(**kwargs):
        return {"inserted": 0, "updated": 0, "skipped": 0}

    async def fake_get_conversion_rate(source_currency_code: str, target_currency_code: str = "USD") -> float:
        rate_map = {"USD": 1.0, "SGD": 0.7850}
        return rate_map[source_currency_code]

    service._fetch_account_rows = fake_fetch_account_rows  # type: ignore[method-assign]
    service._fetch_resource_rows = fake_fetch_resource_rows  # type: ignore[method-assign]
    service._fetch_cost_freshness_rows = fake_fetch_cost_freshness_rows  # type: ignore[method-assign]
    service._fetch_service_cost_rows = fake_fetch_service_cost_rows  # type: ignore[method-assign]
    service._fetch_top_costly_accounts = fake_fetch_top_costly_accounts  # type: ignore[method-assign]
    service._fetch_top_costly_services = fake_fetch_top_costly_services  # type: ignore[method-assign]
    service._fetch_daily_cost_analytics_rows = fake_fetch_daily_cost_analytics_rows  # type: ignore[method-assign]
    service._fetch_monthly_account_cost_rows = fake_fetch_monthly_account_cost_rows  # type: ignore[method-assign]
    service._fetch_service_cost_comparison_rows = fake_fetch_service_cost_comparison_rows  # type: ignore[method-assign]
    service._fetch_alert_rows = fake_fetch_alert_rows  # type: ignore[method-assign]
    service._fetch_recommendation_rows = fake_fetch_recommendation_rows  # type: ignore[method-assign]
    service._fetch_account_security_rows = fake_fetch_account_security_rows  # type: ignore[method-assign]
    service.recommendation_service.sync_generated_recommendations = fake_sync_generated_recommendations  # type: ignore[method-assign]
    service.exchange_rate_service.get_conversion_rate = fake_get_conversion_rate  # type: ignore[method-assign]

    try:
        payload = await service.get_dashboard_metrics(
            user_id=21,
            month_start=date(2026, 3, 1),
        )
    finally:
        settings.currency_rates_to_usd = original_rates
        settings.dashboard_display_currency_code = original_display_currency

    total_cost_row = payload["total_cost"][0]
    assert total_cost_row["currency_code"] == "USD"
    assert total_cost_row["total_cost"] == pytest.approx(178.5, rel=1e-6)

    provider_costs = {row["cloud_provider"]: row for row in payload["cost_by_provider"]}
    assert provider_costs["OCI"]["currency_code"] == "USD"
    assert provider_costs["OCI"]["total_cost"] == pytest.approx(100.0, rel=1e-6)
    assert provider_costs["AZURE"]["currency_code"] == "USD"
    assert provider_costs["AZURE"]["total_cost"] == pytest.approx(78.5, rel=1e-6)

    trend_row = payload["cost_trend"][0]
    assert trend_row["currency_code"] == "USD"
    assert trend_row["total_cost"] == pytest.approx(178.5, rel=1e-6)

    monthly_row = payload["monthly_trend"][0]
    assert monthly_row["currency_code"] == "USD"
    assert monthly_row["total_cost"] == pytest.approx(178.5, rel=1e-6)

    top_accounts = payload["executive_insights"]["top_costly_accounts"]
    assert top_accounts[0]["account_name"] == "Office OCI"
    assert top_accounts[0]["currency_code"] == "USD"
    assert top_accounts[1]["account_name"] == "Azure Finance"
    assert top_accounts[1]["currency_code"] == "USD"
    assert top_accounts[1]["total_cost"] == pytest.approx(78.5, rel=1e-6)

    top_services = payload["executive_insights"]["top_costly_services"]
    assert top_services[0]["currency_code"] == "USD"
    assert top_services[1]["currency_code"] == "USD"
    assert top_services[1]["total_cost"] == pytest.approx(78.5, rel=1e-6)


def test_normalize_recommendation_savings_caps_totals_to_live_spend() -> None:
    service = DashboardService()

    recommendation_rows = [
        {
            "recommendation_id": 1,
            "cloud_account_id": 25,
            "cloud_provider": "OCI",
            "account_name": "Office OCI",
            "resource_id": 1001,
            "resource_name": "db-1",
            "recommendation_type": "UNDERUSED_DATABASE",
            "recommendation_title": "Review database sizing for db-1",
            "recommendation_details": "",
            "estimated_monthly_savings": 900.0,
            "implementation_effort": "MEDIUM",
            "status": "OPEN",
            "owner_tag": None,
            "application_tag": None,
            "cost_center_tag": None,
            "recommended_action": "Review DB shape",
            "action_owner": None,
            "created_at": None,
        },
        {
            "recommendation_id": 2,
            "cloud_account_id": 25,
            "cloud_provider": "OCI",
            "account_name": "Office OCI",
            "resource_id": 1002,
            "resource_name": "db-2",
            "recommendation_type": "UNDERUSED_DATABASE",
            "recommendation_title": "Review database sizing for db-2",
            "recommendation_details": "",
            "estimated_monthly_savings": 900.0,
            "implementation_effort": "MEDIUM",
            "status": "OPEN",
            "owner_tag": None,
            "application_tag": None,
            "cost_center_tag": None,
            "recommended_action": "Review DB shape",
            "action_owner": None,
            "created_at": None,
        },
        {
            "recommendation_id": 3,
            "cloud_account_id": 25,
            "cloud_provider": "OCI",
            "account_name": "Office OCI",
            "resource_id": None,
            "resource_name": None,
            "recommendation_type": "COMMITMENT_PLANNING",
            "recommendation_title": "Commit baseline spend",
            "recommendation_details": "",
            "estimated_monthly_savings": 700.0,
            "implementation_effort": "MEDIUM",
            "status": "OPEN",
            "owner_tag": None,
            "application_tag": None,
            "cost_center_tag": None,
            "recommended_action": "Review commitment",
            "action_owner": None,
            "created_at": None,
        },
    ]
    monthly_account_cost_rows = [
        {
            "cloud_account_id": 25,
            "cloud_provider": "OCI",
            "account_name": "Office OCI",
            "month_start": "2026-03-01",
            "currency_code": "USD",
            "total_cost": 1000.0,
        }
    ]
    service_comparison_rows = [
        {
            "cloud_account_id": 25,
            "cloud_provider": "OCI",
            "account_name": "Office OCI",
            "month_start": "2026-03-01",
            "service_name": "Oracle Database",
            "canonical_service_category": "DATABASE",
            "canonical_pricing_model": "PAYG",
            "currency_code": "USD",
            "total_cost": 1000.0,
        }
    ]

    normalized = service._normalize_recommendation_savings(  # type: ignore[attr-defined]
        recommendation_rows,
        monthly_account_cost_rows,
        service_comparison_rows,
    )

    total_savings = sum(float(row["estimated_monthly_savings"]) for row in normalized)
    commitment = next(row for row in normalized if row["recommendation_type"] == "COMMITMENT_PLANNING")
    database_rows = [row for row in normalized if row["recommendation_type"] == "UNDERUSED_DATABASE"]

    assert total_savings <= 600.0
    assert commitment["estimated_monthly_savings"] <= 180.0
    assert sum(float(row["estimated_monthly_savings"]) for row in database_rows) <= 420.0
