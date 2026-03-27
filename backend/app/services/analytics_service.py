import json
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.services.normalization_service import NormalizationService


class AnalyticsService:
    REQUIRED_GOVERNANCE_TAGS = [
        ("owner_tag", "Owner"),
        ("environment_tag", "Environment"),
        ("application_tag", "Application"),
        ("cost_center_tag", "Cost Center"),
        ("business_unit_tag", "Business Unit"),
    ]
    RESOURCE_CATEGORY_DEFINITIONS = [
        ("compute", "Compute Instances", "VMs, EC2, Compute Engine"),
        ("storage", "Storage", "S3, Blob, Buckets"),
        ("database", "Databases", "RDS, Cloud SQL, OCI DB, SQL"),
        ("kubernetes", "Kubernetes", "EKS, AKS, GKE, OKE clusters"),
        ("network", "Network", "VPC, VCN, LB, subnets"),
    ]
    IDLE_CATEGORY_DEFINITIONS = [
        ("compute", "Compute", "Stopped or deallocated VMs"),
        ("storage", "Storage", "Inactive buckets or accounts"),
        ("database", "Databases", "Stopped database services"),
        ("kubernetes", "Kubernetes", "Inactive clusters or nodes"),
        ("network", "Network", "Dormant network services"),
    ]
    PUBLIC_EXPOSURE_DEFINITIONS = [
        ("compute", "Compute"),
        ("storage", "Storage"),
        ("database", "Databases"),
        ("kubernetes", "Kubernetes"),
        ("network", "Network"),
    ]
    PROVIDER_ORDER = ["AWS", "AZURE", "GCP", "OCI"]
    CREDENTIAL_EXPIRY_KEYS = [
        "expires_on",
        "expiry",
        "expiration",
        "expiry_date",
        "expiration_date",
        "client_secret_expires_on",
        "secret_expires_on",
        "certificate_expires_on",
        "token_expires_on",
    ]
    IDLE_FACTOR_LABELS = {
        "stopped_state": "Stopped or inactive state",
        "low_cpu": "Low CPU utilization",
        "low_network": "Low network throughput",
        "low_disk_iops": "Low disk IOPS",
        "unattached_storage": "Unattached storage",
        "old_snapshot": "Old snapshot or backup",
        "unused_load_balancer": "Unused load balancer",
    }
    COMMITMENT_PLAN_TYPES = {
        "AWS": "Savings Plans / Reserved Instances",
        "AZURE": "Reservations",
        "GCP": "Committed Use Discounts",
        "OCI": "OCI Commitments",
    }

    def build_linked_accounts(self, account_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [
            {
                "cloud_account_id": row["cloud_account_id"],
                "cloud_provider": row["cloud_provider"],
                "account_name": row["account_name"],
                "latest_discovery_ui_status": row.get("latest_discovery_ui_status"),
                "latest_discovery_progress": row.get("latest_discovery_progress"),
                "last_successful_sync_at": self.format_datetime(row.get("last_successful_sync_at")),
            }
            for row in account_rows
        ]

    def build_operations_summary(
        self,
        account_rows: List[Dict[str, Any]],
        resource_rows: List[Dict[str, Any]],
        cost_rows: List[Dict[str, Any]],
    ) -> Dict[str, int]:
        stale_threshold = datetime.utcnow() - timedelta(days=7)
        resource_account_ids = {row["cloud_account_id"] for row in resource_rows}
        cost_account_ids = {row["cloud_account_id"] for row in cost_rows}

        return {
            "total_accounts": len(account_rows),
            "active_accounts": sum(1 for row in account_rows if row["status"] == "ACTIVE"),
            "accounts_with_errors": sum(1 for row in account_rows if row["status"] == "ERROR"),
            "stale_accounts": sum(1 for row in account_rows if row["updated_at"] < stale_threshold),
            "accounts_without_resources": sum(
                1 for row in account_rows if row["cloud_account_id"] not in resource_account_ids
            ),
            "accounts_without_cost_data": sum(
                1 for row in account_rows if row["cloud_account_id"] not in cost_account_ids
            ),
        }

    def build_governance_summary(self, resource_rows: List[Dict[str, Any]]) -> Dict[str, int]:
        idle_resource_count = 0
        public_exposure_count = 0
        untagged_resource_count = 0
        running_compute_count = 0
        stopped_compute_count = 0

        for row in resource_rows:
            lifecycle_state = row["lifecycle_state"]
            if self.is_idle_resource(row):
                idle_resource_count += 1

            if self.identify_public_exposure(row) is not None:
                public_exposure_count += 1

            if self.is_untagged_resource(row.get("tags_json"), row):
                untagged_resource_count += 1

            if self.classify_resource(row) == "compute":
                normalized_state = lifecycle_state.strip().upper()
                if normalized_state == "RUNNING":
                    running_compute_count += 1
                if normalized_state in {"STOPPED", "DEALLOCATED", "TERMINATED", "STOPPING", "SHUTDOWN"}:
                    stopped_compute_count += 1

        return {
            "idle_resource_count": idle_resource_count,
            "public_exposure_count": public_exposure_count,
            "untagged_resource_count": untagged_resource_count,
            "running_compute_count": running_compute_count,
            "stopped_compute_count": stopped_compute_count,
        }

    def build_account_health(
        self,
        account_rows: List[Dict[str, Any]],
        resource_rows: List[Dict[str, Any]],
        cost_rows: List[Dict[str, Any]],
        month_start: date,
    ) -> List[Dict[str, Any]]:
        resources_by_account: Dict[int, List[Dict[str, Any]]] = {}
        for row in resource_rows:
            resources_by_account.setdefault(row["cloud_account_id"], []).append(row)

        cost_by_account = {row["cloud_account_id"]: row["last_cost_usage_date"] for row in cost_rows}
        today = date.today()
        current_month_start = month_start.replace(day=1)

        items: List[Dict[str, Any]] = []
        for account in account_rows:
            account_resources = resources_by_account.get(account["cloud_account_id"], [])
            last_resource_refresh_at = max((row["updated_at"] for row in account_resources), default=None)
            last_cost_usage_date = cost_by_account.get(account["cloud_account_id"])
            idle_resource_count = sum(1 for row in account_resources if self.is_idle_resource(row))
            public_exposure_count = sum(
                1 for row in account_resources if self.identify_public_exposure(row) is not None
            )

            freshness_status = "HEALTHY"
            if account["status"] == "ERROR":
                freshness_status = "ERROR"
            elif last_resource_refresh_at is None:
                freshness_status = "NO_DISCOVERY"
            elif last_resource_refresh_at < datetime.utcnow() - timedelta(days=7):
                freshness_status = "STALE"
            elif current_month_start <= today and last_cost_usage_date is None:
                freshness_status = "COST_PENDING"

            items.append(
                {
                    "cloud_account_id": account["cloud_account_id"],
                    "cloud_provider": account["cloud_provider"],
                    "account_name": account["account_name"],
                    "status": account["status"],
                    "region_code": account["region_code"],
                    "last_account_update_at": self.format_datetime(account["updated_at"]),
                    "last_resource_refresh_at": self.format_datetime(last_resource_refresh_at),
                    "last_cost_usage_date": last_cost_usage_date.isoformat() if last_cost_usage_date else None,
                    "resource_count": len(account_resources),
                    "idle_resource_count": idle_resource_count,
                    "public_exposure_count": public_exposure_count,
                    "freshness_status": freshness_status,
                    "latest_discovery_ui_status": account.get("latest_discovery_ui_status"),
                    "latest_discovery_progress": account.get("latest_discovery_progress"),
                    "last_successful_sync_at": self.format_datetime(account.get("last_successful_sync_at")),
                    "last_discovery_run_status": account.get("last_discovery_run_status"),
                }
            )

        return sorted(
            items,
            key=lambda item: (
                self.freshness_rank(item["freshness_status"]),
                item["cloud_provider"],
                item["account_name"].lower(),
            ),
        )

    def build_service_cost_by_account(
        self,
        account_rows: List[Dict[str, Any]],
        service_cost_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        rows_by_account: Dict[int, List[Dict[str, Any]]] = {}
        for row in service_cost_rows:
            rows_by_account.setdefault(row["cloud_account_id"], []).append(row)

        items: List[Dict[str, Any]] = []
        for account in account_rows:
            account_rows_for_cost = rows_by_account.get(account["cloud_account_id"], [])
            aggregated: Dict[str, Dict[str, Any]] = {}

            for row in account_rows_for_cost:
                service_label = self.resolve_cost_service_label(row)
                if service_label in aggregated:
                    aggregated[service_label]["total_cost"] += row["total_cost"]
                else:
                    aggregated[service_label] = {
                        "service_label": service_label,
                        "canonical_service_category": row.get("canonical_service_category"),
                        "currency_code": row["currency_code"],
                        "total_cost": row["total_cost"],
                    }

            services = sorted(
                aggregated.values(),
                key=lambda value: value["total_cost"],
                reverse=True,
            )[:4]

            items.append(
                {
                    "cloud_account_id": account["cloud_account_id"],
                    "account_name": account["account_name"],
                    "cloud_provider": account["cloud_provider"],
                    "services": services,
                }
            )

        return sorted(
            items,
            key=lambda item: (
                self.PROVIDER_ORDER.index(item["cloud_provider"])
                if item["cloud_provider"] in self.PROVIDER_ORDER
                else len(self.PROVIDER_ORDER),
                item["account_name"].lower(),
            ),
        )

    def build_inventory_analytics(
        self,
        account_rows: List[Dict[str, Any]],
        resource_rows: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        provider_counts = {provider: 0 for provider in self.PROVIDER_ORDER}
        category_counts = self._initialize_category_counts()
        idle_counts = self._initialize_category_counts()
        public_counts = self._initialize_category_counts()
        idle_groups: Dict[str, List[Dict[str, Any]]] = {}
        public_items: List[Dict[str, Any]] = []

        for row in resource_rows:
            provider = row["cloud_provider"]
            if provider not in provider_counts:
                provider_counts[provider] = 0
            provider_counts[provider] += 1

            category = self.classify_resource(row)
            if category is not None:
                category_counts[category] += 1

            if self.is_idle_resource(row):
                detail = self._build_idle_resource_item(row)
                idle_groups.setdefault(detail["resource_type"], []).append(detail)
                if category is not None:
                    idle_counts[category] += 1

            exposure = self.identify_public_exposure(row)
            if exposure is not None:
                public_item = self._build_public_exposure_item(row, exposure)
                public_items.append(public_item)
                if category is not None:
                    public_counts[category] += 1

        idle_groups_payload = [
            {
                "resource_type": resource_type,
                "count": len(items),
                "items": sorted(
                    items,
                    key=lambda item: (
                        self.PROVIDER_ORDER.index(item["provider"])
                        if item["provider"] in self.PROVIDER_ORDER
                        else len(self.PROVIDER_ORDER),
                        item["service_name"].lower(),
                        item["resource_name"].lower(),
                    ),
                ),
            }
            for resource_type, items in idle_groups.items()
        ]
        idle_groups_payload.sort(key=lambda item: (-item["count"], item["resource_type"].lower()))

        public_items.sort(
            key=lambda item: (
                0 if item["severity"] == "high" else 1,
                self.PROVIDER_ORDER.index(item["provider"])
                if item["provider"] in self.PROVIDER_ORDER
                else len(self.PROVIDER_ORDER),
                item["resource_name"].lower(),
            )
        )

        return {
            "category_cards": [
                {"key": key, "label": label, "count": category_counts[key], "subtitle": subtitle}
                for key, label, subtitle in self.RESOURCE_CATEGORY_DEFINITIONS
            ],
            "provider_inventory": [
                {"cloud_provider": provider, "resource_count": provider_counts.get(provider, 0)}
                for provider in self.PROVIDER_ORDER
            ],
            "idle_resources": {
                "total_count": sum(idle_counts.values()),
                "by_category": [
                    {"key": key, "label": label, "count": idle_counts[key], "subtitle": subtitle}
                    for key, label, subtitle in self.IDLE_CATEGORY_DEFINITIONS
                ],
                "groups": idle_groups_payload,
            },
            "public_exposure": {
                "total_count": len(public_items),
                "by_category": [
                    {"key": key, "label": label, "count": public_counts[key]}
                    for key, label in self.PUBLIC_EXPOSURE_DEFINITIONS
                ],
                "items": public_items,
            },
            "linked_account_count": len(account_rows),
        }

    def build_executive_insights(
        self,
        total_cost_rows: List[Dict[str, Any]],
        budget_rows: List[Dict[str, Any]],
        top_account_rows: List[Dict[str, Any]],
        top_service_rows: List[Dict[str, Any]],
        alert_rows: List[Dict[str, Any]],
        recommendation_rows: List[Dict[str, Any]],
        live_anomaly_rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        anomaly_alerts = alert_rows[:10]
        if not anomaly_alerts and live_anomaly_rows:
            anomaly_alerts = self._build_alert_rows_from_anomalies(live_anomaly_rows)[:10]
        return {
            "budget_vs_actual": self._build_budget_vs_actual(total_cost_rows, budget_rows),
            "top_costly_accounts": top_account_rows[:10],
            "top_costly_services": [
                {
                    "service_label": self.resolve_cost_service_label(row),
                    "currency_code": row["currency_code"],
                    "total_cost": row["total_cost"],
                    "canonical_service_category": row.get("canonical_service_category"),
                }
                for row in top_service_rows[:10]
            ],
            "anomaly_alerts": anomaly_alerts,
            "savings_pipeline": self._build_savings_pipeline(recommendation_rows),
        }

    def build_operations_insights(
        self,
        resource_rows: List[Dict[str, Any]],
        account_health_rows: List[Dict[str, Any]],
        account_security_rows: List[Dict[str, Any]],
        alert_rows: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        return {
            "orphaned_resources": self._build_orphaned_resources(resource_rows),
            "expiring_credentials": self._build_expiring_credentials(account_security_rows),
            "failed_discoveries": self._build_failed_discoveries(account_health_rows, alert_rows),
            "stale_accounts": [
                row for row in account_health_rows
                if row["freshness_status"] in {"STALE", "NO_DISCOVERY", "COST_PENDING"}
            ][:10],
        }

    def build_governance_insights(
        self,
        resource_rows: List[Dict[str, Any]],
        account_rows: List[Dict[str, Any]],
        account_security_rows: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        exposed_assets = [
            self._build_public_exposure_item(row, exposure)
            for row in resource_rows
            for exposure in [self.identify_public_exposure(row)]
            if exposure is not None
        ][:10]

        untagged_resources = [
            self._build_resource_gap_item(row, "Missing tag coverage")
            for row in resource_rows
            if self.is_untagged_resource(row.get("tags_json"), row)
        ][:10]

        owner_cost_center_gaps = [
            self._build_resource_gap_item(
                row,
                self._build_owner_cost_center_gap_reason(row),
            )
            for row in resource_rows
            if not row.get("owner_tag") or not row.get("cost_center_tag")
        ][:10]

        return {
            "publicly_exposed_assets": exposed_assets,
            "untagged_resources": untagged_resources,
            "noncompliant_regions": self._build_noncompliant_regions(account_rows, resource_rows)[:10],
            "resources_without_owner_cost_center": owner_cost_center_gaps,
            "risky_identity_patterns": self._build_risky_identity_patterns(account_security_rows)[:10],
            "tag_governance": self._build_tag_governance(resource_rows),
        }

    def build_optimization_insights(
        self,
        resource_rows: List[Dict[str, Any]],
        daily_cost_rows: List[Dict[str, Any]],
        monthly_account_cost_rows: List[Dict[str, Any]],
        service_comparison_rows: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        account_category_cost_index = self._build_account_category_cost_index(service_comparison_rows)
        idle_candidates = self._build_idle_scored_resources(resource_rows, account_category_cost_index)
        cost_anomalies = self.build_cost_anomalies(
            daily_cost_rows,
            monthly_account_cost_rows,
            service_comparison_rows,
        )
        rightsizing_items = self._build_rightsizing_recommendations(
            idle_candidates,
            account_category_cost_index,
            service_comparison_rows,
        )
        commitment_items = self._build_commitment_planning(
            monthly_account_cost_rows,
            service_comparison_rows,
        )

        return {
            "idle_resource_scoring": self._build_idle_scoring_payload(idle_candidates),
            "cost_anomalies": {
                "total_count": len(cost_anomalies),
                "high_severity_count": sum(1 for item in cost_anomalies if item["severity"] == "HIGH"),
                "items": cost_anomalies[:10],
            },
            "rightsizing_recommendations": {
                "total_count": len(rightsizing_items),
                "estimated_monthly_savings": round(
                    sum(item["estimated_monthly_savings"] for item in rightsizing_items),
                    2,
                ),
                "items": rightsizing_items[:10],
            },
            "commitment_planning": {
                "candidate_count": len(commitment_items),
                "estimated_monthly_savings": round(
                    sum(item["estimated_monthly_savings"] for item in commitment_items),
                    2,
                ),
                "items": commitment_items[:10],
            },
        }

    def build_cost_anomalies(
        self,
        daily_cost_rows: List[Dict[str, Any]],
        monthly_account_cost_rows: List[Dict[str, Any]],
        service_comparison_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        return self._build_cost_anomalies(
            daily_cost_rows,
            monthly_account_cost_rows,
            service_comparison_rows,
        )

    def classify_resource(self, resource: Dict[str, Any]) -> Optional[str]:
        canonical_category = (resource.get("canonical_resource_category") or "").strip().upper()
        if canonical_category == "COMPUTE":
            return "compute"
        if canonical_category == "STORAGE":
            return "storage"
        if canonical_category == "DATABASE":
            return "database"
        if canonical_category == "KUBERNETES":
            return "kubernetes"
        if canonical_category == "NETWORK":
            return "network"

        haystack = " ".join(
            [
                resource.get("resource_type") or "",
                resource.get("service_name") or "",
                resource.get("resource_name") or "",
            ]
        ).lower()

        if self.matches_any(haystack, ["kubernetes", "eks", "aks", "gke", "oke", "cluster"]):
            return "kubernetes"
        if self.matches_any(
            haystack,
            [
                "database",
                "dbcs",
                "exadata",
                "exacs",
                "exacc",
                "postgres",
                "postgresql",
                "mysql",
                "mssql",
                "sql server",
                "sqlserver",
                "cloud sql",
                "rds",
                "autonomous",
                "oci db",
            ],
        ):
            return "database"
        if self.matches_any(haystack, ["storage bucket", "storage account", "s3", "blob", "bucket", "object storage"]):
            return "storage"
        if self.matches_any(
            haystack,
            [
                "vpc",
                "vcn",
                "load balancer",
                "loadbalancer",
                "subnet",
                "gateway",
                "network",
                "bastion",
                "public ip",
                "api gateway",
                "internet gateway",
                "nat gateway",
            ],
        ):
            return "network"
        if self.matches_any(haystack, ["compute instance", "ec2", "vm", "virtual machine", "compute engine", "instance"]):
            return "compute"
        return None

    def is_idle_resource(self, resource_or_state: Any) -> bool:
        if isinstance(resource_or_state, dict):
            return self._is_idle_resource_record(resource_or_state)
        return self._is_idle_state(str(resource_or_state))

    @staticmethod
    def _is_idle_state(lifecycle_state: str) -> bool:
        return lifecycle_state.strip().upper() in {
            "STOPPED",
            "STOPPING",
            "DEALLOCATED",
            "SHUTDOWN",
            "INACTIVE",
            "UNATTACHED",
            "DETACHED",
        }

    def _is_idle_resource_record(self, row: Dict[str, Any]) -> bool:
        metadata = self._load_resource_metadata(row)
        category = self.classify_resource(row)
        lifecycle_state = (row.get("lifecycle_state") or "").strip().upper()

        if category == "compute":
            return lifecycle_state in {"STOPPED", "STOPPING", "DEALLOCATED", "SHUTDOWN", "INACTIVE"}

        if category == "database":
            return lifecycle_state in {"STOPPED", "STOPPING", "DEALLOCATED", "SHUTDOWN", "INACTIVE"}

        if category == "storage":
            return (
                self._is_unattached_storage_resource(row, metadata)
                or lifecycle_state in {"STOPPED", "INACTIVE", "DETACHED", "UNATTACHED"}
            )

        if category == "network":
            return (
                self._is_unused_load_balancer(row, metadata)
                or self._is_unattached_public_ip_resource(row, metadata)
                or lifecycle_state in {"STOPPED", "INACTIVE"}
            )

        if category == "kubernetes":
            node_count = self._extract_numeric_metric(metadata, ["node_count", "worker_count", "agent_pool_count"])
            if node_count is not None and node_count == 0:
                return True
            return lifecycle_state in {"STOPPED", "INACTIVE"}

        return self._is_idle_state(lifecycle_state)

    def identify_public_exposure(self, resource: Dict[str, Any]) -> Optional[Dict[str, str]]:
        metadata_signals = self._extract_resource_metadata_signals(resource)

        if resource.get("canonical_exposure_category") == "PUBLIC":
            return {
                "reason": "Canonical normalization marked this resource as publicly exposed",
                "severity": "high",
            }
        public_ip = resource.get("public_ip_address") or self._first_string(metadata_signals.get("public_ip_addresses"))
        if public_ip:
            return {
                "reason": "Explicit public IP detected ({})".format(public_ip),
                "severity": "high",
            }
        network_exposure_level = resource.get("network_exposure_level") or metadata_signals.get("network_exposure_level")
        if network_exposure_level == "PUBLIC":
            return {
                "reason": "Structured network exposure metadata marks this resource as public",
                "severity": "high",
            }
        load_balancer_visibility = resource.get("load_balancer_visibility") or metadata_signals.get("load_balancer_visibility")
        if load_balancer_visibility == "PUBLIC":
            return {
                "reason": "Load balancer visibility is marked as public",
                "severity": "high",
            }
        bucket_public_access = resource.get("bucket_public_access") or metadata_signals.get("bucket_public_access")
        if bucket_public_access == "PUBLIC":
            return {
                "reason": "Bucket public access flag is explicitly public",
                "severity": "high",
            }
        db_endpoint_exposure = resource.get("db_endpoint_exposure") or metadata_signals.get("db_endpoint_exposure")
        if db_endpoint_exposure == "PUBLIC":
            return {
                "reason": "Database endpoint exposure is explicitly public",
                "severity": "high",
            }

        haystack = " ".join(
            [
                resource.get("resource_type") or "",
                resource.get("service_name") or "",
                resource.get("resource_name") or "",
                resource.get("tags_json") or "",
                resource.get("resource_metadata_json") or "",
            ]
        ).lower()

        if self.matches_any(
            haystack,
            [
                "internet gateway",
                "public gateway",
                "public ip",
                "publicip",
                "internet-facing",
                "internet facing",
                "load balancer",
                "loadbalancer",
                "application gateway",
                "api gateway",
                "public subnet",
            ],
        ):
            return {
                "reason": "Network edge or ingress pattern detected",
                "severity": "high",
            }
        if self.matches_any(haystack, ["bastion", "jump host", "jumphost", "firewall", "opnsense", "reverse proxy", "proxy"]):
            return {
                "reason": "Access host or ingress appliance pattern detected",
                "severity": "high",
            }
        if self.classify_resource(resource) == "storage" and self.matches_any(haystack, ["public", "website", "static site", "cdn"]):
            return {
                "reason": "Storage naming or tag pattern suggests public access",
                "severity": "medium",
            }
        if (
            self.classify_resource(resource) == "compute"
            and (resource.get("lifecycle_state") or "").strip().upper() == "RUNNING"
            and self.matches_any(haystack, ["web", "www", "nginx", "apache", "frontend", "dmz"])
        ):
            return {
                "reason": "Running compute naming pattern suggests internet-facing workload",
                "severity": "medium",
            }
        if self.matches_any(haystack, ['"public"', "public_access", "publicaccess", "internet"]):
            return {
                "reason": "Tag or metadata contains public access indicator",
                "severity": "medium",
            }
        return None

    @staticmethod
    def _first_string(values: Any) -> Optional[str]:
        if isinstance(values, list):
            return values[0] if values else None
        if values is None:
            return None
        cleaned = str(values).strip()
        return cleaned or None

    @staticmethod
    def _parse_json(value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, (dict, list)):
            return value
        text = str(value).strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except (TypeError, ValueError):
            return value

    def _extract_resource_metadata_signals(self, resource: Dict[str, Any]) -> Dict[str, Any]:
        metadata = self._parse_json(resource.get("resource_metadata_json"))
        if not isinstance(metadata, dict):
            metadata = {}

        if resource.get("public_ip_address"):
            metadata.setdefault("public_ip_addresses", [resource["public_ip_address"]])
        if resource.get("private_ip_address"):
            metadata.setdefault("private_ip_addresses", [resource["private_ip_address"]])
        for key in [
            "subnet_identifier",
            "subnet_type",
            "network_exposure_level",
            "load_balancer_visibility",
            "bucket_public_access",
            "db_endpoint_exposure",
        ]:
            if resource.get(key) and not metadata.get(key):
                metadata[key] = resource[key]

        return NormalizationService.extract_resource_metadata_signals(metadata)

    @staticmethod
    def is_untagged_resource(tags_json: Optional[str], row: Optional[Dict[str, Any]] = None) -> bool:
        if row is not None:
            normalized_tags = [
                row.get("owner_tag"),
                row.get("environment_tag"),
                row.get("cost_center_tag"),
                row.get("application_tag"),
                row.get("business_unit_tag"),
            ]
            if any(value for value in normalized_tags):
                return False
        if not tags_json:
            return True
        try:
            payload = json.loads(tags_json)
        except json.JSONDecodeError:
            return False

        if not isinstance(payload, dict):
            return False

        values = [payload.get("freeform"), payload.get("defined"), payload.get("system")]
        return all(not value for value in values)

    @staticmethod
    def format_datetime(value: Optional[datetime]) -> Optional[str]:
        if value is None:
            return None
        return value.isoformat()

    @staticmethod
    def freshness_rank(status: str) -> int:
        ranking = {
            "ERROR": 0,
            "STALE": 1,
            "NO_DISCOVERY": 2,
            "COST_PENDING": 3,
            "HEALTHY": 4,
        }
        return ranking.get(status, 99)

    @staticmethod
    def matches_any(value: str, terms: List[str]) -> bool:
        return any(term in value for term in terms)

    @staticmethod
    def _initialize_category_counts() -> Dict[str, int]:
        return {
            "compute": 0,
            "storage": 0,
            "database": 0,
            "kubernetes": 0,
            "network": 0,
        }

    @staticmethod
    def _build_idle_resource_item(resource: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "resource_id": resource["resource_id"],
            "resource_name": resource["resource_name"],
            "resource_type": resource["resource_type"],
            "service_name": resource["service_name"],
            "provider": resource["cloud_provider"],
            "account_name": resource["account_name"],
            "region_code": resource.get("region_code") or "Unknown",
            "lifecycle_state": resource["lifecycle_state"],
        }

    @staticmethod
    def _build_public_exposure_item(resource: Dict[str, Any], exposure: Dict[str, str]) -> Dict[str, Any]:
        return {
            "resource_id": resource["resource_id"],
            "resource_name": resource["resource_name"],
            "resource_type": resource["resource_type"],
            "provider": resource["cloud_provider"],
            "account_name": resource["account_name"],
            "region_code": resource.get("region_code") or "Unknown",
            "lifecycle_state": resource["lifecycle_state"],
            "exposure_reason": exposure["reason"],
            "severity": exposure["severity"],
        }

    def resolve_cost_service_label(self, row: Dict[str, Any]) -> str:
        canonical_category = (row.get("canonical_service_category") or "").strip().upper()
        if canonical_category:
            return self._format_canonical_cost_category(canonical_category)
        return row.get("service_name") or "Unknown Service"

    def _build_budget_vs_actual(
        self,
        total_cost_rows: List[Dict[str, Any]],
        budget_rows: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        actual_total = sum(float(row.get("total_cost") or 0) for row in total_cost_rows)
        currency_code = total_cost_rows[0]["currency_code"] if total_cost_rows else "USD"
        configured_budget = sum(float(row.get("threshold_value") or 0) for row in budget_rows)
        tracked_actual = sum(float(row.get("current_value") or 0) for row in budget_rows)
        actual_value = tracked_actual if tracked_actual > 0 else actual_total
        variance = actual_value - configured_budget if configured_budget > 0 else actual_value
        percent_used = round((actual_value / configured_budget) * 100, 2) if configured_budget > 0 else None

        return {
            "currency_code": currency_code,
            "configured_budget": configured_budget,
            "actual_cost": actual_value,
            "variance_amount": variance,
            "percent_used": percent_used,
            "budget_alert_count": len(budget_rows),
            "has_budget": configured_budget > 0,
        }

    def _build_savings_pipeline(self, recommendation_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        savings_rows = [
            row for row in recommendation_rows
            if self._is_savings_pipeline_recommendation(row)
        ]
        summary = {
            "open_count": 0,
            "accepted_count": 0,
            "implemented_count": 0,
            "dismissed_count": 0,
            "estimated_monthly_savings": 0.0,
        }
        for row in savings_rows:
            status = (row.get("status") or "OPEN").upper()
            if status == "OPEN":
                summary["open_count"] += 1
            elif status == "ACCEPTED":
                summary["accepted_count"] += 1
            elif status == "IMPLEMENTED":
                summary["implemented_count"] += 1
            elif status == "DISMISSED":
                summary["dismissed_count"] += 1

            if status in {"OPEN", "ACCEPTED"}:
                summary["estimated_monthly_savings"] += float(row.get("estimated_monthly_savings") or 0)

        top_items = sorted(
            savings_rows,
            key=lambda row: float(row.get("estimated_monthly_savings") or 0),
            reverse=True,
        )

        return {
            **summary,
            "top_recommendations": top_items,
        }

    def _build_orphaned_resources(self, resource_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for row in resource_rows:
            orphan_type = self._detect_orphaned_resource_type(row)
            if orphan_type is None:
                continue
            items.append(
                {
                    "resource_id": row["resource_id"],
                    "resource_name": row["resource_name"],
                    "resource_type": row["resource_type"],
                    "orphan_type": orphan_type,
                    "provider": row["cloud_provider"],
                    "account_name": row["account_name"],
                    "region_code": row.get("region_code") or "Unknown",
                    "lifecycle_state": row["lifecycle_state"],
                }
            )
        return items[:10]

    def _build_expiring_credentials(self, account_security_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        warning_days = max(1, settings.credential_expiry_warning_days)
        warning_threshold = datetime.utcnow() + timedelta(days=warning_days)
        items: List[Dict[str, Any]] = []
        for row in account_security_rows:
            credentials = row.get("decrypted_credentials") or {}
            if not isinstance(credentials, dict):
                continue
            expiry = self._extract_credential_expiry(credentials)
            if expiry is None:
                continue
            if expiry <= warning_threshold:
                items.append(
                    {
                        "cloud_account_id": row["cloud_account_id"],
                        "cloud_provider": row["cloud_provider"],
                        "account_name": row["account_name"],
                        "expiry_at": expiry.isoformat(),
                        "days_remaining": max(0, (expiry - datetime.utcnow()).days),
                        "credential_reference": row.get("credentials_ref"),
                    }
                )
        items.sort(key=lambda row: row["days_remaining"])
        return items[:10]

    def _build_failed_discoveries(
        self,
        account_health_rows: List[Dict[str, Any]],
        alert_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        alert_lookup: Dict[int, Dict[str, Any]] = {}
        for alert in alert_rows:
            cloud_account_id = alert.get("cloud_account_id")
            if cloud_account_id is not None and cloud_account_id not in alert_lookup:
                alert_lookup[cloud_account_id] = alert

        items: List[Dict[str, Any]] = []
        for row in account_health_rows:
            if row["freshness_status"] != "ERROR":
                continue
            alert = alert_lookup.get(row["cloud_account_id"])
            items.append(
                {
                    "cloud_account_id": row["cloud_account_id"],
                    "cloud_provider": row["cloud_provider"],
                    "account_name": row["account_name"],
                    "freshness_status": row["freshness_status"],
                    "last_resource_refresh_at": row.get("last_resource_refresh_at"),
                    "alert_message": alert.get("alert_message") if alert else "Discovery status marked as error",
                    "severity": alert.get("severity") if alert else "HIGH",
                }
            )
        return items[:10]

    def _build_noncompliant_regions(
        self,
        account_rows: List[Dict[str, Any]],
        resource_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        account_by_id = {row["cloud_account_id"]: row for row in account_rows}
        items: List[Dict[str, Any]] = []
        for row in resource_rows:
            provider = row["cloud_provider"]
            region_code = (row.get("region_code") or "").strip()
            allowed_regions = settings.compliance_allowed_regions.get(provider, [])
            is_noncompliant = False
            reason = ""
            if allowed_regions:
                is_noncompliant = region_code not in allowed_regions
                if is_noncompliant:
                    reason = "Region is outside the configured compliance allowlist"
            else:
                is_noncompliant = region_code.lower() in {"global", "unknown", ""}
                if is_noncompliant:
                    reason = "Region is global or unknown and should be reviewed"

            if not is_noncompliant:
                continue

            account = account_by_id.get(row["cloud_account_id"], {})
            items.append(
                {
                    "resource_id": row["resource_id"],
                    "resource_name": row["resource_name"],
                    "resource_type": row["resource_type"],
                    "cloud_provider": provider,
                    "account_name": account.get("account_name", row.get("account_name")),
                    "region_code": region_code or "Unknown",
                    "reason": reason,
                }
            )
        return items

    def _build_risky_identity_patterns(self, account_security_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for row in account_security_rows:
            credentials = row.get("decrypted_credentials") or {}
            if not isinstance(credentials, dict):
                continue

            provider = row["cloud_provider"]
            risk_items = self._detect_identity_risks(provider, row, credentials)
            items.extend(risk_items)

        return items

    @staticmethod
    def _build_resource_gap_item(row: Dict[str, Any], gap_reason: str) -> Dict[str, Any]:
        return {
            "resource_id": row["resource_id"],
            "resource_name": row["resource_name"],
            "resource_type": row["resource_type"],
            "cloud_provider": row["cloud_provider"],
            "account_name": row["account_name"],
            "region_code": row.get("region_code") or "Unknown",
            "gap_reason": gap_reason,
        }

    @staticmethod
    def _build_owner_cost_center_gap_reason(row: Dict[str, Any]) -> str:
        missing = []
        if not row.get("owner_tag"):
            missing.append("owner")
        if not row.get("cost_center_tag"):
            missing.append("cost center")
        return "Missing {}".format(" and ".join(missing))

    def _build_tag_governance(self, resource_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        total_resources = len(resource_rows)
        coverage_by_tag: List[Dict[str, Any]] = []
        fully_tagged_count = 0
        partially_tagged_count = 0
        untagged_count = 0

        for row in resource_rows:
            present_count = sum(1 for field_name, _label in self.REQUIRED_GOVERNANCE_TAGS if row.get(field_name))
            if present_count == 0:
                untagged_count += 1
            elif present_count == len(self.REQUIRED_GOVERNANCE_TAGS):
                fully_tagged_count += 1
            else:
                partially_tagged_count += 1

        for field_name, label in self.REQUIRED_GOVERNANCE_TAGS:
            covered_count = sum(1 for row in resource_rows if row.get(field_name))
            missing_count = max(total_resources - covered_count, 0)
            coverage_percent = round((covered_count / total_resources) * 100, 2) if total_resources > 0 else 0.0
            coverage_by_tag.append(
                {
                    "tag_key": field_name.replace("_tag", ""),
                    "label": label,
                    "covered_count": covered_count,
                    "missing_count": missing_count,
                    "coverage_percent": coverage_percent,
                }
            )

        return {
            "required_tags": [item[0].replace("_tag", "") for item in self.REQUIRED_GOVERNANCE_TAGS],
            "total_resources_evaluated": total_resources,
            "fully_tagged_count": fully_tagged_count,
            "partially_tagged_count": partially_tagged_count,
            "untagged_count": untagged_count,
            "coverage_by_tag": coverage_by_tag,
        }

    def _detect_orphaned_resource_type(self, row: Dict[str, Any]) -> Optional[str]:
        haystack = " ".join(
            [
                row.get("resource_type") or "",
                row.get("service_name") or "",
                row.get("resource_name") or "",
                row.get("resource_identifier") or "",
                row.get("resource_metadata_json") or "",
            ]
        ).lower()
        state = (row.get("lifecycle_state") or "").strip().upper()

        if self.matches_any(haystack, ["disk", "volume", "block storage", "ebs"]) and state in {
            "AVAILABLE",
            "UNATTACHED",
            "DETACHED",
            "INACTIVE",
        }:
            return "Orphaned Disk"
        if self.matches_any(haystack, ["public ip", "elastic ip", "reserved ip", "floating ip"]):
            if not row.get("private_ip_address") and state not in {"RUNNING", "ACTIVE"}:
                return "Orphaned IP"
        if self.matches_any(haystack, ["load balancer", "loadbalancer", "lb", "application gateway"]):
            if state in {"STOPPED", "INACTIVE", "UNKNOWN", "AVAILABLE"}:
                return "Orphaned Load Balancer"
        return None

    def _extract_credential_expiry(self, credentials: Dict[str, Any]) -> Optional[datetime]:
        for key in self.CREDENTIAL_EXPIRY_KEYS:
            if key in credentials:
                parsed = self._parse_possible_datetime(credentials.get(key))
                if parsed is not None:
                    return parsed
        return None

    def _detect_identity_risks(
        self,
        provider: str,
        row: Dict[str, Any],
        credentials: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        if not row.get("credentials_ref"):
            items.append(self._build_identity_risk_item(row, "HIGH", "Credential material stored directly without external reference"))

        if provider == "AWS" and credentials.get("access_key_id") and credentials.get("secret_access_key"):
            items.append(self._build_identity_risk_item(row, "HIGH", "Static AWS access keys are configured"))
        elif provider == "AZURE" and credentials.get("client_secret"):
            items.append(self._build_identity_risk_item(row, "MEDIUM", "Azure service principal uses a client secret"))
        elif provider == "GCP" and credentials.get("private_key"):
            items.append(self._build_identity_risk_item(row, "MEDIUM", "GCP service account private key is stored for access"))
        elif provider == "OCI" and credentials.get("private_key"):
            items.append(self._build_identity_risk_item(row, "MEDIUM", "OCI API signing private key is stored for access"))

        if self._extract_credential_expiry(credentials) is None and provider in {"AZURE", "GCP"}:
            items.append(self._build_identity_risk_item(row, "MEDIUM", "Credential expiry is not tracked in stored metadata"))

        return items

    @staticmethod
    def _build_identity_risk_item(row: Dict[str, Any], severity: str, risk_reason: str) -> Dict[str, Any]:
        return {
            "cloud_account_id": row["cloud_account_id"],
            "cloud_provider": row["cloud_provider"],
            "account_name": row["account_name"],
            "severity": severity,
            "risk_reason": risk_reason,
            "credential_reference": row.get("credentials_ref"),
        }

    @staticmethod
    def _parse_possible_datetime(value: Any) -> Optional[datetime]:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.replace(tzinfo=None) if value.tzinfo else value
        text = str(value).strip()
        if not text:
            return None
        for parser in (
            lambda item: datetime.fromisoformat(item.replace("Z", "+00:00")),
            lambda item: datetime.strptime(item, "%Y-%m-%d"),
            lambda item: datetime.strptime(item, "%Y/%m/%d"),
        ):
            try:
                parsed = parser(text)
                return parsed.replace(tzinfo=None) if parsed.tzinfo else parsed
            except ValueError:
                continue
        return None

    @staticmethod
    def _format_canonical_cost_category(category: str) -> str:
        if category == "AI_ML":
            return "AI / ML"
        if category == "OTHER_SERVICES":
            return "Other Services"
        return " ".join(
            part[:1] + part[1:].lower()
            for part in category.split("_")
            if part
        )

    def _build_idle_scoring_payload(self, idle_candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
        factor_counts = {key: 0 for key in self.IDLE_FACTOR_LABELS}
        for item in idle_candidates:
            for factor in item.get("factor_keys", []):
                if factor in factor_counts:
                    factor_counts[factor] += 1

        factor_summary = [
            {
                "factor_key": key,
                "factor_label": label,
                "count": factor_counts[key],
            }
            for key, label in self.IDLE_FACTOR_LABELS.items()
            if factor_counts[key] > 0
        ]

        return {
            "high_risk_count": sum(1 for item in idle_candidates if item["severity"] == "HIGH"),
            "medium_risk_count": sum(1 for item in idle_candidates if item["severity"] == "MEDIUM"),
            "total_estimated_monthly_savings": round(
                sum(item["estimated_monthly_savings"] for item in idle_candidates),
                2,
            ),
            "factor_summary": factor_summary[:8],
            "resources": [
                {
                    "resource_id": item["resource_id"],
                    "cloud_provider": item["cloud_provider"],
                    "account_name": item["account_name"],
                    "resource_name": item["resource_name"],
                    "resource_type": item["resource_type"],
                    "region_code": item["region_code"],
                    "lifecycle_state": item["lifecycle_state"],
                    "idle_score": item["idle_score"],
                    "severity": item["severity"],
                    "factors": item["factors"],
                    "estimated_monthly_savings": item["estimated_monthly_savings"],
                }
                for item in idle_candidates[:12]
            ],
        }

    def _build_idle_scored_resources(
        self,
        resource_rows: List[Dict[str, Any]],
        account_category_cost_index: Dict[tuple, float],
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for row in resource_rows:
            metadata = self._load_resource_metadata(row)
            category = self.classify_resource(row) or "other"
            score = 0
            factors: List[str] = []

            lifecycle_state = (row.get("lifecycle_state") or "").strip().upper()
            if self.is_idle_resource(row):
                score += 55
                factors.append("stopped_state")

            cpu_value = self._extract_numeric_metric(
                metadata,
                ["cpu_utilization", "cpu_percent", "cpu_avg", "avg_cpu", "utilization.cpu"],
            )
            if cpu_value is not None:
                if cpu_value <= 10:
                    score += 25
                    factors.append("low_cpu")
                elif cpu_value <= 20:
                    score += 15
                    factors.append("low_cpu")

            network_value = self._extract_numeric_metric(
                metadata,
                ["network", "throughput", "bytes_per_second", "mbps", "network_in", "network_out"],
            )
            if network_value is not None:
                if network_value <= 1:
                    score += 20
                    factors.append("low_network")
                elif network_value <= 5:
                    score += 10
                    factors.append("low_network")

            disk_iops_value = self._extract_numeric_metric(
                metadata,
                ["disk_iops", "iops", "read_iops", "write_iops"],
            )
            if disk_iops_value is not None:
                if disk_iops_value <= 5:
                    score += 20
                    factors.append("low_disk_iops")
                elif disk_iops_value <= 20:
                    score += 10
                    factors.append("low_disk_iops")

            if self._is_unattached_storage_resource(row, metadata):
                score += 60
                factors.append("unattached_storage")

            snapshot_age_days = self._extract_numeric_metric(
                metadata,
                ["snapshot_age_days", "backup_age_days", "age_days", "days_old"],
            )
            if self._is_snapshot_resource(row) and snapshot_age_days is not None:
                if snapshot_age_days >= 90:
                    score += 50
                    factors.append("old_snapshot")
                elif snapshot_age_days >= 30:
                    score += 35
                    factors.append("old_snapshot")

            if self._is_unused_load_balancer(row, metadata):
                score += 45
                factors.append("unused_load_balancer")

            normalized_factors = list(dict.fromkeys(factors))
            if score < 35 or not normalized_factors:
                continue

            estimated_savings = self._estimate_idle_resource_savings(
                row,
                category,
                score,
                account_category_cost_index,
            )
            items.append(
                {
                    "resource_id": row["resource_id"],
                    "cloud_account_id": row["cloud_account_id"],
                    "cloud_provider": row["cloud_provider"],
                    "account_name": row["account_name"],
                    "resource_name": row["resource_name"],
                    "resource_type": row["resource_type"],
                    "resource_category": category,
                    "region_code": row.get("region_code") or "Unknown",
                    "lifecycle_state": row["lifecycle_state"],
                    "idle_score": min(score, 100),
                    "severity": "HIGH" if score >= 60 else "MEDIUM",
                    "factors": [self.IDLE_FACTOR_LABELS[factor] for factor in normalized_factors],
                    "factor_keys": normalized_factors,
                    "current_shape": self._extract_shape_name(metadata),
                    "estimated_monthly_savings": estimated_savings,
                }
            )

        items.sort(
            key=lambda item: (
                0 if item["severity"] == "HIGH" else 1,
                -item["idle_score"],
                -item["estimated_monthly_savings"],
                item["resource_name"].lower(),
            )
        )

        return items

    def _build_cost_anomalies(
        self,
        daily_cost_rows: List[Dict[str, Any]],
        monthly_account_cost_rows: List[Dict[str, Any]],
        service_comparison_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        items.extend(self._build_daily_spike_anomalies(daily_cost_rows))
        items.extend(self._build_service_growth_anomalies(service_comparison_rows))
        items.extend(self._build_account_trend_break_anomalies(monthly_account_cost_rows))
        items.sort(
            key=lambda item: (
                0 if item["severity"] == "HIGH" else 1,
                -abs(item["change_percent"]),
                -item["current_amount"],
            )
        )
        return items

    def _build_rightsizing_recommendations(
        self,
        idle_candidates: List[Dict[str, Any]],
        account_category_cost_index: Dict[tuple, float],
        service_comparison_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        current_month = self._latest_month_start(service_comparison_rows, "month_start")
        current_rows = [
            row for row in service_comparison_rows
            if row.get("month_start") == current_month
        ]
        account_service_cost_index = {
            (
                row["cloud_account_id"],
                (row.get("canonical_service_category") or "OTHER_SERVICES").upper(),
            ): float(row.get("total_cost") or 0)
            for row in current_rows
        }

        items: List[Dict[str, Any]] = []
        for item in idle_candidates:
            category = self.classify_resource(item) or "other"
            if category not in {"compute", "database", "storage"}:
                continue

            factor_text = " ".join(item["factors"]).lower()
            current_shape = None
            recommended_shape = "Schedule or clean up resource"
            recommendation_type = "STORAGE_CLEANUP"
            confidence = "MEDIUM"

            if category == "compute":
                recommendation_type = "OVERSIZED_COMPUTE"
                recommended_shape = "Move down one shape tier or schedule non-prod shutdown"
                confidence = "HIGH" if "cpu" in factor_text and "network" in factor_text else "MEDIUM"
            elif category == "database":
                recommendation_type = "UNDERUSED_DATABASE"
                recommended_shape = "Review DB shape class and autoscaling floor"
                confidence = "HIGH" if "cpu" in factor_text or "disk iops" in factor_text else "MEDIUM"
            elif category == "storage":
                recommendation_type = "STORAGE_CLEANUP"
                recommended_shape = "Delete unattached storage or move to lower-cost tier"
                confidence = "HIGH" if "unattached" in factor_text or "snapshot" in factor_text else "MEDIUM"

            estimated_savings = item["estimated_monthly_savings"]
            if estimated_savings <= 0:
                category_key = self._category_to_cost_key(category)
                estimated_savings = round(
                    max(account_category_cost_index.get((item["cloud_account_id"], category_key), 0) * 0.05, 0),
                    2,
                )

            items.append(
                {
                    "resource_id": item["resource_id"],
                    "cloud_account_id": item["cloud_account_id"],
                    "cloud_provider": item["cloud_provider"],
                    "account_name": item["account_name"],
                    "resource_name": item["resource_name"],
                    "resource_type": item["resource_type"],
                    "current_shape": item.get("current_shape") or current_shape,
                    "recommended_shape": recommended_shape,
                    "recommendation_type": recommendation_type,
                    "confidence": confidence,
                    "estimated_monthly_savings": estimated_savings,
                    "rationale": "; ".join(item["factors"]),
                }
            )

        items.sort(
            key=lambda row: (-row["estimated_monthly_savings"], row["resource_name"].lower())
        )
        return items

    def _build_commitment_planning(
        self,
        monthly_account_cost_rows: List[Dict[str, Any]],
        service_comparison_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        current_month = self._latest_month_start(monthly_account_cost_rows, "month_start")
        monthly_history: Dict[int, List[Dict[str, Any]]] = {}
        for row in monthly_account_cost_rows:
            monthly_history.setdefault(row["cloud_account_id"], []).append(row)

        current_service_rows = [
            row for row in service_comparison_rows
            if row.get("month_start") == current_month
        ]
        service_rows_by_account: Dict[int, List[Dict[str, Any]]] = {}
        for row in current_service_rows:
            service_rows_by_account.setdefault(row["cloud_account_id"], []).append(row)

        items: List[Dict[str, Any]] = []
        for cloud_account_id, history in monthly_history.items():
            current_row = next((row for row in history if row["month_start"] == current_month), None)
            if current_row is None:
                continue

            previous_rows = sorted(
                [row for row in history if row["month_start"] != current_month],
                key=lambda row: row["month_start"],
            )[-3:]
            if not previous_rows:
                continue

            baseline = sum(float(row["total_cost"]) for row in previous_rows) / len(previous_rows)
            current_amount = float(current_row["total_cost"])
            if baseline <= 0 or current_amount < 250:
                continue

            stability_ratio = abs(current_amount - baseline) / baseline if baseline else 0
            if stability_ratio > 0.5:
                continue

            account_service_rows = service_rows_by_account.get(cloud_account_id, [])
            eligible_rows = [
                row for row in account_service_rows
                if self._resolve_cost_category_key(row) in {"COMPUTE", "DATABASE", "KUBERNETES"}
            ]
            eligible_cost = sum(float(row["total_cost"]) for row in eligible_rows)
            committed_cost = sum(
                float(row["total_cost"])
                for row in eligible_rows
                if (row.get("canonical_pricing_model") or "").upper() in {"RESERVED", "COMMITTED"}
            )
            if eligible_cost < 200:
                continue

            coverage_gap = max(eligible_cost - committed_cost, 0)
            if coverage_gap < 100:
                continue

            provider = current_row["cloud_provider"]
            plan_type = self.COMMITMENT_PLAN_TYPES.get(provider, "Commitment Plan")
            confidence = "HIGH" if stability_ratio <= 0.15 else "MEDIUM"
            recommended_base = round(min(coverage_gap, eligible_cost * 0.6), 2)
            estimated_savings = round(recommended_base * 0.18, 2)
            service_scope = ", ".join(
                sorted(
                    {
                        self.resolve_cost_service_label(row)
                        for row in eligible_rows[:6]
                        if row.get("service_name") or row.get("canonical_service_category")
                    }
                )
            ) or "Compute and platform baseline"

            items.append(
                {
                    "cloud_account_id": cloud_account_id,
                    "cloud_provider": provider,
                    "account_name": current_row["account_name"],
                    "plan_type": plan_type,
                    "service_scope": service_scope,
                    "confidence": confidence,
                    "current_monthly_cost": round(eligible_cost, 2),
                    "recommended_commitment_base": recommended_base,
                    "estimated_monthly_savings": estimated_savings,
                    "recommendation": (
                        f"Commit approximately {recommended_base:.2f} {current_row['currency_code']} of steady "
                        f"{service_scope.lower()} spend into {plan_type.lower()}."
                    ),
                }
            )

        items.sort(key=lambda row: (-row["estimated_monthly_savings"], row["account_name"].lower()))
        return items

    def _build_daily_spike_anomalies(self, daily_cost_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        grouped: Dict[int, List[Dict[str, Any]]] = {}
        for row in daily_cost_rows:
            grouped.setdefault(row["cloud_account_id"], []).append(row)

        items: List[Dict[str, Any]] = []
        for account_rows in grouped.values():
            daily_totals: Dict[str, Dict[str, Any]] = {}
            for row in account_rows:
                bucket = daily_totals.setdefault(
                    row["usage_date"],
                    {
                        "usage_date": row["usage_date"],
                        "cloud_provider": row["cloud_provider"],
                        "account_name": row["account_name"],
                        "currency_code": row["currency_code"],
                        "total_cost": 0.0,
                    },
                )
                bucket["total_cost"] += float(row.get("total_cost") or 0)

            ordered = sorted(daily_totals.values(), key=lambda row: row["usage_date"])
            if len(ordered) < 4:
                continue

            current = ordered[-1]
            previous_window = ordered[max(0, len(ordered) - 8):-1]
            baseline = sum(row["total_cost"] for row in previous_window) / len(previous_window)
            current_amount = float(current["total_cost"])
            if baseline <= 0 or abs(current_amount - baseline) < 25:
                continue

            change_percent = round(((current_amount - baseline) / baseline) * 100, 2)
            if current_amount >= baseline * 1.5:
                anomaly_type = "DAILY_SPEND_SPIKE"
                message = "Latest daily spend is materially above the recent daily baseline."
            elif current_amount <= baseline * 0.75:
                anomaly_type = "DAILY_SPEND_DROP"
                message = "Latest daily spend is materially below the recent daily baseline."
            else:
                continue
            items.append(
                {
                    "anomaly_type": anomaly_type,
                    "severity": "HIGH" if abs(change_percent) >= 50 else "MEDIUM",
                    "cloud_provider": current["cloud_provider"],
                    "account_name": current["account_name"],
                    "service_name": None,
                    "scope_label": current["usage_date"],
                    "currency_code": current["currency_code"],
                    "baseline_amount": round(baseline, 2),
                    "current_amount": round(current_amount, 2),
                    "change_percent": change_percent,
                    "message": message,
                }
            )
        return items

    def _build_service_growth_anomalies(self, service_comparison_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        current_month = self._latest_month_start(service_comparison_rows, "month_start")
        previous_month = self._previous_month_start(current_month)
        grouped: Dict[tuple, Dict[str, Dict[str, Any]]] = {}

        for row in service_comparison_rows:
            key = (
                row["cloud_account_id"],
                row["service_name"],
                row["currency_code"],
            )
            grouped.setdefault(key, {})[row["month_start"]] = row

        items: List[Dict[str, Any]] = []
        for history in grouped.values():
            current = history.get(current_month)
            previous = history.get(previous_month)
            if current is None or previous is None:
                continue

            baseline = float(previous.get("total_cost") or 0)
            current_amount = float(current.get("total_cost") or 0)
            if baseline <= 0 or abs(current_amount - baseline) < 20:
                continue

            change_percent = round(((current_amount - baseline) / baseline) * 100, 2)
            if current_amount >= baseline * 1.5:
                anomaly_type = "SERVICE_GROWTH"
                message = "Service spend increased sharply compared with the prior billing month."
            elif current_amount <= baseline * 0.7:
                anomaly_type = "SERVICE_DROP"
                message = "Service spend decreased sharply compared with the prior billing month."
            else:
                continue
            items.append(
                {
                    "anomaly_type": anomaly_type,
                    "severity": "HIGH" if abs(change_percent) >= 75 else "MEDIUM",
                    "cloud_provider": current["cloud_provider"],
                    "account_name": current["account_name"],
                    "service_name": self.resolve_cost_service_label(current),
                    "scope_label": current_month,
                    "currency_code": current["currency_code"],
                    "baseline_amount": round(baseline, 2),
                    "current_amount": round(current_amount, 2),
                    "change_percent": change_percent,
                    "message": message,
                }
            )
        return items

    def _build_account_trend_break_anomalies(
        self,
        monthly_account_cost_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        current_month = self._latest_month_start(monthly_account_cost_rows, "month_start")
        grouped: Dict[int, List[Dict[str, Any]]] = {}
        for row in monthly_account_cost_rows:
            grouped.setdefault(row["cloud_account_id"], []).append(row)

        items: List[Dict[str, Any]] = []
        for history in grouped.values():
            current = next((row for row in history if row["month_start"] == current_month), None)
            if current is None:
                continue

            previous_rows = sorted(
                [row for row in history if row["month_start"] != current_month],
                key=lambda row: row["month_start"],
            )[-3:]
            if len(previous_rows) < 2:
                continue

            baseline = sum(float(row["total_cost"]) for row in previous_rows) / len(previous_rows)
            current_amount = float(current["total_cost"])
            if baseline <= 0:
                continue

            increase = current_amount - baseline
            if abs(increase) < 50:
                continue

            change_percent = round((increase / baseline) * 100, 2)
            if -30 < change_percent < 35:
                continue

            items.append(
                {
                    "anomaly_type": "ACCOUNT_TREND_BREAK",
                    "severity": "HIGH" if abs(change_percent) >= 60 else "MEDIUM",
                    "cloud_provider": current["cloud_provider"],
                    "account_name": current["account_name"],
                    "service_name": None,
                    "scope_label": current_month,
                    "currency_code": current["currency_code"],
                    "baseline_amount": round(baseline, 2),
                    "current_amount": round(current_amount, 2),
                    "change_percent": change_percent,
                    "message": "Monthly account spend broke away from its recent three-month trend.",
                }
            )
        return items

    @staticmethod
    def _build_alert_rows_from_anomalies(anomaly_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for index, row in enumerate(anomaly_rows, start=1):
            items.append(
                {
                    "alert_id": -index,
                    "cloud_account_id": None,
                    "cloud_provider": row.get("cloud_provider"),
                    "account_name": row.get("account_name"),
                    "alert_type": row.get("anomaly_type"),
                    "severity": row.get("severity", "MEDIUM"),
                    "alert_message": row.get("message") or "Live cost anomaly detected.",
                    "threshold_value": float(row.get("baseline_amount") or 0),
                    "current_value": float(row.get("current_amount") or 0),
                    "status": "OPEN",
                    "created_at": None,
                }
            )
        return items

    @staticmethod
    def _build_account_category_cost_index(service_rows: List[Dict[str, Any]]) -> Dict[tuple, float]:
        current_month = AnalyticsService._latest_month_start(service_rows, "month_start")
        index: Dict[tuple, float] = {}
        for row in service_rows:
            if row.get("month_start") != current_month:
                continue
            key = (
                row["cloud_account_id"],
                AnalyticsService._resolve_cost_category_key_static(row),
            )
            index[key] = index.get(key, 0.0) + float(row.get("total_cost") or 0)
        return index

    def _estimate_idle_resource_savings(
        self,
        row: Dict[str, Any],
        category: str,
        idle_score: int,
        account_category_cost_index: Dict[tuple, float],
    ) -> float:
        category_key = self._category_to_cost_key(category)
        account_key = (row["cloud_account_id"], category_key)
        account_category_cost = float(account_category_cost_index.get(account_key, 0))
        base_estimate = account_category_cost * min(idle_score / 100.0, 0.5) * 0.08

        if category == "storage" and self._is_unattached_storage_resource(row, self._load_resource_metadata(row)):
            base_estimate = max(base_estimate, account_category_cost * 0.12)
        if self._is_snapshot_resource(row):
            base_estimate = max(base_estimate, account_category_cost * 0.08)

        return round(base_estimate, 2)

    @staticmethod
    def _load_resource_metadata(row: Dict[str, Any]) -> Dict[str, Any]:
        raw_metadata = row.get("resource_metadata_json")
        if isinstance(raw_metadata, dict):
            return raw_metadata
        if not raw_metadata:
            return {}
        try:
            payload = json.loads(raw_metadata)
        except (TypeError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def _extract_numeric_metric(self, metadata: Dict[str, Any], aliases: List[str]) -> Optional[float]:
        for path, value in self._flatten_metadata(metadata):
            normalized_path = path.lower()
            if not any(alias in normalized_path for alias in aliases):
                continue
            numeric_value = self._coerce_float(value)
            if numeric_value is not None:
                return numeric_value
        return None

    def _flatten_metadata(self, value: Any, prefix: str = "") -> List[tuple]:
        items: List[tuple] = []
        if isinstance(value, dict):
            for key, child in value.items():
                child_prefix = f"{prefix}.{key}" if prefix else str(key)
                items.extend(self._flatten_metadata(child, child_prefix))
            return items
        if isinstance(value, list):
            for index, child in enumerate(value):
                child_prefix = f"{prefix}[{index}]"
                items.extend(self._flatten_metadata(child, child_prefix))
            return items
        items.append((prefix, value))
        return items

    @staticmethod
    def _coerce_float(value: Any) -> Optional[float]:
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value).strip().replace("%", "").replace(",", "")
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None

    def _is_unattached_storage_resource(self, row: Dict[str, Any], metadata: Dict[str, Any]) -> bool:
        if self.classify_resource(row) != "storage":
            return False
        haystack = " ".join(
            [
                row.get("resource_type") or "",
                row.get("service_name") or "",
                row.get("resource_name") or "",
                row.get("resource_identifier") or "",
                json.dumps(metadata, sort_keys=True, default=str),
            ]
        ).lower()
        attachment_state = (metadata.get("attachment_state") or metadata.get("attached_state") or "").strip().lower()
        lifecycle_state = (row.get("lifecycle_state") or "").strip().upper()
        return (
            attachment_state in {"unattached", "detached", "available"}
            or lifecycle_state in {"UNATTACHED", "DETACHED"}
            or (
                self.matches_any(haystack, ["disk", "volume", "block storage", "ebs"])
                and lifecycle_state in {"AVAILABLE", "INACTIVE", "DETACHED"}
            )
        )

    def _is_snapshot_resource(self, row: Dict[str, Any]) -> bool:
        haystack = " ".join(
            [
                row.get("resource_type") or "",
                row.get("service_name") or "",
                row.get("resource_name") or "",
            ]
        ).lower()
        return self.matches_any(haystack, ["snapshot", "backup image", "recovery point", "machine image", "ami"])

    def _is_unused_load_balancer(self, row: Dict[str, Any], metadata: Dict[str, Any]) -> bool:
        haystack = " ".join(
            [
                row.get("resource_type") or "",
                row.get("service_name") or "",
                row.get("resource_name") or "",
            ]
        ).lower()
        if not self.matches_any(haystack, ["load balancer", "loadbalancer", "application gateway", "lb"]):
            return False
        backend_target_count = self._extract_numeric_metric(metadata, ["backend_count", "backend_target_count", "target_count"])
        listener_count = self._extract_numeric_metric(metadata, ["listener_count", "listeners"])
        lifecycle_state = (row.get("lifecycle_state") or "").strip().upper()
        if backend_target_count is not None and backend_target_count == 0:
            return True
        if listener_count is not None and listener_count == 0:
            return True
        return lifecycle_state in {"INACTIVE", "STOPPED"}

    def _is_unattached_public_ip_resource(self, row: Dict[str, Any], metadata: Dict[str, Any]) -> bool:
        haystack = " ".join(
            [
                row.get("resource_type") or "",
                row.get("service_name") or "",
                row.get("resource_name") or "",
                row.get("resource_identifier") or "",
                json.dumps(metadata, sort_keys=True, default=str),
            ]
        ).lower()
        if not self.matches_any(haystack, ["public ip", "elastic ip", "reserved ip", "floating ip"]):
            return False
        if self._is_service_attached_public_ip(haystack):
            return False

        association_state = (
            metadata.get("association_state")
            or metadata.get("attachment_state")
            or metadata.get("attached_state")
            or ""
        ).strip().lower()
        lifecycle_state = (row.get("lifecycle_state") or "").strip().upper()

        if association_state in {"unattached", "detached", "disassociated", "available"}:
            return True
        if lifecycle_state in {"UNATTACHED", "DETACHED", "INACTIVE"}:
            return True
        return not bool(row.get("private_ip_address"))

    @staticmethod
    def _is_service_attached_public_ip(haystack: str) -> bool:
        return any(
            marker in haystack
            for marker in [
                "ip for nat gateway",
                "ip for internet gateway",
                "ip for load balancer",
                "ip for bastion",
                "ip for api gateway",
                "ip for service gateway",
                "ip for drg",
            ]
        )

    @staticmethod
    def _latest_month_start(rows: List[Dict[str, Any]], key: str) -> Optional[str]:
        values = sorted({row.get(key) for row in rows if row.get(key)})
        return values[-1] if values else None

    @staticmethod
    def _previous_month_start(month_start: Optional[str]) -> Optional[str]:
        if not month_start:
            return None
        month_value = datetime.strptime(month_start, "%Y-%m-%d").date()
        previous = (month_value.replace(day=1) - timedelta(days=1)).replace(day=1)
        return previous.isoformat()

    @staticmethod
    def _category_to_cost_key(category: str) -> str:
        mapping = {
            "compute": "COMPUTE",
            "storage": "STORAGE",
            "database": "DATABASE",
            "kubernetes": "KUBERNETES",
            "network": "NETWORK",
        }
        return mapping.get(category, "OTHER_SERVICES")

    def _resolve_cost_category_key(self, row: Dict[str, Any]) -> str:
        return self._resolve_cost_category_key_static(row)

    @staticmethod
    def _resolve_cost_category_key_static(row: Dict[str, Any]) -> str:
        canonical_category = (row.get("canonical_service_category") or "").strip().upper()
        if canonical_category:
            return canonical_category

        haystack = " ".join(
            [
                row.get("service_name") or "",
                row.get("resource_type") or "",
                row.get("resource_name") or "",
            ]
        ).lower()

        if any(token in haystack for token in ["kubernetes", "eks", "aks", "gke", "oke", "container engine", "cluster"]):
            return "KUBERNETES"
        if any(token in haystack for token in ["database", "postgres", "postgresql", "mysql", "autonomous", "goldengate"]):
            return "DATABASE"
        if any(token in haystack for token in ["block storage", "storage", "bucket", "object storage", "blob", "volume", "backup", "snapshot"]):
            return "STORAGE"
        if any(token in haystack for token in ["load balancer", "network", "vcn", "vpc", "gateway", "traffic", "dns", "cdn", "fastconnect", "interconnect"]):
            return "NETWORK"
        if any(token in haystack for token in ["compute", "ec2", "virtual machine", "vmware", "instance", "bare metal"]):
            return "COMPUTE"
        return "OTHER_SERVICES"

    @staticmethod
    def _is_savings_pipeline_recommendation(row: Dict[str, Any]) -> bool:
        recommendation_type = (row.get("recommendation_type") or "").upper()
        estimated_savings = float(row.get("estimated_monthly_savings") or 0)
        return recommendation_type in {
            "RIGHTSIZE_COMPUTE",
            "OVERSIZED_COMPUTE",
            "UNDERUSED_DATABASE",
            "STORAGE_CLEANUP",
            "COMMITMENT_PLANNING",
        } and estimated_savings > 0

    def _extract_shape_name(self, metadata: Dict[str, Any]) -> Optional[str]:
        for path, value in self._flatten_metadata(metadata):
            normalized_path = path.lower()
            if any(alias in normalized_path for alias in ["shape", "instance_type", "machine_type", "vm_size", "sku", "size"]):
                if value is None:
                    continue
                cleaned = str(value).strip()
                if cleaned:
                    return cleaned
        return None
