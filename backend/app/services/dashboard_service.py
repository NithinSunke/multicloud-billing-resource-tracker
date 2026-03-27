from datetime import date
import asyncio
import json
import logging
from typing import Any, Dict, List, Optional

import oracledb

from app.core.config import settings
from app.core.credentials_crypto import credential_cipher
from app.db.oracle import oracle_pool
from app.services.analytics_service import AnalyticsService
from app.services.exchange_rate_service import ExchangeRateService
from app.services.recommendation_service import RecommendationService


logger = logging.getLogger(__name__)


class DashboardService:
    def __init__(self) -> None:
        self.analytics_service = AnalyticsService()
        self.exchange_rate_service = ExchangeRateService()
        self.recommendation_service = RecommendationService()

    async def get_dashboard_metrics(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int] = None,
        provider: Optional[str] = None,
        region: Optional[str] = None,
        environment: Optional[str] = None,
        owner: Optional[str] = None,
        application: Optional[str] = None,
        saved_view: Optional[str] = None,
    ) -> Dict[str, Any]:
        normalized_month_start = month_start.replace(day=1)
        account_rows = await self._fetch_account_rows(user_id, cloud_account_id)
        resource_rows = await self._fetch_resource_rows(user_id, cloud_account_id)
        filters = {
            "provider": provider,
            "region": region,
            "environment": environment,
            "owner": owner,
            "application": application,
            "saved_view": saved_view,
        }
        filtered_account_rows, filtered_resource_rows = self._apply_dashboard_filters(
            account_rows,
            resource_rows,
            filters,
        )
        filtered_account_ids = {row["cloud_account_id"] for row in filtered_account_rows}
        filtered_resource_ids = {row["resource_id"] for row in filtered_resource_rows}

        cost_freshness_rows = self._filter_cost_rows_by_accounts(
            await self._fetch_cost_freshness_rows(user_id, cloud_account_id),
            filtered_account_ids,
        )
        service_cost_rows = await self._convert_monetary_rows_to_display_currency(
            self._filter_cost_rows_by_accounts(
                await self._fetch_service_cost_rows(user_id, normalized_month_start, cloud_account_id),
                filtered_account_ids,
            )
        )
        total_cost_rows = self._aggregate_total_cost_rows(service_cost_rows)
        daily_cost_analytics_rows = await self._convert_monetary_rows_to_display_currency(
            self._filter_cost_rows_by_accounts(
                await self._fetch_daily_cost_analytics_rows(
                    user_id,
                    normalized_month_start,
                    cloud_account_id,
                ),
                filtered_account_ids,
            )
        )
        monthly_account_cost_rows = await self._convert_monetary_rows_to_display_currency(
            self._filter_cost_rows_by_accounts(
                await self._fetch_monthly_account_cost_rows(
                    user_id,
                    normalized_month_start,
                    cloud_account_id,
                ),
                filtered_account_ids,
            )
        )
        service_comparison_rows = await self._convert_monetary_rows_to_display_currency(
            self._filter_cost_rows_by_accounts(
                await self._fetch_service_cost_comparison_rows(
                    user_id,
                    normalized_month_start,
                    cloud_account_id,
                ),
                filtered_account_ids,
            ),
        )
        current_month_key = normalized_month_start.isoformat()
        top_costly_account_rows = self._aggregate_top_costly_account_rows(
            [row for row in monthly_account_cost_rows if row.get("month_start") == current_month_key]
        )
        top_costly_service_rows = self._aggregate_top_costly_service_rows(service_cost_rows)
        alert_rows = self._filter_account_rows_by_ids(
            await self._fetch_alert_rows(user_id, cloud_account_id),
            filtered_account_ids,
            key="cloud_account_id",
            include_null=True,
        )
        budget_rows = [row for row in alert_rows if row["alert_type"] == "MONTHLY_BUDGET"]
        recommendation_rows = self._filter_recommendation_rows(
            await self._fetch_recommendation_rows(user_id, cloud_account_id),
            filtered_account_ids,
            filtered_resource_ids,
        )
        recommendation_rows = self._normalize_recommendation_savings(
            recommendation_rows,
            monthly_account_cost_rows,
            service_comparison_rows,
        )
        if not recommendation_rows:
            await self.recommendation_service.sync_generated_recommendations(
                user_id=user_id,
                account_rows=filtered_account_rows,
                resource_rows=filtered_resource_rows,
                daily_cost_rows=daily_cost_analytics_rows,
                monthly_account_cost_rows=monthly_account_cost_rows,
                service_comparison_rows=service_comparison_rows,
            )
            recommendation_rows = self._filter_recommendation_rows(
                await self._fetch_recommendation_rows(user_id, cloud_account_id),
                filtered_account_ids,
                filtered_resource_ids,
            )
            recommendation_rows = self._normalize_recommendation_savings(
                recommendation_rows,
                monthly_account_cost_rows,
                service_comparison_rows,
            )
        account_security_rows = self._filter_account_rows_by_ids(
            await self._fetch_account_security_rows(user_id, cloud_account_id),
            filtered_account_ids,
            key="cloud_account_id",
        )
        live_cost_anomaly_rows = self.analytics_service.build_cost_anomalies(
            daily_cost_analytics_rows,
            monthly_account_cost_rows,
            service_comparison_rows,
        )

        return {
            "total_cost": total_cost_rows,
            "cost_by_provider": self._aggregate_cost_by_provider_rows(service_cost_rows),
            "cost_trend": self._aggregate_daily_cost_rows(daily_cost_analytics_rows),
            "monthly_trend": self._aggregate_monthly_cost_rows(monthly_account_cost_rows),
            "resource_summary": self._build_resource_summary(filtered_account_rows, filtered_resource_rows),
            "linked_accounts": self.analytics_service.build_linked_accounts(filtered_account_rows),
            "operations_summary": self.analytics_service.build_operations_summary(
                filtered_account_rows,
                filtered_resource_rows,
                cost_freshness_rows,
            ),
            "governance_summary": self.analytics_service.build_governance_summary(filtered_resource_rows),
            "account_health": self.analytics_service.build_account_health(
                filtered_account_rows,
                filtered_resource_rows,
                cost_freshness_rows,
                month_start,
            ),
            "service_cost_by_account": self.analytics_service.build_service_cost_by_account(
                filtered_account_rows,
                service_cost_rows,
            ),
            "inventory_analytics": self.analytics_service.build_inventory_analytics(
                filtered_account_rows,
                filtered_resource_rows,
            ),
            "executive_insights": self.analytics_service.build_executive_insights(
                total_cost_rows,
                budget_rows,
                top_costly_account_rows,
                top_costly_service_rows,
                alert_rows,
                recommendation_rows,
                live_cost_anomaly_rows,
            ),
            "operations_insights": self.analytics_service.build_operations_insights(
                filtered_resource_rows,
                self.analytics_service.build_account_health(
                    filtered_account_rows,
                    filtered_resource_rows,
                    cost_freshness_rows,
                    month_start,
                ),
                account_security_rows,
                alert_rows,
            ),
            "governance_insights": self.analytics_service.build_governance_insights(
                filtered_resource_rows,
                filtered_account_rows,
                account_security_rows,
            ),
            "optimization_insights": self.analytics_service.build_optimization_insights(
                filtered_resource_rows,
                daily_cost_analytics_rows,
                monthly_account_cost_rows,
                service_comparison_rows,
            ),
            "drilldown": {
                "accounts": [
                    {
                        "cloud_account_id": row["cloud_account_id"],
                        "cloud_provider": row["cloud_provider"],
                        "account_name": row["account_name"],
                        "region_code": row["region_code"],
                        "status": row["status"],
                        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else "",
                    }
                    for row in filtered_account_rows
                ],
                "resources": [
                    {
                        "resource_id": row["resource_id"],
                        "cloud_account_id": row["cloud_account_id"],
                        "cloud_provider": row["cloud_provider"],
                        "account_name": row["account_name"],
                        "resource_type": row["resource_type"],
                        "resource_name": row["resource_name"],
                        "resource_identifier": row["resource_identifier"],
                        "region_code": row["region_code"],
                        "service_name": row["service_name"],
                        "lifecycle_state": row["lifecycle_state"],
                        "public_ip_address": row["public_ip_address"],
                        "private_ip_address": row["private_ip_address"],
                        "subnet_identifier": row["subnet_identifier"],
                        "subnet_type": row["subnet_type"],
                        "network_exposure_level": row["network_exposure_level"],
                        "load_balancer_visibility": row["load_balancer_visibility"],
                        "bucket_public_access": row["bucket_public_access"],
                        "db_endpoint_exposure": row["db_endpoint_exposure"],
                        "owner_tag": row["owner_tag"],
                        "environment_tag": row["environment_tag"],
                        "cost_center_tag": row["cost_center_tag"],
                        "application_tag": row["application_tag"],
                        "business_unit_tag": row["business_unit_tag"],
                        "canonical_resource_category": row["canonical_resource_category"],
                        "canonical_service_category": row["canonical_service_category"],
                        "canonical_exposure_category": row["canonical_exposure_category"],
                        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
                    }
                    for row in filtered_resource_rows
                ],
                "daily_costs": daily_cost_analytics_rows,
                "monthly_costs": monthly_account_cost_rows,
                "service_costs": service_cost_rows,
            },
        }

    async def _get_total_cost(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                cd.currency_code,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND cd.billing_period_start = :billing_period_start
              AND cd.cost_category = 'MONTHLY'
        """
        params: Dict[str, Any] = {
            "user_id": user_id,
            "billing_period_start": month_start,
        }
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += " GROUP BY cd.currency_code ORDER BY cd.currency_code"

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "currency_code": row[0],
                "total_cost": float(row[1] or 0),
            }
            for row in rows
        ]

    async def _get_cost_by_provider(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                ca.cloud_provider,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND cd.billing_period_start = :billing_period_start
              AND cd.cost_category = 'MONTHLY'
        """
        params: Dict[str, Any] = {
            "user_id": user_id,
            "billing_period_start": month_start,
        }
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += """
            GROUP BY ca.cloud_provider, cd.currency_code
            ORDER BY ca.cloud_provider, cd.currency_code
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "cloud_provider": row[0],
                "currency_code": row[1],
                "total_cost": float(row[2] or 0),
            }
            for row in rows
        ]

    async def _get_cost_trend(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                TO_CHAR(cd.usage_date, 'YYYY-MM-DD') AS usage_date,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND cd.billing_period_start = :billing_period_start
              AND cd.cost_category = 'DAILY'
        """
        params: Dict[str, Any] = {
            "user_id": user_id,
            "billing_period_start": month_start,
        }
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += """
            GROUP BY TO_CHAR(cd.usage_date, 'YYYY-MM-DD'), cd.currency_code
            ORDER BY usage_date, cd.currency_code
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "usage_date": row[0],
                "currency_code": row[1],
                "total_cost": float(row[2] or 0),
            }
            for row in rows
        ]

    async def _get_monthly_trend(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                TO_CHAR(cd.billing_period_start, 'YYYY-MM-DD') AS month_start,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND cd.billing_period_start BETWEEN ADD_MONTHS(:billing_period_start, -5) AND :billing_period_start
              AND cd.cost_category = 'MONTHLY'
        """
        params: Dict[str, Any] = {
            "user_id": user_id,
            "billing_period_start": month_start,
        }
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += """
            GROUP BY TO_CHAR(cd.billing_period_start, 'YYYY-MM-DD'), cd.currency_code
            ORDER BY month_start, cd.currency_code
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "month_start": row[0],
                "currency_code": row[1],
                "total_cost": float(row[2] or 0),
            }
            for row in rows
        ]

    async def _get_resource_summary(
        self,
        user_id: int,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                ca.cloud_provider,
                COUNT(r.resource_id) AS resource_count,
                SUM(CASE WHEN r.canonical_resource_category = 'COMPUTE' THEN 1 ELSE 0 END) AS compute_count,
                SUM(CASE WHEN r.canonical_resource_category = 'STORAGE' THEN 1 ELSE 0 END) AS storage_count,
                SUM(CASE WHEN r.canonical_resource_category = 'NETWORK' THEN 1 ELSE 0 END) AS network_count
            FROM mct_cloud_accounts ca
            LEFT JOIN mct_resources r
              ON r.cloud_account_id = ca.cloud_account_id
            WHERE ca.user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if cloud_account_id is not None:
            sql += " AND ca.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += """
            GROUP BY ca.cloud_provider
            ORDER BY ca.cloud_provider
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "cloud_provider": row[0],
                "resource_count": int(row[1] or 0),
                "compute_count": int(row[2] or 0),
                "storage_count": int(row[3] or 0),
                "network_count": int(row[4] or 0),
            }
            for row in rows
        ]

    async def _fetch_account_rows(
        self,
        user_id: int,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                ca.region_code,
                ca.status,
                (
                    SELECT jr.status
                    FROM mct_job_requests jr
                    WHERE jr.cloud_account_id = ca.cloud_account_id
                      AND jr.request_type = 'DISCOVERY'
                    ORDER BY jr.created_at DESC, jr.job_request_id DESC
                    FETCH FIRST 1 ROWS ONLY
                ) AS latest_discovery_db_status,
                (
                    SELECT jr.payload_json
                    FROM mct_job_requests jr
                    WHERE jr.cloud_account_id = ca.cloud_account_id
                      AND jr.request_type = 'DISCOVERY'
                    ORDER BY jr.created_at DESC, jr.job_request_id DESC
                    FETCH FIRST 1 ROWS ONLY
                ) AS latest_discovery_payload_json,
                (
                    SELECT dr.end_time
                    FROM mct_discovery_runs dr
                    WHERE dr.cloud_account_id = ca.cloud_account_id
                      AND dr.status IN ('SUCCESS', 'PARTIAL')
                    ORDER BY dr.end_time DESC NULLS LAST, dr.run_id DESC
                    FETCH FIRST 1 ROWS ONLY
                ) AS last_successful_sync_at,
                (
                    SELECT dr.status
                    FROM mct_discovery_runs dr
                    WHERE dr.cloud_account_id = ca.cloud_account_id
                    ORDER BY dr.start_time DESC, dr.run_id DESC
                    FETCH FIRST 1 ROWS ONLY
                ) AS last_discovery_run_status,
                ca.updated_at
            FROM mct_cloud_accounts ca
            WHERE ca.user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if cloud_account_id is not None:
            sql += " AND ca.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += " ORDER BY ca.cloud_provider, ca.account_name"

        try:
            async with oracle_pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(sql, params)
                    rows = await cursor.fetchall()
        except oracledb.DatabaseError as exc:
            if not self._is_missing_optional_table_error(
                exc,
                {"MCT_JOB_REQUESTS", "MCT_DISCOVERY_RUNS"},
            ):
                raise

            logger.warning(
                "Dashboard account query fallback activated because optional job tracking tables are missing."
            )
            rows = await self._fetch_account_rows_without_job_tables(user_id, cloud_account_id)

        items: List[Dict[str, Any]] = []
        for row in rows:
            payload_json = self._extract_job_payload(row[6])
            items.append(
                {
                    "cloud_account_id": row[0],
                    "cloud_provider": row[1],
                    "account_name": row[2],
                    "region_code": row[3],
                    "status": row[4],
                    "latest_discovery_ui_status": self._derive_job_ui_status_from_payload(row[5], payload_json),
                    "latest_discovery_progress": self._extract_job_progress_from_payload(payload_json),
                    "last_successful_sync_at": row[7],
                    "last_discovery_run_status": row[8],
                    "updated_at": row[9],
                }
            )
        return items

    async def _fetch_account_rows_without_job_tables(
        self,
        user_id: int,
        cloud_account_id: Optional[int],
    ) -> List[tuple]:
        sql = """
            SELECT
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                ca.region_code,
                ca.status,
                NULL AS latest_discovery_db_status,
                NULL AS latest_discovery_payload_json,
                NULL AS last_successful_sync_at,
                NULL AS last_discovery_run_status,
                ca.updated_at
            FROM mct_cloud_accounts ca
            WHERE ca.user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if cloud_account_id is not None:
            sql += " AND ca.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += " ORDER BY ca.cloud_provider, ca.account_name"

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                return await cursor.fetchall()

    async def _fetch_resource_rows(
        self,
        user_id: int,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                r.resource_id,
                r.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                r.resource_type,
                r.resource_name,
                r.resource_identifier,
                r.region_code,
                r.service_name,
                r.lifecycle_state,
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
                r.business_unit_tag,
                r.canonical_resource_category,
                r.canonical_service_category,
                r.canonical_exposure_category,
                r.canonical_ownership_json,
                r.updated_at
            FROM mct_resources r
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = r.cloud_account_id
            WHERE ca.user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if cloud_account_id is not None:
            sql += " AND r.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "resource_id": row[0],
                "cloud_account_id": row[1],
                "cloud_provider": row[2],
                "account_name": row[3],
                "resource_type": row[4],
                "resource_name": row[5],
                "resource_identifier": row[6],
                "region_code": row[7],
                "service_name": row[8],
                "lifecycle_state": row[9] or "",
                "tags_json": row[10],
                "resource_metadata_json": row[11],
                "public_ip_address": row[12],
                "private_ip_address": row[13],
                "subnet_identifier": row[14],
                "subnet_type": row[15],
                "network_exposure_level": row[16],
                "load_balancer_visibility": row[17],
                "bucket_public_access": row[18],
                "db_endpoint_exposure": row[19],
                "owner_tag": row[20],
                "environment_tag": row[21],
                "cost_center_tag": row[22],
                "application_tag": row[23],
                "business_unit_tag": row[24],
                "canonical_resource_category": row[25],
                "canonical_service_category": row[26],
                "canonical_exposure_category": row[27],
                "canonical_ownership_json": row[28],
                "updated_at": row[29],
            }
            for row in rows
        ]

    async def _fetch_service_cost_rows(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                cd.service_name,
                cd.canonical_service_category,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND TRUNC(cd.billing_period_start, 'MM') = TRUNC(:billing_period_start, 'MM')
              AND cd.cost_category = 'SERVICE'
        """
        params: Dict[str, Any] = {
            "user_id": user_id,
            "billing_period_start": month_start,
        }
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += """
            GROUP BY
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                cd.service_name,
                cd.canonical_service_category,
                cd.currency_code
            ORDER BY ca.cloud_provider, ca.account_name, total_cost DESC
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "cloud_account_id": row[0],
                "cloud_provider": row[1],
                "account_name": row[2],
                "service_name": row[3],
                "canonical_service_category": row[4],
                "currency_code": row[5],
                "total_cost": float(row[6] or 0),
            }
            for row in rows
        ]

    async def _fetch_top_costly_accounts(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND cd.billing_period_start = :billing_period_start
              AND cd.cost_category = 'MONTHLY'
        """
        params: Dict[str, Any] = {"user_id": user_id, "billing_period_start": month_start}
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id
        sql += """
            GROUP BY ca.cloud_account_id, ca.cloud_provider, ca.account_name, cd.currency_code
            ORDER BY total_cost DESC
        """
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()
        return [
            {
                "cloud_account_id": row[0],
                "cloud_provider": row[1],
                "account_name": row[2],
                "currency_code": row[3],
                "total_cost": float(row[4] or 0),
            }
            for row in rows[:10]
        ]

    async def _fetch_top_costly_services(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                cd.canonical_service_category,
                cd.service_name,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND cd.billing_period_start = :billing_period_start
              AND cd.cost_category = 'SERVICE'
        """
        params: Dict[str, Any] = {"user_id": user_id, "billing_period_start": month_start}
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id
        sql += """
            GROUP BY
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                cd.canonical_service_category,
                cd.service_name,
                cd.currency_code
            ORDER BY total_cost DESC
        """
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()
        return [
            {
                "cloud_account_id": row[0],
                "cloud_provider": row[1],
                "account_name": row[2],
                "canonical_service_category": row[3],
                "service_name": row[4],
                "currency_code": row[5],
                "total_cost": float(row[6] or 0),
            }
            for row in rows[:10]
        ]

    async def _fetch_alert_rows(
        self,
        user_id: int,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                a.alert_id,
                a.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                a.alert_type,
                a.severity,
                a.alert_message,
                a.threshold_value,
                a.current_value,
                a.status,
                a.created_at
            FROM mct_alerts a
            LEFT JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = a.cloud_account_id
            WHERE a.user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if cloud_account_id is not None:
            sql += " AND a.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id
        sql += " ORDER BY a.created_at DESC"

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()
        return [
            {
                "alert_id": row[0],
                "cloud_account_id": row[1],
                "cloud_provider": row[2],
                "account_name": row[3],
                "alert_type": row[4],
                "severity": row[5],
                "alert_message": row[6].read() if hasattr(row[6], "read") else row[6],
                "threshold_value": float(row[7] or 0),
                "current_value": float(row[8] or 0),
                "status": row[9],
                "created_at": row[10].isoformat() if row[10] else None,
            }
            for row in rows
        ]

    async def _fetch_recommendation_rows(
        self,
        user_id: int,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                mr.recommendation_id,
                mr.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                mr.resource_id,
                r.resource_name,
                mr.recommendation_type,
                mr.recommendation_title,
                mr.recommendation_details,
                mr.estimated_monthly_savings,
                mr.implementation_effort,
                mr.status,
                r.owner_tag,
                r.application_tag,
                r.cost_center_tag,
                mr.created_at
            FROM mct_optimization_recommendations mr
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = mr.cloud_account_id
            LEFT JOIN mct_resources r
              ON r.resource_id = mr.resource_id
            WHERE ca.user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if cloud_account_id is not None:
            sql += " AND mr.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id
        sql += " ORDER BY mr.estimated_monthly_savings DESC, mr.created_at DESC"
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()
        return [
            {
                "recommendation_id": row[0],
                "cloud_account_id": row[1],
                "cloud_provider": row[2],
                "account_name": row[3],
                "resource_id": row[4],
                "resource_name": row[5],
                "recommendation_type": row[6],
                "recommendation_title": row[7],
                "recommendation_details": row[8].read() if hasattr(row[8], "read") else row[8],
                "estimated_monthly_savings": float(row[9] or 0),
                "implementation_effort": row[10],
                "status": row[11],
                "owner_tag": row[12],
                "application_tag": row[13],
                "cost_center_tag": row[14],
                "recommended_action": self._resolve_recommendation_action(row[6]),
                "action_owner": row[12] or row[13] or row[3],
                "created_at": row[15].isoformat() if row[15] else None,
            }
            for row in rows
        ]

    def _apply_dashboard_filters(
        self,
        account_rows: List[Dict[str, Any]],
        resource_rows: List[Dict[str, Any]],
        filters: Dict[str, Optional[str]],
    ) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        provider = (filters.get("provider") or "").strip().upper()
        region = (filters.get("region") or "").strip()
        environment = (filters.get("environment") or "").strip().lower()
        owner = (filters.get("owner") or "").strip().lower()
        application = (filters.get("application") or "").strip().lower()
        saved_view = (filters.get("saved_view") or "").strip().lower()

        base_accounts = [
            row for row in account_rows
            if not provider or row["cloud_provider"].upper() == provider
        ]
        base_account_ids = {row["cloud_account_id"] for row in base_accounts}
        base_resources = [
            row for row in resource_rows
            if row["cloud_account_id"] in base_account_ids
        ]

        filtered_resources = [
            row for row in base_resources
            if self._resource_matches_filters(
                row,
                region=region,
                environment=environment,
                owner=owner,
                application=application,
                saved_view=saved_view,
            )
        ]

        has_resource_scope = bool(region or environment or owner or application or saved_view in {"publicly-exposed", "idle-oci"})
        if has_resource_scope:
            filtered_account_ids = {row["cloud_account_id"] for row in filtered_resources}
        else:
            filtered_account_ids = base_account_ids

        filtered_accounts = [
            row for row in base_accounts
            if row["cloud_account_id"] in filtered_account_ids
        ]
        return filtered_accounts, filtered_resources

    def _resource_matches_filters(
        self,
        row: Dict[str, Any],
        *,
        region: str,
        environment: str,
        owner: str,
        application: str,
        saved_view: str,
    ) -> bool:
        if region and (row.get("region_code") or "") != region:
            return False
        if environment and (row.get("environment_tag") or "").lower() != environment:
            return False
        if owner and (row.get("owner_tag") or "").lower() != owner:
            return False
        if application and (row.get("application_tag") or "").lower() != application:
            return False
        if saved_view == "production-only" and (row.get("environment_tag") or "").lower() != "production":
            return False
        if saved_view == "publicly-exposed" and self.analytics_service.identify_public_exposure(row) is None:
            return False
        if saved_view == "idle-oci":
            return row.get("cloud_provider") == "OCI" and self.analytics_service.is_idle_resource(row)
        return True

    @staticmethod
    def _filter_account_rows_by_ids(
        rows: List[Dict[str, Any]],
        account_ids: set[int],
        *,
        key: str,
        include_null: bool = False,
    ) -> List[Dict[str, Any]]:
        return [
            row for row in rows
            if row.get(key) in account_ids or (include_null and row.get(key) is None)
        ]

    @staticmethod
    def _filter_cost_rows_by_accounts(
        rows: List[Dict[str, Any]],
        account_ids: set[int],
    ) -> List[Dict[str, Any]]:
        return [row for row in rows if row.get("cloud_account_id") in account_ids]

    @staticmethod
    def _filter_service_rows_by_accounts(
        rows: List[Dict[str, Any]],
        account_ids: set[int],
    ) -> List[Dict[str, Any]]:
        return [row for row in rows if row.get("cloud_account_id") in account_ids]

    @staticmethod
    def _filter_recommendation_rows(
        rows: List[Dict[str, Any]],
        account_ids: set[int],
        resource_ids: set[int],
    ) -> List[Dict[str, Any]]:
        return [
            row for row in rows
            if row.get("cloud_account_id") in account_ids
            and (row.get("resource_id") is None or row.get("resource_id") in resource_ids)
        ]

    def _normalize_recommendation_savings(
        self,
        recommendation_rows: List[Dict[str, Any]],
        monthly_account_cost_rows: List[Dict[str, Any]],
        service_comparison_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        if not recommendation_rows:
            return []

        current_month = self.analytics_service._latest_month_start(monthly_account_cost_rows, "month_start")  # type: ignore[attr-defined]
        account_monthly_costs = {
            row["cloud_account_id"]: float(row.get("total_cost") or 0)
            for row in monthly_account_cost_rows
            if row.get("month_start") == current_month
        }
        account_category_cost_index = self.analytics_service._build_account_category_cost_index(  # type: ignore[attr-defined]
            service_comparison_rows
        )

        normalized_rows = [dict(row) for row in recommendation_rows]
        savings_rows = [
            row
            for row in normalized_rows
            if (row.get("status") or "OPEN").upper() in {"OPEN", "ACCEPTED"}
            and float(row.get("estimated_monthly_savings") or 0) > 0
        ]
        if not savings_rows:
            return normalized_rows

        category_groups: Dict[tuple[int, str], List[Dict[str, Any]]] = {}
        for row in savings_rows:
            savings_category = self._resolve_recommendation_savings_category(row)
            if savings_category is None:
                continue
            category_groups.setdefault((int(row["cloud_account_id"]), savings_category), []).append(row)

        category_cap_ratios = {
            "COMPUTE": 0.35,
            "DATABASE": 0.30,
            "STORAGE": 0.50,
            "COMMITMENT": 0.18,
        }
        for (cloud_account_id, savings_category), group_rows in category_groups.items():
            if savings_category == "COMMITMENT":
                base_amount = account_monthly_costs.get(cloud_account_id, 0.0)
            else:
                base_amount = account_category_cost_index.get((cloud_account_id, savings_category), 0.0)

            cap_amount = round(float(base_amount or 0) * category_cap_ratios.get(savings_category, 0.25), 2)
            self._scale_recommendation_group_to_cap(group_rows, cap_amount)

        account_groups: Dict[int, List[Dict[str, Any]]] = {}
        for row in savings_rows:
            account_groups.setdefault(int(row["cloud_account_id"]), []).append(row)

        for cloud_account_id, group_rows in account_groups.items():
            account_monthly_cost = float(account_monthly_costs.get(cloud_account_id, 0) or 0)
            if account_monthly_cost <= 0:
                continue
            account_cap_amount = round(account_monthly_cost * 0.60, 2)
            self._scale_recommendation_group_to_cap(group_rows, account_cap_amount)

        for row in normalized_rows:
            if row.get("estimated_monthly_savings") is not None:
                row["estimated_monthly_savings"] = round(float(row.get("estimated_monthly_savings") or 0), 2)
        return normalized_rows

    @staticmethod
    def _scale_recommendation_group_to_cap(
        group_rows: List[Dict[str, Any]],
        cap_amount: float,
    ) -> None:
        if not group_rows:
            return
        current_total = sum(float(row.get("estimated_monthly_savings") or 0) for row in group_rows)
        if current_total <= 0:
            return
        if cap_amount <= 0:
            for row in group_rows:
                row["estimated_monthly_savings"] = 0.0
            return
        if current_total <= cap_amount:
            return

        scale_factor = cap_amount / current_total
        for row in group_rows:
            row["estimated_monthly_savings"] = round(
                float(row.get("estimated_monthly_savings") or 0) * scale_factor,
                2,
            )

    @staticmethod
    def _resolve_recommendation_savings_category(row: Dict[str, Any]) -> Optional[str]:
        recommendation_type = (row.get("recommendation_type") or "").strip().upper()
        if recommendation_type in {"RIGHTSIZE_COMPUTE", "OVERSIZED_COMPUTE"}:
            return "COMPUTE"
        if recommendation_type == "UNDERUSED_DATABASE":
            return "DATABASE"
        if recommendation_type == "STORAGE_CLEANUP":
            return "STORAGE"
        if recommendation_type == "COMMITMENT_PLANNING":
            return "COMMITMENT"
        return None

    async def _convert_monetary_rows_to_display_currency(
        self,
        rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        target_currency_code = settings.dashboard_display_currency_code
        source_currency_codes = sorted(
            {
                str(row.get("currency_code") or "USD").strip().upper()
                for row in rows
                if str(row.get("currency_code") or "USD").strip().upper() != target_currency_code
            }
        )

        conversion_rate_map: Dict[str, float] = {}
        if source_currency_codes:
            conversion_results = await asyncio.gather(
                *[
                    self.exchange_rate_service.get_conversion_rate(
                        source_currency_code=currency_code,
                        target_currency_code=target_currency_code,
                    )
                    for currency_code in source_currency_codes
                ],
                return_exceptions=True,
            )
            for currency_code, conversion_result in zip(source_currency_codes, conversion_results):
                if isinstance(conversion_result, Exception):
                    logger.warning(
                        "Dashboard currency conversion lookup failed for %s -> %s; keeping original rows.",
                        currency_code,
                        target_currency_code,
                    )
                    continue
                conversion_rate_map[currency_code] = float(conversion_result)

        return [
            self._convert_monetary_row_to_display_currency(row, conversion_rate_map, target_currency_code)
            for row in rows
        ]

    def _convert_monetary_row_to_display_currency(
        self,
        row: Dict[str, Any],
        conversion_rate_map: Dict[str, float],
        target_currency_code: str,
    ) -> Dict[str, Any]:
        normalized_row = dict(row)
        source_currency_code = str(normalized_row.get("currency_code") or "USD").strip().upper() or "USD"
        amount_fields = [
            field_name
            for field_name in ("total_cost", "configured_budget", "actual_cost")
            if field_name in normalized_row and normalized_row.get(field_name) is not None
        ]

        if not amount_fields:
            normalized_row["currency_code"] = target_currency_code
            return normalized_row

        if source_currency_code == target_currency_code:
            normalized_row["currency_code"] = target_currency_code
            return normalized_row

        rate_to_usd = conversion_rate_map.get(source_currency_code)
        if rate_to_usd is None or rate_to_usd <= 0:
            logger.warning(
                "Missing dashboard currency conversion rate for %s; keeping original currency on row %s",
                source_currency_code,
                {key: normalized_row.get(key) for key in ("cloud_account_id", "account_name", "service_name")},
            )
            return normalized_row

        for field_name in amount_fields:
            normalized_row[field_name] = round(float(normalized_row.get(field_name) or 0) * rate_to_usd, 4)

        normalized_row["source_currency_code"] = source_currency_code
        normalized_row["currency_code"] = target_currency_code
        normalized_row["conversion_rate_to_usd"] = rate_to_usd
        return normalized_row

    @staticmethod
    def _aggregate_total_cost_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        totals: Dict[str, float] = {}
        for row in rows:
            currency_code = row.get("currency_code") or "USD"
            totals[currency_code] = totals.get(currency_code, 0.0) + float(row.get("total_cost") or 0)
        return [
            {"currency_code": currency_code, "total_cost": round(total_cost, 4)}
            for currency_code, total_cost in sorted(totals.items())
        ]

    @staticmethod
    def _aggregate_cost_by_provider_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        totals: Dict[tuple, float] = {}
        for row in rows:
            key = (row.get("cloud_provider"), row.get("currency_code") or "USD")
            totals[key] = totals.get(key, 0.0) + float(row.get("total_cost") or 0)
        return [
            {"cloud_provider": key[0], "currency_code": key[1], "total_cost": round(total_cost, 4)}
            for key, total_cost in sorted(totals.items(), key=lambda item: (item[0][0] or "", item[0][1] or ""))
        ]

    @staticmethod
    def _aggregate_daily_cost_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        totals: Dict[tuple, float] = {}
        for row in rows:
            key = (row.get("usage_date"), row.get("currency_code") or "USD")
            totals[key] = totals.get(key, 0.0) + float(row.get("total_cost") or 0)
        return [
            {"usage_date": key[0], "currency_code": key[1], "total_cost": round(total_cost, 4)}
            for key, total_cost in sorted(totals.items(), key=lambda item: (item[0][0] or "", item[0][1] or ""))
        ]

    @staticmethod
    def _aggregate_monthly_cost_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        totals: Dict[tuple, float] = {}
        for row in rows:
            key = (row.get("month_start"), row.get("currency_code") or "USD")
            totals[key] = totals.get(key, 0.0) + float(row.get("total_cost") or 0)
        return [
            {"month_start": key[0], "currency_code": key[1], "total_cost": round(total_cost, 4)}
            for key, total_cost in sorted(totals.items(), key=lambda item: (item[0][0] or "", item[0][1] or ""))
        ]

    @staticmethod
    def _aggregate_top_costly_account_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        totals: Dict[tuple[int, str, str, str], float] = {}
        for row in rows:
            key = (
                int(row.get("cloud_account_id") or 0),
                str(row.get("cloud_provider") or ""),
                str(row.get("account_name") or ""),
                str(row.get("currency_code") or "USD"),
            )
            totals[key] = totals.get(key, 0.0) + float(row.get("total_cost") or 0)
        aggregated_rows = [
            {
                "cloud_account_id": key[0],
                "cloud_provider": key[1],
                "account_name": key[2],
                "currency_code": key[3],
                "total_cost": round(total_cost, 4),
            }
            for key, total_cost in totals.items()
        ]
        aggregated_rows.sort(key=lambda row: (-float(row["total_cost"]), row["account_name"].lower()))
        return aggregated_rows[:10]

    def _aggregate_top_costly_service_rows(self, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        totals: Dict[tuple[int, str, str, str, str, str], float] = {}
        for row in rows:
            key = (
                int(row.get("cloud_account_id") or 0),
                str(row.get("cloud_provider") or ""),
                str(row.get("account_name") or ""),
                str(self.analytics_service.resolve_cost_service_label(row)),
                str(row.get("canonical_service_category") or ""),
                str(row.get("currency_code") or "USD"),
            )
            totals[key] = totals.get(key, 0.0) + float(row.get("total_cost") or 0)
        aggregated_rows = [
            {
                "cloud_account_id": key[0],
                "cloud_provider": key[1],
                "account_name": key[2],
                "service_name": key[3],
                "canonical_service_category": key[4] or None,
                "currency_code": key[5],
                "total_cost": round(total_cost, 4),
            }
            for key, total_cost in totals.items()
        ]
        aggregated_rows.sort(
            key=lambda row: (
                -float(row["total_cost"]),
                row["service_name"].lower(),
                row["account_name"].lower(),
            )
        )
        return aggregated_rows[:10]

    def _build_resource_summary(
        self,
        account_rows: List[Dict[str, Any]],
        resource_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        provider_buckets: Dict[str, Dict[str, int]] = {}
        for account in account_rows:
            provider_buckets.setdefault(
                account["cloud_provider"],
                {"resource_count": 0, "compute_count": 0, "storage_count": 0, "network_count": 0},
            )
        for row in resource_rows:
            provider = row["cloud_provider"]
            bucket = provider_buckets.setdefault(
                provider,
                {"resource_count": 0, "compute_count": 0, "storage_count": 0, "network_count": 0},
            )
            bucket["resource_count"] += 1
            category = self.analytics_service.classify_resource(row)
            if category == "compute":
                bucket["compute_count"] += 1
            elif category == "storage":
                bucket["storage_count"] += 1
            elif category == "network":
                bucket["network_count"] += 1

        return [
            {
                "cloud_provider": provider,
                "resource_count": counts["resource_count"],
                "compute_count": counts["compute_count"],
                "storage_count": counts["storage_count"],
                "network_count": counts["network_count"],
            }
            for provider, counts in sorted(provider_buckets.items())
        ]

    @staticmethod
    def _extract_job_payload(payload: Any) -> Dict[str, Any]:
        if payload is None:
            return {}
        raw_payload = payload.read() if hasattr(payload, "read") else payload
        if not raw_payload:
            return {}
        try:
            parsed = json.loads(raw_payload)
        except Exception:
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def _derive_job_ui_status_from_payload(self, db_status: Any, payload_json: Dict[str, Any]) -> Optional[str]:
        if db_status is None:
            return None
        normalized_status = str(db_status).upper()
        final_status = str(payload_json.get("final_status", "")).upper()
        if normalized_status == "PENDING":
            return "QUEUED"
        if normalized_status == "RUNNING":
            return "RUNNING"
        if normalized_status == "COMPLETED" and final_status == "PARTIAL":
            return "PARTIAL_SUCCESS"
        if normalized_status == "COMPLETED":
            return "COMPLETED"
        if normalized_status == "FAILED":
            return "FAILED"
        return normalized_status

    def _extract_job_progress_from_payload(self, payload_json: Dict[str, Any]) -> Optional[int]:
        progress = payload_json.get("progress_percent")
        return int(progress) if progress is not None else None

    @staticmethod
    def _is_missing_optional_table_error(exc: oracledb.DatabaseError, table_names: set[str]) -> bool:
        message = str(exc).upper()
        return "ORA-00942" in message and any(table_name in message for table_name in table_names)

    @staticmethod
    def _resolve_recommendation_action(recommendation_type: str) -> str:
        normalized_type = (recommendation_type or "").upper()
        mapping = {
            "RIGHTSIZE_COMPUTE": "Resize compute shape",
            "OVERSIZED_COMPUTE": "Resize or schedule compute",
            "UNDERUSED_DATABASE": "Review DB shape",
            "STORAGE_CLEANUP": "Delete or tier storage",
            "FIX_OWNERSHIP_TAGS": "Apply governance tags",
            "REVIEW_PUBLIC_EXPOSURE": "Review and restrict public exposure",
        }
        return mapping.get(normalized_type, "Review recommendation")

    async def _fetch_account_security_rows(
        self,
        user_id: int,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                cloud_account_id,
                cloud_provider,
                account_name,
                account_identifier,
                tenant_identifier,
                region_code,
                credentials_ref,
                credentials_encrypted,
                status
            FROM mct_cloud_accounts
            WHERE user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if cloud_account_id is not None:
            sql += " AND cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        items: List[Dict[str, Any]] = []
        for row in rows:
            decrypted_credentials: Dict[str, Any] = {}
            try:
                decrypted_credentials = credential_cipher.decrypt(row[7])
            except Exception:
                decrypted_credentials = {}
            items.append(
                {
                    "cloud_account_id": row[0],
                    "cloud_provider": row[1],
                    "account_name": row[2],
                    "account_identifier": row[3],
                    "tenant_identifier": row[4],
                    "region_code": row[5],
                    "credentials_ref": row[6],
                    "status": row[8],
                    "decrypted_credentials": decrypted_credentials,
                }
            )
        return items

    async def _fetch_cost_freshness_rows(
        self,
        user_id: int,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                cd.cloud_account_id,
                MAX(cd.usage_date) AS last_cost_usage_date
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += " GROUP BY cd.cloud_account_id"

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "cloud_account_id": row[0],
                "last_cost_usage_date": row[1],
            }
            for row in rows
        ]

    async def _fetch_daily_cost_analytics_rows(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                TO_CHAR(TRUNC(cd.usage_date), 'YYYY-MM-DD') AS usage_date,
                cd.currency_code,
                cd.service_name,
                cd.canonical_service_category,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND TRUNC(cd.usage_date) >= TRUNC(:billing_period_start, 'MM')
              AND TRUNC(cd.usage_date) < ADD_MONTHS(TRUNC(:billing_period_start, 'MM'), 1)
              AND cd.cost_category = 'DAILY'
        """
        params: Dict[str, Any] = {
            "user_id": user_id,
            "billing_period_start": month_start,
        }
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id
        sql += """
            GROUP BY
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                TO_CHAR(TRUNC(cd.usage_date), 'YYYY-MM-DD'),
                cd.currency_code,
                cd.service_name,
                cd.canonical_service_category
            ORDER BY usage_date, ca.cloud_provider, ca.account_name
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "cloud_account_id": row[0],
                "cloud_provider": row[1],
                "account_name": row[2],
                "usage_date": row[3],
                "currency_code": row[4],
                "service_name": row[5],
                "canonical_service_category": row[6],
                "total_cost": float(row[7] or 0),
            }
            for row in rows
        ]

    async def _fetch_monthly_account_cost_rows(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                TO_CHAR(TRUNC(cd.billing_period_start, 'MM'), 'YYYY-MM-DD') AS month_start,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND TRUNC(cd.billing_period_start, 'MM') BETWEEN ADD_MONTHS(TRUNC(:billing_period_start, 'MM'), -5) AND TRUNC(:billing_period_start, 'MM')
              AND cd.cost_category = 'MONTHLY'
        """
        params: Dict[str, Any] = {
            "user_id": user_id,
            "billing_period_start": month_start,
        }
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id
        sql += """
            GROUP BY
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                TO_CHAR(TRUNC(cd.billing_period_start, 'MM'), 'YYYY-MM-DD'),
                cd.currency_code
            ORDER BY month_start, ca.cloud_provider, ca.account_name
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "cloud_account_id": row[0],
                "cloud_provider": row[1],
                "account_name": row[2],
                "month_start": row[3],
                "currency_code": row[4],
                "total_cost": float(row[5] or 0),
            }
            for row in rows
        ]

    async def _fetch_service_cost_comparison_rows(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                TO_CHAR(TRUNC(cd.billing_period_start, 'MM'), 'YYYY-MM-DD') AS month_start,
                cd.service_name,
                cd.canonical_service_category,
                cd.canonical_pricing_model,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_cost
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND TRUNC(cd.billing_period_start, 'MM') BETWEEN ADD_MONTHS(TRUNC(:billing_period_start, 'MM'), -1) AND TRUNC(:billing_period_start, 'MM')
              AND cd.cost_category = 'SERVICE'
        """
        params: Dict[str, Any] = {
            "user_id": user_id,
            "billing_period_start": month_start,
        }
        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id
        sql += """
            GROUP BY
                ca.cloud_account_id,
                ca.cloud_provider,
                ca.account_name,
                TO_CHAR(TRUNC(cd.billing_period_start, 'MM'), 'YYYY-MM-DD'),
                cd.service_name,
                cd.canonical_service_category,
                cd.canonical_pricing_model,
                cd.currency_code
            ORDER BY month_start, ca.cloud_provider, ca.account_name, total_cost DESC
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "cloud_account_id": row[0],
                "cloud_provider": row[1],
                "account_name": row[2],
                "month_start": row[3],
                "service_name": row[4],
                "canonical_service_category": row[5],
                "canonical_pricing_model": row[6],
                "currency_code": row[7],
                "total_cost": float(row[8] or 0),
            }
            for row in rows
        ]
