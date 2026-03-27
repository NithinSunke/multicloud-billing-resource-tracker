import json
import ipaddress
from typing import Any, Dict, List, Optional


class NormalizationService:
    RESOURCE_CATEGORY_TERMS = {
        "COMPUTE": ["compute instance", "instance", "ec2", "vm", "virtual machine", "compute engine"],
        "STORAGE": ["storage bucket", "storage account", "bucket", "blob", "s3", "cloud storage", "object storage", "disk", "volume", "file storage"],
        "DATABASE": ["database", "db", "rds", "cloud sql", "mysql", "postgres", "postgresql", "mssql", "sql server", "oracle db", "autonomous", "exadata", "dbcs"],
        "KUBERNETES": ["kubernetes", "eks", "aks", "gke", "oke", "cluster"],
        "NETWORK": ["vpc", "vcn", "network", "subnet", "gateway", "load balancer", "loadbalancer", "lb", "firewall", "security group", "nsg"],
    }

    COST_SERVICE_TERMS = {
        "COMPUTE": ["ec2", "compute", "virtual machines", "virtual machine", "compute engine", "instances"],
        "STORAGE": ["storage", "s3", "blob", "bucket", "disk", "volume", "object storage", "file storage"],
        "DATABASE": ["database", "rds", "sql", "cloud sql", "autonomous", "mysql", "postgres", "postgresql", "oracle database", "db"],
        "KUBERNETES": ["kubernetes", "eks", "aks", "gke", "oke"],
        "NETWORK": ["network", "vpc", "vcn", "load balancer", "bandwidth", "nat gateway", "traffic manager", "cdn"],
        "SECURITY": ["security", "waf", "firewall", "defender", "guardduty", "key vault", "kms", "vault"],
        "OBSERVABILITY": ["monitor", "logging", "log analytics", "cloudwatch", "stackdriver", "operations suite"],
        "ANALYTICS": ["bigquery", "synapse", "athena", "dataflow", "dataproc", "analytics"],
        "AI_ML": ["ai", "ml", "machine learning", "openai", "vertex ai", "bedrock", "oci ai"],
    }

    @classmethod
    def normalize_resource(
        cls,
        cloud_provider: str,
        resource_type: str,
        service_name: str,
        metadata: Dict[str, Any],
        ownership: Dict[str, Optional[str]],
    ) -> Dict[str, Any]:
        haystack = f"{resource_type} {service_name}".lower()
        canonical_resource_category = cls._match_category(haystack, cls.RESOURCE_CATEGORY_TERMS, default="OTHER_SERVICES")
        canonical_service_category = cls._normalize_resource_service_category(canonical_resource_category, haystack)
        canonical_exposure_category = cls._normalize_exposure_category(metadata)
        canonical_ownership = {
            "owner": ownership.get("owner_tag"),
            "environment": ownership.get("environment_tag"),
            "cost_center": ownership.get("cost_center_tag"),
            "application": ownership.get("application_tag"),
            "business_unit": ownership.get("business_unit_tag"),
        }

        return {
            "canonical_cloud_provider": cloud_provider,
            "canonical_resource_category": canonical_resource_category,
            "canonical_service_category": canonical_service_category,
            "canonical_exposure_category": canonical_exposure_category,
            "canonical_ownership_json": json.dumps(canonical_ownership, sort_keys=True),
        }

    @classmethod
    def extract_resource_metadata_signals(cls, metadata: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(metadata, dict):
            return {}

        public_ip_addresses = cls._extract_ip_candidates(metadata, visibility="public")
        private_ip_addresses = cls._extract_ip_candidates(metadata, visibility="private")
        subnet_identifier = cls._extract_first_matching_value(
            metadata,
            {"subnetidentifier", "subnetid", "subnetwork", "subnetocid"},
        )
        subnet_type = cls._extract_enum_value(
            metadata,
            {"subnettype"},
            {"PUBLIC", "PRIVATE", "UNKNOWN"},
        )
        network_exposure_level = cls._extract_enum_value(
            metadata,
            {"networkexposurelevel", "exposurelevel"},
            {"PUBLIC", "PRIVATE", "MIXED", "UNKNOWN"},
        )
        load_balancer_visibility = cls._extract_enum_value(
            metadata,
            {"loadbalancervisibility"},
            {"PUBLIC", "PRIVATE", "UNKNOWN"},
        )
        bucket_public_access = cls._extract_enum_value(
            metadata,
            {"bucketpublicaccess"},
            {"PUBLIC", "PRIVATE", "UNKNOWN"},
        )
        db_endpoint_exposure = cls._extract_enum_value(
            metadata,
            {"dbendpointexposure"},
            {"PUBLIC", "PRIVATE", "UNKNOWN"},
        )

        if public_ip_addresses and not network_exposure_level:
            network_exposure_level = "PUBLIC"
        if public_ip_addresses and not subnet_type:
            subnet_type = "PUBLIC"

        payload = {
            "public_ip_addresses": public_ip_addresses,
            "private_ip_addresses": private_ip_addresses,
            "subnet_identifier": subnet_identifier,
            "subnet_type": subnet_type,
            "network_exposure_level": network_exposure_level,
            "load_balancer_visibility": load_balancer_visibility,
            "bucket_public_access": bucket_public_access,
            "db_endpoint_exposure": db_endpoint_exposure,
        }
        return {
            key: value
            for key, value in payload.items()
            if value not in (None, "", [], {})
        }

    @classmethod
    def normalize_cost(
        cls,
        cloud_provider: str,
        service_name: str,
        usage_unit: Optional[str],
        raw_payload: Optional[Any],
        cost_category: str,
    ) -> Dict[str, Any]:
        haystack = service_name.lower()
        canonical_service_category = cls._match_category(haystack, cls.COST_SERVICE_TERMS, default="OTHER_SERVICES")
        unit_family = cls._normalize_unit_family(usage_unit)
        pricing_model = cls._normalize_pricing_model(raw_payload, cost_category)

        return {
            "canonical_cloud_provider": cloud_provider,
            "canonical_service_category": canonical_service_category,
            "canonical_pricing_model": pricing_model,
            "canonical_unit_family": unit_family,
            "canonical_dimension_json": json.dumps(
                {
                    "provider": cloud_provider,
                    "service_name": service_name,
                    "usage_unit": usage_unit,
                    "cost_category": cost_category,
                },
                sort_keys=True,
                default=str,
            ),
        }

    @classmethod
    def _normalize_resource_service_category(cls, canonical_resource_category: str, haystack: str) -> str:
        if canonical_resource_category == "COMPUTE":
            return "COMPUTE_INSTANCE"
        if canonical_resource_category == "STORAGE":
            if any(term in haystack for term in ["bucket", "blob", "s3", "object storage", "cloud storage"]):
                return "OBJECT_STORAGE"
            if any(term in haystack for term in ["disk", "volume", "block"]):
                return "BLOCK_STORAGE"
            if any(term in haystack for term in ["file"]):
                return "FILE_STORAGE"
            return "STORAGE_SERVICES"
        if canonical_resource_category == "DATABASE":
            return "DATABASE_PLATFORM"
        if canonical_resource_category == "KUBERNETES":
            return "KUBERNETES_CLUSTER"
        if canonical_resource_category == "NETWORK":
            if any(term in haystack for term in ["load balancer", "loadbalancer", "lb"]):
                return "LOAD_BALANCER"
            if any(term in haystack for term in ["firewall", "security group", "nsg"]):
                return "SECURITY_EDGE"
            return "VIRTUAL_NETWORK"
        return "OTHER_SERVICES"

    @staticmethod
    def _normalize_exposure_category(metadata: Dict[str, Any]) -> str:
        signals = NormalizationService.extract_resource_metadata_signals(metadata)
        if signals.get("public_ip_addresses"):
            return "PUBLIC"
        for key in ["network_exposure_level", "load_balancer_visibility", "bucket_public_access", "db_endpoint_exposure"]:
            value = signals.get(key) or metadata.get(key)
            if value:
                normalized = str(value).strip().upper()
                if normalized in {"PUBLIC", "PRIVATE", "MIXED"}:
                    return normalized
        return "UNKNOWN"

    @staticmethod
    def _normalize_unit_family(usage_unit: Optional[str]) -> str:
        haystack = (usage_unit or "").lower()
        if any(term in haystack for term in ["hrs", "hours", "hour", "seconds", "vcpu"]):
            return "COMPUTE_TIME"
        if any(term in haystack for term in ["gb", "tb", "byte", "gib", "mib", "gb-mo", "gb month"]):
            return "STORAGE_CAPACITY"
        if any(term in haystack for term in ["request", "operation", "ops"]):
            return "REQUEST_COUNT"
        if any(term in haystack for term in ["egress", "ingress", "bandwidth", "data transfer", "gb-out"]):
            return "NETWORK_TRANSFER"
        if any(term in haystack for term in ["license", "user", "seat"]):
            return "LICENSE"
        if any(term in haystack for term in ["month", "monthly"]):
            return "MONTHLY_SUBSCRIPTION"
        return "OTHER"

    @staticmethod
    def _normalize_pricing_model(raw_payload: Optional[Any], cost_category: str) -> str:
        haystack = str(raw_payload or "").lower()
        if "spot" in haystack or "preemptible" in haystack:
            return "SPOT"
        if "reserved" in haystack or "reservation" in haystack:
            return "RESERVED"
        if "commit" in haystack or "savings plan" in haystack:
            return "COMMITTED"
        if cost_category == "MONTHLY":
            return "SUBSCRIPTION"
        if cost_category in {"DAILY", "SERVICE"}:
            return "CONSUMPTION"
        return "UNKNOWN"

    @staticmethod
    def _match_category(haystack: str, lookup: Dict[str, List[str]], default: str) -> str:
        for category, terms in lookup.items():
            if any(term in haystack for term in terms):
                return category
        return default

    @staticmethod
    def _normalized_key(key: str) -> str:
        return "".join(character for character in str(key).lower() if character.isalnum())

    @classmethod
    def _walk_metadata_scalars(cls, value: Any):
        if isinstance(value, dict):
            for key, nested in value.items():
                normalized_key = cls._normalized_key(key)
                yield from cls._walk_metadata_scalars_with_key(normalized_key, nested)
            return
        if isinstance(value, list):
            for item in value:
                yield from cls._walk_metadata_scalars_with_key("", item)
            return
        if value is not None:
            yield "", value

    @classmethod
    def _walk_metadata_scalars_with_key(cls, normalized_key: str, value: Any):
        if isinstance(value, dict):
            for key, nested in value.items():
                nested_key = cls._normalized_key(key)
                yield from cls._walk_metadata_scalars_with_key(nested_key, nested)
            return
        if isinstance(value, list):
            for item in value:
                yield from cls._walk_metadata_scalars_with_key(normalized_key, item)
            return
        if value is not None:
            yield normalized_key, value

    @classmethod
    def _extract_ip_candidates(cls, metadata: Dict[str, Any], visibility: str) -> List[str]:
        matches: List[str] = []
        seen = set()
        explicit_aliases = {
            "public": {"publicip", "publicips", "publicipaddress", "publicipaddresses", "natip", "natipaddress"},
            "private": {"privateip", "privateips", "privateipaddress", "privateipaddresses"},
        }[visibility]

        for normalized_key, value in cls._walk_metadata_scalars(metadata):
            if not cls._looks_like_ip(value):
                continue
            if visibility == "public":
                key_match = normalized_key in explicit_aliases or ("public" in normalized_key and "ip" in normalized_key)
            else:
                key_match = normalized_key in explicit_aliases or ("private" in normalized_key and "ip" in normalized_key)
            if not key_match:
                continue
            ip_value = str(value).strip()
            if ip_value not in seen:
                seen.add(ip_value)
                matches.append(ip_value)
        return matches

    @classmethod
    def _extract_first_matching_value(cls, metadata: Dict[str, Any], aliases: set[str]) -> Optional[str]:
        for normalized_key, value in cls._walk_metadata_scalars(metadata):
            if normalized_key not in aliases:
                continue
            cleaned = str(value).strip()
            if cleaned:
                return cleaned
        return None

    @classmethod
    def _extract_enum_value(cls, metadata: Dict[str, Any], aliases: set[str], allowed: set[str]) -> Optional[str]:
        for normalized_key, value in cls._walk_metadata_scalars(metadata):
            if normalized_key not in aliases:
                continue
            normalized_value = str(value).strip().upper()
            if normalized_value in allowed:
                return normalized_value
        return None

    @staticmethod
    def _looks_like_ip(value: Any) -> bool:
        if value is None:
            return False
        try:
            ipaddress.ip_address(str(value).strip())
            return True
        except ValueError:
            return False
