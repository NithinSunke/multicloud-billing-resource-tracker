from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_current_user
from app.main import app
from app.models.user import User
from app.services.dashboard_service import DashboardService


def make_user() -> User:
    return User(
        user_id=21,
        email="dashboard.user@multicloud.local",
        full_name="Dashboard User",
        password_hash="$2b$12$exampleexampleexampleexampleexampleexampleexample",
        is_active="Y",
        created_at=datetime.now(timezone.utc),
    )


class DummyDashboardService:
    async def get_dashboard_metrics(self, user_id: int, month_start, cloud_account_id=None):
        assert user_id == 21
        assert month_start.isoformat() == "2026-03-01"
        return {
            "total_cost": [{"currency_code": "USD", "total_cost": 62045.2592}],
            "cost_by_provider": [
                {"cloud_provider": "AWS", "currency_code": "USD", "total_cost": 0.0},
                {"cloud_provider": "OCI", "currency_code": "USD", "total_cost": 62045.2592},
            ],
            "cost_trend": [
                {"usage_date": "2026-03-01", "currency_code": "USD", "total_cost": 100.0},
                {"usage_date": "2026-03-02", "currency_code": "USD", "total_cost": 200.0},
            ],
            "monthly_trend": [
                {"month_start": "2025-10-01", "currency_code": "USD", "total_cost": 12000.0},
                {"month_start": "2026-03-01", "currency_code": "USD", "total_cost": 62045.2592},
            ],
            "resource_summary": [
                {"cloud_provider": "AWS", "resource_count": 1, "compute_count": 1, "storage_count": 0, "network_count": 0},
                {"cloud_provider": "OCI", "resource_count": 21, "compute_count": 5, "storage_count": 8, "network_count": 8},
            ],
            "linked_accounts": [
                {"cloud_account_id": 24, "cloud_provider": "OCI", "account_name": "Prod OCI"},
                {"cloud_account_id": 25, "cloud_provider": "AWS", "account_name": "Prod AWS"},
            ],
            "operations_summary": {
                "total_accounts": 2,
                "active_accounts": 2,
                "accounts_with_errors": 0,
                "stale_accounts": 1,
                "accounts_without_resources": 0,
                "accounts_without_cost_data": 0,
            },
            "governance_summary": {
                "idle_resource_count": 8,
                "public_exposure_count": 2,
                "untagged_resource_count": 1,
                "running_compute_count": 3,
                "stopped_compute_count": 5,
            },
            "account_health": [
                {
                    "cloud_account_id": 24,
                    "cloud_provider": "OCI",
                    "account_name": "Prod OCI",
                    "status": "ACTIVE",
                    "region_code": "ap-hyderabad-1",
                    "last_account_update_at": "2026-03-20T12:00:00+00:00",
                    "last_resource_refresh_at": "2026-03-23T11:00:00+00:00",
                    "last_cost_usage_date": "2026-03-23",
                    "resource_count": 21,
                    "idle_resource_count": 8,
                    "public_exposure_count": 2,
                    "freshness_status": "HEALTHY",
                }
            ],
            "service_cost_by_account": [
                {
                    "cloud_account_id": 24,
                    "account_name": "Prod OCI",
                    "cloud_provider": "OCI",
                    "services": [
                        {
                            "service_label": "Compute",
                            "canonical_service_category": "COMPUTE",
                            "currency_code": "USD",
                            "total_cost": 23000.0,
                        }
                    ],
                }
            ],
            "inventory_analytics": {
                "category_cards": [
                    {"key": "compute", "label": "Compute Instances", "count": 5, "subtitle": "VMs, EC2, Compute Engine"},
                    {"key": "storage", "label": "Storage", "count": 8, "subtitle": "S3, Blob, Buckets"},
                    {"key": "database", "label": "Databases", "count": 3, "subtitle": "RDS, Cloud SQL, OCI DB, SQL"},
                    {"key": "kubernetes", "label": "Kubernetes", "count": 1, "subtitle": "EKS, AKS, GKE, OKE clusters"},
                    {"key": "network", "label": "Network", "count": 4, "subtitle": "VPC, VCN, LB, subnets"},
                ],
                "provider_inventory": [
                    {"cloud_provider": "AWS", "resource_count": 1},
                    {"cloud_provider": "OCI", "resource_count": 21},
                    {"cloud_provider": "AZURE", "resource_count": 0},
                    {"cloud_provider": "GCP", "resource_count": 0},
                ],
                "idle_resources": {
                    "total_count": 8,
                    "by_category": [
                        {"key": "compute", "label": "Compute", "count": 5, "subtitle": "Stopped or deallocated VMs"}
                    ],
                    "groups": [],
                },
                "public_exposure": {
                    "total_count": 2,
                    "by_category": [
                        {"key": "network", "label": "Network", "count": 2}
                    ],
                    "items": [],
                },
                "linked_account_count": 2,
            },
            "executive_insights": {
                "budget_vs_actual": {
                    "currency_code": "USD",
                    "configured_budget": 70000.0,
                    "actual_cost": 62045.2592,
                    "variance_amount": -7954.7408,
                    "percent_used": 88.64,
                    "budget_alert_count": 1,
                    "has_budget": True,
                },
                "top_costly_accounts": [
                    {"cloud_account_id": 24, "cloud_provider": "OCI", "account_name": "Prod OCI", "currency_code": "USD", "total_cost": 62045.2592}
                ],
                "top_costly_services": [
                    {"service_label": "Compute", "currency_code": "USD", "total_cost": 23000.0, "canonical_service_category": "COMPUTE"}
                ],
                "anomaly_alerts": [
                    {
                        "alert_id": 1,
                        "cloud_account_id": 24,
                        "cloud_provider": "OCI",
                        "account_name": "Prod OCI",
                        "alert_type": "MONTHLY_BUDGET",
                        "severity": "HIGH",
                        "alert_message": "Monthly spend exceeded threshold",
                        "threshold_value": 70000.0,
                        "current_value": 62045.2592,
                        "status": "OPEN",
                        "created_at": "2026-03-20T12:00:00+00:00",
                    }
                ],
                "savings_pipeline": {
                    "open_count": 1,
                    "accepted_count": 0,
                    "implemented_count": 0,
                    "dismissed_count": 0,
                    "estimated_monthly_savings": 245.75,
                    "top_recommendations": [
                        {
                            "recommendation_id": 1,
                            "cloud_account_id": 24,
                            "cloud_provider": "OCI",
                            "account_name": "Prod OCI",
                            "resource_id": 101,
                            "recommendation_type": "RIGHTSIZE",
                            "recommendation_title": "Right size idle instance",
                            "recommendation_details": "Move to a smaller shape",
                            "estimated_monthly_savings": 245.75,
                            "implementation_effort": "LOW",
                            "status": "OPEN",
                            "created_at": "2026-03-19T10:00:00+00:00",
                        }
                    ],
                },
            },
            "operations_insights": {
                "orphaned_resources": [],
                "expiring_credentials": [],
                "failed_discoveries": [],
                "stale_accounts": [],
            },
            "governance_insights": {
                "publicly_exposed_assets": [],
                "untagged_resources": [],
                "noncompliant_regions": [],
                "resources_without_owner_cost_center": [],
                "risky_identity_patterns": [],
            },
            "optimization_insights": {
                "idle_resource_scoring": {
                    "high_risk_count": 2,
                    "medium_risk_count": 1,
                    "total_estimated_monthly_savings": 540.5,
                    "factor_summary": [
                        {"factor_key": "stopped_state", "factor_label": "Stopped or inactive state", "count": 2}
                    ],
                    "resources": [
                        {
                            "resource_id": 101,
                            "cloud_provider": "OCI",
                            "account_name": "Prod OCI",
                            "resource_name": "oci-vm-01",
                            "resource_type": "Compute Instance",
                            "region_code": "ap-hyderabad-1",
                            "lifecycle_state": "STOPPED",
                            "idle_score": 78,
                            "severity": "HIGH",
                            "factors": ["Stopped or inactive state", "Low CPU utilization"],
                            "estimated_monthly_savings": 245.75,
                        }
                    ],
                },
                "cost_anomalies": {
                    "total_count": 1,
                    "high_severity_count": 1,
                    "items": [
                        {
                            "anomaly_type": "DAILY_SPEND_SPIKE",
                            "severity": "HIGH",
                            "cloud_provider": "OCI",
                            "account_name": "Prod OCI",
                            "service_name": None,
                            "scope_label": "2026-03-23",
                            "currency_code": "USD",
                            "baseline_amount": 1800.0,
                            "current_amount": 3100.0,
                            "change_percent": 72.22,
                            "message": "Latest daily spend is materially above the recent daily baseline.",
                        }
                    ],
                },
                "rightsizing_recommendations": {
                    "total_count": 1,
                    "estimated_monthly_savings": 245.75,
                    "items": [
                        {
                            "resource_id": 101,
                            "cloud_provider": "OCI",
                            "account_name": "Prod OCI",
                            "resource_name": "oci-vm-01",
                            "resource_type": "Compute Instance",
                            "current_shape": "VM.Standard3.Flex",
                            "recommended_shape": "Move down one shape tier or schedule non-prod shutdown",
                            "recommendation_type": "OVERSIZED_COMPUTE",
                            "confidence": "HIGH",
                            "estimated_monthly_savings": 245.75,
                            "rationale": "Stopped or inactive state; Low CPU utilization",
                        }
                    ],
                },
                "commitment_planning": {
                    "candidate_count": 1,
                    "estimated_monthly_savings": 925.0,
                    "items": [
                        {
                            "cloud_provider": "OCI",
                            "account_name": "Prod OCI",
                            "plan_type": "OCI Commitments",
                            "service_scope": "Compute",
                            "confidence": "HIGH",
                            "current_monthly_cost": 62045.2592,
                            "recommended_commitment_base": 5200.0,
                            "estimated_monthly_savings": 925.0,
                            "recommendation": "Commit approximately 5200.00 USD of steady compute spend into oci commitments.",
                        }
                    ],
                },
            },
        }


@pytest.mark.asyncio
async def test_dashboard_endpoint_returns_metrics() -> None:
    async def override_current_user() -> User:
        return make_user()

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[DashboardService] = DummyDashboardService
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/api/v1/dashboard?month_start=2026-03-01")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_cost"][0]["total_cost"] == 62045.2592
    assert payload["cost_by_provider"][1]["cloud_provider"] == "OCI"
    assert len(payload["cost_trend"]) == 2
    assert payload["resource_summary"][0]["resource_count"] == 1
    assert payload["operations_summary"]["stale_accounts"] == 1
    assert payload["governance_summary"]["idle_resource_count"] == 8
    assert payload["account_health"][0]["freshness_status"] == "HEALTHY"
    assert payload["executive_insights"]["budget_vs_actual"]["has_budget"] is True
    assert payload["optimization_insights"]["idle_resource_scoring"]["high_risk_count"] == 2
    assert payload["executive_insights"]["top_costly_accounts"][0]["account_name"] == "Prod OCI"
