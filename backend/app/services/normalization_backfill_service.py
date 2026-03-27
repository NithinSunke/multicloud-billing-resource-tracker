import json
from typing import Any, Dict, List, Optional

from app.db.oracle import oracle_pool
from app.services.normalization_service import NormalizationService


class NormalizationBackfillService:
    async def backfill_resources(self, cloud_account_id: Optional[int] = None) -> Dict[str, int]:
        sql = """
            SELECT
                r.resource_id,
                ca.cloud_provider,
                r.resource_type,
                r.service_name,
                r.tags_json,
                r.resource_metadata_json,
                r.public_ip_address,
                r.private_ip_address,
                r.subnet_identifier,
                r.subnet_type,
                r.network_exposure_level,
                r.load_balancer_visibility,
                r.bucket_public_access,
                r.db_endpoint_exposure,
                r.owner_tag,
                r.environment_tag,
                r.cost_center_tag,
                r.application_tag,
                r.business_unit_tag
            FROM mct_resources r
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = r.cloud_account_id
        """
        params: Dict[str, Any] = {}
        if cloud_account_id is not None:
            sql += " WHERE r.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

                updated = 0
                for row in rows:
                    metadata = self._build_resource_metadata(row)
                    ownership = {
                        "owner_tag": row[14],
                        "environment_tag": row[15],
                        "cost_center_tag": row[16],
                        "application_tag": row[17],
                        "business_unit_tag": row[18],
                    }
                    canonical = NormalizationService.normalize_resource(
                        cloud_provider=row[1] or "UNKNOWN",
                        resource_type=row[2] or "",
                        service_name=row[3] or "",
                        metadata=metadata,
                        ownership=ownership,
                    )
                    await cursor.execute(
                        """
                        UPDATE mct_resources
                        SET resource_metadata_json = :resource_metadata_json,
                            public_ip_address = :public_ip_address,
                            private_ip_address = :private_ip_address,
                            subnet_identifier = :subnet_identifier,
                            subnet_type = :subnet_type,
                            network_exposure_level = :network_exposure_level,
                            load_balancer_visibility = :load_balancer_visibility,
                            bucket_public_access = :bucket_public_access,
                            db_endpoint_exposure = :db_endpoint_exposure,
                            canonical_resource_category = :canonical_resource_category,
                            canonical_service_category = :canonical_service_category,
                            canonical_exposure_category = :canonical_exposure_category,
                            canonical_ownership_json = :canonical_ownership_json,
                            updated_at = SYSTIMESTAMP
                        WHERE resource_id = :resource_id
                        """,
                        {
                            "resource_id": row[0],
                            "resource_metadata_json": json.dumps(metadata, sort_keys=True) if metadata else None,
                            "public_ip_address": self._first_string(metadata.get("public_ip_addresses")),
                            "private_ip_address": self._first_string(metadata.get("private_ip_addresses")),
                            "subnet_identifier": metadata.get("subnet_identifier"),
                            "subnet_type": metadata.get("subnet_type"),
                            "network_exposure_level": metadata.get("network_exposure_level"),
                            "load_balancer_visibility": metadata.get("load_balancer_visibility"),
                            "bucket_public_access": metadata.get("bucket_public_access"),
                            "db_endpoint_exposure": metadata.get("db_endpoint_exposure"),
                            "canonical_resource_category": canonical["canonical_resource_category"],
                            "canonical_service_category": canonical["canonical_service_category"],
                            "canonical_exposure_category": canonical["canonical_exposure_category"],
                            "canonical_ownership_json": canonical["canonical_ownership_json"],
                        },
                    )
                    updated += 1

            await connection.commit()

        return {"rows_scanned": len(rows), "rows_updated": updated}

    async def backfill_costs(self, cloud_account_id: Optional[int] = None) -> Dict[str, int]:
        sql = """
            SELECT
                cd.cost_data_id,
                ca.cloud_provider,
                cd.service_name,
                cd.usage_unit,
                cd.raw_payload,
                cd.cost_category
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
        """
        params: Dict[str, Any] = {}
        if cloud_account_id is not None:
            sql += " WHERE cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

                updated = 0
                for row in rows:
                    canonical = NormalizationService.normalize_cost(
                        cloud_provider=row[1] or "UNKNOWN",
                        service_name=row[2] or "",
                        usage_unit=row[3],
                        raw_payload=self._parse_json(row[4]),
                        cost_category=row[5] or "UNKNOWN",
                    )
                    await cursor.execute(
                        """
                        UPDATE mct_cost_data
                        SET canonical_service_category = :canonical_service_category,
                            canonical_pricing_model = :canonical_pricing_model,
                            canonical_unit_family = :canonical_unit_family,
                            canonical_dimension_json = :canonical_dimension_json
                        WHERE cost_data_id = :cost_data_id
                        """,
                        {
                            "cost_data_id": row[0],
                            "canonical_service_category": canonical["canonical_service_category"],
                            "canonical_pricing_model": canonical["canonical_pricing_model"],
                            "canonical_unit_family": canonical["canonical_unit_family"],
                            "canonical_dimension_json": canonical["canonical_dimension_json"],
                        },
                    )
                    updated += 1

            await connection.commit()

        return {"rows_scanned": len(rows), "rows_updated": updated}

    def _build_resource_metadata(self, row: Any) -> Dict[str, Any]:
        metadata = self._parse_json(row[5])
        if not isinstance(metadata, dict):
            metadata = {}

        public_ip = row[6]
        private_ip = row[7]
        if public_ip and not metadata.get("public_ip_addresses"):
            metadata["public_ip_addresses"] = [public_ip]
        if private_ip and not metadata.get("private_ip_addresses"):
            metadata["private_ip_addresses"] = [private_ip]

        overlays = {
            "subnet_identifier": row[8],
            "subnet_type": row[9],
            "network_exposure_level": row[10],
            "load_balancer_visibility": row[11],
            "bucket_public_access": row[12],
            "db_endpoint_exposure": row[13],
        }
        for key, value in overlays.items():
            if value and not metadata.get(key):
                metadata[key] = value

        extracted_signals = NormalizationService.extract_resource_metadata_signals(metadata)
        for key, value in extracted_signals.items():
            if key in {"public_ip_addresses", "private_ip_addresses"}:
                existing = metadata.get(key) or []
                combined = list(existing) if isinstance(existing, list) else [existing]
                combined.extend(value)
                metadata[key] = self._unique_strings(combined)
            elif not metadata.get(key):
                metadata[key] = value

        return metadata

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

    @staticmethod
    def _unique_strings(values: Any) -> List[str]:
        if values is None:
            return []
        if not isinstance(values, list):
            values = [values]
        unique: List[str] = []
        seen = set()
        for value in values:
            if value is None:
                continue
            cleaned = str(value).strip()
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            unique.append(cleaned)
        return unique

    @staticmethod
    def _first_string(values: Any) -> Optional[str]:
        if isinstance(values, list):
            return values[0] if values else None
        if values is None:
            return None
        cleaned = str(values).strip()
        return cleaned or None
