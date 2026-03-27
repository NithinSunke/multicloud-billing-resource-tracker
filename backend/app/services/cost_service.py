import asyncio
import json
import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import settings
from app.core.credentials_crypto import credential_cipher
from app.db.oracle import oracle_pool
from app.models.cost import CostData, MonthlyCostSummary
from app.services.audit_service import AuditService
from app.services.normalization_service import NormalizationService

logger = logging.getLogger(__name__)


class CostDiscoveryError(Exception):
    pass


class CostService:
    def __init__(self) -> None:
        self.audit_service = AuditService()

    async def discover_cost_data(
        self,
        cloud_account_id: int,
        user_id: Optional[int] = None,
        month_start: Optional[date] = None,
        actor_email: str = "SYSTEM",
    ) -> Dict[str, Any]:
        account = await self._get_cloud_account(cloud_account_id, user_id=user_id)
        if not account:
            raise ValueError("Cloud account not found")

        billing_period_start = (month_start or date.today()).replace(day=1)
        billing_period_end = self._month_end(billing_period_start)
        await self.audit_service.log_event(
            entity_name="MCT_CLOUD_ACCOUNTS",
            entity_key=str(account.cloud_account_id),
            action_name="TRIGGER_COST_SYNC",
            action_by=actor_email,
            action_notes=f"Triggered cost sync for {account.account_name}",
            context={
                "cloud_provider": account.cloud_provider,
                "billing_period_start": billing_period_start,
                "billing_period_end": billing_period_end,
            },
        )
        credentials = self._build_provider_credentials(
            account,
            credential_cipher.decrypt(account.credentials_encrypted),
        )

        try:
            daily_costs = await asyncio.wait_for(
                self._fetch_daily_costs_for_provider(
                    account=account,
                    credentials=credentials,
                    billing_period_start=billing_period_start,
                    billing_period_end=billing_period_end,
                ),
                timeout=settings.cost_discovery_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            message = f"Cost discovery timed out after {settings.cost_discovery_timeout_seconds} seconds."
            await self.audit_service.log_event(
                entity_name="MCT_CLOUD_ACCOUNTS",
                entity_key=str(account.cloud_account_id),
                action_name="FAIL_COST_SYNC",
                action_by=actor_email,
                action_notes="Cost sync timed out",
                context={
                    "cloud_provider": account.cloud_provider,
                    "billing_period_start": billing_period_start,
                    "error": message,
                },
            )
            raise TimeoutError(
                message
            ) from exc
        except Exception as exc:
            await self.audit_service.log_event(
                entity_name="MCT_CLOUD_ACCOUNTS",
                entity_key=str(account.cloud_account_id),
                action_name="FAIL_COST_SYNC",
                action_by=actor_email,
                action_notes="Cost sync failed",
                context={
                    "cloud_provider": account.cloud_provider,
                    "billing_period_start": billing_period_start,
                    "error": str(exc),
                },
            )
            raise

        all_rows = self._expand_cost_rollups(
            billing_period_start=billing_period_start,
            billing_period_end=billing_period_end,
            daily_costs=daily_costs,
        )
        await self._replace_cost_data(
            cloud_account_id=cloud_account_id,
            billing_period_start=billing_period_start,
            billing_period_end=billing_period_end,
            cost_rows=all_rows,
        )

        result = {
            "message": "Cost ingestion completed",
            "inserted_count": len(all_rows),
            "total_cost": round(sum(item["cost_amount"] for item in all_rows if item["cost_category"] == "DAILY"), 4),
            "billing_period_start": billing_period_start,
            "billing_period_end": billing_period_end,
        }
        await self.audit_service.log_event(
            entity_name="MCT_CLOUD_ACCOUNTS",
            entity_key=str(account.cloud_account_id),
            action_name="COMPLETE_COST_SYNC",
            action_by=actor_email,
            action_notes="Cost sync completed successfully",
            context={
                "cloud_provider": account.cloud_provider,
                "billing_period_start": billing_period_start,
                "billing_period_end": billing_period_end,
                "inserted_count": result["inserted_count"],
                "total_cost": result["total_cost"],
            },
        )
        return result

    async def list_cost_data(
        self,
        user_id: int,
        cloud_account_id: Optional[int] = None,
        month_start: Optional[date] = None,
    ) -> List[CostData]:
        sql = """
            SELECT
                cd.cost_data_id,
                cd.cloud_account_id,
                cd.resource_id,
                cd.billing_period_start,
                cd.billing_period_end,
                cd.usage_date,
                cd.service_name,
                cd.cost_category,
                cd.currency_code,
                cd.usage_quantity,
                cd.usage_unit,
                cd.cost_amount,
                cd.canonical_service_category,
                cd.canonical_pricing_model,
                cd.canonical_unit_family,
                cd.canonical_dimension_json,
                cd.raw_payload,
                cd.created_at
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}

        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        if month_start is not None:
            sql += " AND cd.billing_period_start = :billing_period_start"
            params["billing_period_start"] = month_start.replace(day=1)

        sql += " ORDER BY cd.usage_date DESC, cd.service_name ASC, cd.cost_data_id DESC"

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [CostData(*row) for row in rows]

    async def aggregate_monthly_cost(
        self,
        user_id: int,
        month_start: date,
        cloud_account_id: Optional[int] = None,
    ) -> List[MonthlyCostSummary]:
        sql = """
            SELECT
                ca.cloud_provider,
                ca.account_name,
                cd.service_name,
                cd.canonical_service_category,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_monthly_cost,
                SUM(cd.usage_quantity) AS total_usage_quantity
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE ca.user_id = :user_id
              AND cd.billing_period_start = :billing_period_start
              AND cd.cost_category = 'SERVICE'
        """
        params: Dict[str, Any] = {
            "user_id": user_id,
            "billing_period_start": month_start.replace(day=1),
        }

        if cloud_account_id is not None:
            sql += " AND cd.cloud_account_id = :cloud_account_id"
            params["cloud_account_id"] = cloud_account_id

        sql += """
            GROUP BY
                ca.cloud_provider,
                ca.account_name,
                cd.service_name,
                cd.canonical_service_category,
                cd.currency_code
            ORDER BY
                ca.cloud_provider,
                ca.account_name,
                cd.service_name
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [MonthlyCostSummary(*row) for row in rows]

    async def _get_cloud_account(self, cloud_account_id: int, user_id: Optional[int] = None):
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                params: Dict[str, Any] = {"cloud_account_id": cloud_account_id}
                sql = """
                    SELECT
                        cloud_account_id,
                        user_id,
                        cloud_provider,
                        account_name,
                        account_identifier,
                        tenant_identifier,
                        region_code,
                        credentials_ref,
                        credentials_encrypted,
                        credentials_algorithm,
                        status,
                        created_at,
                        updated_at
                    FROM mct_cloud_accounts
                    WHERE cloud_account_id = :cloud_account_id
                """
                if user_id is not None:
                    sql += " AND user_id = :user_id"
                    params["user_id"] = user_id

                await cursor.execute(sql, params)
                row = await cursor.fetchone()

        if row:
            from app.models.cloud_account import CloudAccount

            return CloudAccount(*row)
        return None

    async def _replace_cost_data(
        self,
        cloud_account_id: int,
        billing_period_start: date,
        billing_period_end: date,
        cost_rows: List[Dict[str, Any]],
    ) -> None:
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    DELETE FROM mct_cost_data
                    WHERE cloud_account_id = :cloud_account_id
                      AND billing_period_start = :billing_period_start
                      AND billing_period_end = :billing_period_end
                    """,
                    {
                        "cloud_account_id": cloud_account_id,
                        "billing_period_start": billing_period_start,
                        "billing_period_end": billing_period_end,
                    },
                )

            for row in cost_rows:
                await self._insert_cost_data(connection, cloud_account_id, row)

            await connection.commit()

    async def _insert_cost_data(self, connection, cloud_account_id: int, row: Dict[str, Any]) -> None:
        async with connection.cursor() as cursor:
            await cursor.execute(
                """
                BEGIN
                    mct_cost_pkg.insert_cost_data(
                        p_cloud_account_id     => :cloud_account_id,
                        p_resource_id          => :resource_id,
                        p_billing_period_start => :billing_period_start,
                        p_billing_period_end   => :billing_period_end,
                        p_usage_date           => :usage_date,
                        p_service_name         => :service_name,
                        p_cost_category        => :cost_category,
                        p_currency_code        => :currency_code,
                        p_usage_quantity       => :usage_quantity,
                        p_usage_unit           => :usage_unit,
                        p_cost_amount          => :cost_amount,
                        p_canonical_service_category => :canonical_service_category,
                        p_canonical_pricing_model    => :canonical_pricing_model,
                        p_canonical_unit_family      => :canonical_unit_family,
                        p_canonical_dimension_json   => :canonical_dimension_json,
                        p_raw_payload          => :raw_payload
                    );
                END;
                """,
                {
                    "cloud_account_id": cloud_account_id,
                    "resource_id": row.get("resource_id"),
                    "billing_period_start": row["billing_period_start"],
                    "billing_period_end": row["billing_period_end"],
                    "usage_date": row["usage_date"],
                    "service_name": row["service_name"],
                    "cost_category": row["cost_category"],
                    "currency_code": row["currency_code"],
                    "usage_quantity": row["usage_quantity"],
                    "usage_unit": row.get("usage_unit"),
                    "cost_amount": row["cost_amount"],
                    "canonical_service_category": row.get("canonical_service_category"),
                    "canonical_pricing_model": row.get("canonical_pricing_model"),
                    "canonical_unit_family": row.get("canonical_unit_family"),
                    "canonical_dimension_json": row.get("canonical_dimension_json"),
                    "raw_payload": row.get("raw_payload"),
                },
            )

    async def _fetch_daily_costs_for_provider(
        self,
        account,
        credentials: Dict[str, str],
        billing_period_start: date,
        billing_period_end: date,
    ) -> List[Dict[str, Any]]:
        if account.cloud_provider == "AWS":
            return await self._fetch_aws_daily_costs(account, credentials, billing_period_start, billing_period_end)
        if account.cloud_provider == "AZURE":
            return await self._fetch_azure_daily_costs(account, credentials, billing_period_start, billing_period_end)
        if account.cloud_provider == "GCP":
            return await self._fetch_gcp_daily_costs(account, credentials, billing_period_start, billing_period_end)
        if account.cloud_provider == "OCI":
            return await self._fetch_oci_daily_costs(account, credentials, billing_period_start, billing_period_end)
        raise CostDiscoveryError(f"Unsupported cloud provider: {account.cloud_provider}")

    async def _fetch_aws_daily_costs(
        self,
        account,
        credentials: Dict[str, str],
        billing_period_start: date,
        billing_period_end: date,
    ) -> List[Dict[str, Any]]:
        import boto3

        def fetch() -> List[Dict[str, Any]]:
            session = boto3.Session(
                aws_access_key_id=credentials.get("access_key_id"),
                aws_secret_access_key=credentials.get("secret_access_key"),
                region_name=credentials.get("region", "us-east-1"),
            )
            client = session.client("ce", region_name="us-east-1")
            next_token = None
            rows: List[Dict[str, Any]] = []
            request = {
                "TimePeriod": {
                    "Start": billing_period_start.isoformat(),
                    "End": (billing_period_end + timedelta(days=1)).isoformat(),
                },
                "Granularity": "DAILY",
                "Metrics": ["UnblendedCost", "UsageQuantity"],
                "GroupBy": [{"Type": "DIMENSION", "Key": "SERVICE"}],
            }

            while True:
                if next_token:
                    request["NextPageToken"] = next_token
                response = client.get_cost_and_usage(**request)
                for item in response.get("ResultsByTime", []):
                    usage_date = date.fromisoformat(item["TimePeriod"]["Start"])
                    for group in item.get("Groups", []):
                        metrics = group.get("Metrics", {})
                        cost_metric = metrics.get("UnblendedCost", {})
                        usage_metric = metrics.get("UsageQuantity", {})
                        rows.append(
                            self._build_daily_cost_row(
                                billing_period_start=billing_period_start,
                                billing_period_end=billing_period_end,
                                usage_date=usage_date,
                                cloud_provider=account.cloud_provider,
                                service_name=(group.get("Keys") or ["Unknown Service"])[0],
                                currency_code=cost_metric.get("Unit", "USD"),
                                usage_quantity=float(usage_metric.get("Amount", "0") or 0),
                                usage_unit=usage_metric.get("Unit"),
                                cost_amount=float(cost_metric.get("Amount", "0") or 0),
                                raw_payload={
                                    "provider": "AWS",
                                    "group": group,
                                    "time_period": item.get("TimePeriod", {}),
                                },
                            )
                        )
                next_token = response.get("NextPageToken")
                if not next_token:
                    break

            return rows

        return await asyncio.to_thread(fetch)

    async def _fetch_azure_daily_costs(
        self,
        account,
        credentials: Dict[str, str],
        billing_period_start: date,
        billing_period_end: date,
    ) -> List[Dict[str, Any]]:
        from azure.identity import ClientSecretCredential

        credential = ClientSecretCredential(
            tenant_id=credentials.get("tenant_id"),
            client_id=credentials.get("client_id"),
            client_secret=credentials.get("client_secret"),
        )
        token = credential.get_token("https://management.azure.com/.default").token
        subscription_id = credentials.get("subscription_id") or account.account_identifier
        url = (
            f"https://management.azure.com/subscriptions/{subscription_id}"
            "/providers/Microsoft.CostManagement/query?api-version=2025-03-01"
        )
        payload = {
            "type": "Usage",
            "timeframe": "Custom",
            "timePeriod": {
                "from": f"{billing_period_start.isoformat()}T00:00:00+00:00",
                "to": f"{(billing_period_end + timedelta(days=1)).isoformat()}T00:00:00+00:00",
            },
            "dataset": {
                "granularity": "Daily",
                "aggregation": {
                    "totalCost": {"name": "PreTaxCost", "function": "Sum"},
                    "totalUsage": {"name": "UsageQuantity", "function": "Sum"},
                },
                "grouping": [{"type": "Dimension", "name": "ServiceName"}],
            },
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        properties = data.get("properties", {})
        columns = [column["name"] for column in properties.get("columns", [])]
        rows: List[Dict[str, Any]] = []
        for row in properties.get("rows", []):
            record = dict(zip(columns, row))
            service_name = (
                record.get("ServiceName")
                or record.get("ResourceType")
                or record.get("MeterCategory")
                or "Unknown Azure Service"
            )
            rows.append(
                self._build_daily_cost_row(
                    billing_period_start=billing_period_start,
                    billing_period_end=billing_period_end,
                    usage_date=self._parse_azure_usage_date(record.get("UsageDate")),
                    cloud_provider=account.cloud_provider,
                    service_name=service_name,
                    currency_code=record.get("Currency", "USD"),
                    usage_quantity=float(record.get("UsageQuantity") or 0),
                    usage_unit=record.get("UsageUnit"),
                    cost_amount=float(record.get("PreTaxCost") or 0),
                    raw_payload={"provider": "AZURE", "row": record},
                )
            )
        return rows

    async def _fetch_gcp_daily_costs(
        self,
        account,
        credentials: Dict[str, str],
        billing_period_start: date,
        billing_period_end: date,
    ) -> List[Dict[str, Any]]:
        from google.auth.transport.requests import Request as GoogleAuthRequest
        from google.oauth2 import service_account
        import requests

        def fetch() -> List[Dict[str, Any]]:
            dataset = credentials.get("billing_dataset") or credentials.get("dataset_id")
            table = credentials.get("billing_table")
            project_id = credentials.get("billing_project_id") or credentials.get("project_id") or account.account_identifier
            location = credentials.get("bigquery_location")

            if not dataset or not table:
                raise CostDiscoveryError(
                    "GCP cost discovery requires billing_dataset (or dataset_id) and billing_table in credentials."
                )

            creds_dict = {
                "type": "service_account",
                "project_id": credentials.get("project_id") or account.account_identifier,
                "private_key_id": credentials.get("private_key_id"),
                "private_key": self._normalize_multiline_secret(credentials.get("private_key")),
                "client_email": credentials.get("client_email"),
                "client_id": credentials.get("client_id"),
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
                "client_x509_cert_url": credentials.get("client_x509_cert_url"),
            }
            google_credentials = service_account.Credentials.from_service_account_info(
                creds_dict,
                scopes=[
                    "https://www.googleapis.com/auth/bigquery",
                    "https://www.googleapis.com/auth/cloud-platform",
                ],
            )
            google_credentials.refresh(GoogleAuthRequest())

            sql = f"""
                SELECT
                    DATE(usage_start_time) AS usage_date,
                    service.description AS service_name,
                    currency AS currency_code,
                    SUM(cost) AS cost_amount,
                    SUM(COALESCE(usage.amount, 0)) AS usage_quantity,
                    ANY_VALUE(usage.unit) AS usage_unit
                FROM `{project_id}.{dataset}.{table}`
                WHERE DATE(usage_start_time) >= @start_date
                  AND DATE(usage_start_time) < @end_date
                GROUP BY usage_date, service_name, currency_code
                ORDER BY usage_date, service_name
            """
            body: Dict[str, Any] = {
                "query": sql,
                "useLegacySql": False,
                "parameterMode": "NAMED",
                "queryParameters": [
                    {
                        "name": "start_date",
                        "parameterType": {"type": "DATE"},
                        "parameterValue": {"value": billing_period_start.isoformat()},
                    },
                    {
                        "name": "end_date",
                        "parameterType": {"type": "DATE"},
                        "parameterValue": {"value": (billing_period_end + timedelta(days=1)).isoformat()},
                    },
                ],
                "timeoutMs": 120000,
            }
            if location:
                body["location"] = location

            response = requests.post(
                f"https://bigquery.googleapis.com/bigquery/v2/projects/{project_id}/queries",
                headers={
                    "Authorization": f"Bearer {google_credentials.token}",
                    "Content-Type": "application/json",
                },
                json=body,
                timeout=120,
            )
            response.raise_for_status()
            payload = response.json()

            if payload.get("errors"):
                raise CostDiscoveryError(f"GCP billing export query failed. {payload['errors'][0].get('message')}")

            fields = [field["name"] for field in payload.get("schema", {}).get("fields", [])]
            rows: List[Dict[str, Any]] = []
            for row in payload.get("rows", []):
                values = [field.get("v") for field in row.get("f", [])]
                record = dict(zip(fields, values))
                rows.append(
                    self._build_daily_cost_row(
                        billing_period_start=billing_period_start,
                        billing_period_end=billing_period_end,
                        usage_date=date.fromisoformat(record["usage_date"]),
                        cloud_provider=account.cloud_provider,
                        service_name=record.get("service_name") or "Unknown GCP Service",
                        currency_code=record.get("currency_code") or "USD",
                        usage_quantity=float(record.get("usage_quantity") or 0),
                        usage_unit=record.get("usage_unit"),
                        cost_amount=float(record.get("cost_amount") or 0),
                        raw_payload={"provider": "GCP", "row": record},
                    )
                )
            return rows

        return await asyncio.to_thread(fetch)

    async def _fetch_oci_daily_costs(
        self,
        account,
        credentials: Dict[str, str],
        billing_period_start: date,
        billing_period_end: date,
    ) -> List[Dict[str, Any]]:
        from oci import usage_api
        from oci.usage_api import models

        def fetch() -> List[Dict[str, Any]]:
            oci_config = {
                "user": credentials.get("user_ocid"),
                "key_content": self._normalize_multiline_secret(credentials.get("private_key")),
                "fingerprint": credentials.get("fingerprint"),
                "tenancy": credentials.get("tenancy_ocid"),
                "region": credentials.get("region") or account.region_code or "us-ashburn-1",
            }

            client = usage_api.UsageapiClient(oci_config)
            request = models.RequestSummarizedUsagesDetails(
                tenant_id=credentials.get("tenancy_ocid"),
                time_usage_started=datetime.combine(billing_period_start, time.min, tzinfo=timezone.utc),
                time_usage_ended=datetime.combine(billing_period_end + timedelta(days=1), time.min, tzinfo=timezone.utc),
                granularity="DAILY",
                is_aggregate_by_time=False,
                query_type="COST",
                group_by=["service"],
            )
            response = client.request_summarized_usages(request)

            rows: List[Dict[str, Any]] = []
            for item in getattr(response.data, "items", []) or []:
                usage_start = getattr(item, "time_usage_started", None)
                usage_date = usage_start.date() if usage_start is not None else billing_period_start
                rows.append(
                    self._build_daily_cost_row(
                        billing_period_start=billing_period_start,
                        billing_period_end=billing_period_end,
                        usage_date=usage_date,
                        cloud_provider=account.cloud_provider,
                        service_name=getattr(item, "service", None) or "OCI Service",
                        currency_code=getattr(item, "currency", None) or "USD",
                        usage_quantity=float(getattr(item, "computed_quantity", 0) or 0),
                        usage_unit=getattr(item, "unit", None),
                        cost_amount=float(getattr(item, "computed_amount", 0) or 0),
                        raw_payload={
                            "provider": "OCI",
                            "service": getattr(item, "service", None),
                            "computed_amount": getattr(item, "computed_amount", None),
                            "computed_quantity": getattr(item, "computed_quantity", None),
                            "currency": getattr(item, "currency", None),
                        },
                    )
                )
            return rows

        return await asyncio.to_thread(fetch)

    def _expand_cost_rollups(
        self,
        billing_period_start: date,
        billing_period_end: date,
        daily_costs: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        rows = [dict(item) for item in daily_costs]

        service_totals: Dict[Tuple[str, str], Dict[str, Any]] = {}
        monthly_totals: Dict[str, Dict[str, Any]] = {}

        for item in daily_costs:
            service_key = (item["service_name"], item["currency_code"])
            if service_key not in service_totals:
                service_totals[service_key] = self._build_cost_row(
                    billing_period_start=billing_period_start,
                    billing_period_end=billing_period_end,
                    usage_date=billing_period_start,
                    cloud_provider=item.get("canonical_cloud_provider", "UNKNOWN"),
                    service_name=item["service_name"],
                    cost_category="SERVICE",
                    currency_code=item["currency_code"],
                    usage_quantity=0,
                    usage_unit=item.get("usage_unit"),
                    cost_amount=0,
                    raw_payload={"derived_from": "DAILY"},
                )

            service_totals[service_key]["usage_quantity"] += item["usage_quantity"]
            service_totals[service_key]["cost_amount"] += item["cost_amount"]

            monthly_key = item["currency_code"]
            if monthly_key not in monthly_totals:
                monthly_totals[monthly_key] = self._build_cost_row(
                    billing_period_start=billing_period_start,
                    billing_period_end=billing_period_end,
                    usage_date=billing_period_start,
                    cloud_provider=item.get("canonical_cloud_provider", "UNKNOWN"),
                    service_name="ALL_SERVICES",
                    cost_category="MONTHLY",
                    currency_code=item["currency_code"],
                    usage_quantity=0,
                    usage_unit=item.get("usage_unit"),
                    cost_amount=0,
                    raw_payload={"derived_from": "DAILY"},
                )

            monthly_totals[monthly_key]["usage_quantity"] += item["usage_quantity"]
            monthly_totals[monthly_key]["cost_amount"] += item["cost_amount"]

        rows.extend(self._finalize_cost_rows(service_totals.values()))
        rows.extend(self._finalize_cost_rows(monthly_totals.values()))
        return self._finalize_cost_rows(rows)

    @staticmethod
    def _finalize_cost_rows(rows) -> List[Dict[str, Any]]:
        finalized = []
        for row in rows:
            row["usage_quantity"] = round(float(row["usage_quantity"]), 4)
            row["cost_amount"] = round(float(row["cost_amount"]), 4)
            if row.get("raw_payload") is not None and not isinstance(row["raw_payload"], str):
                row["raw_payload"] = json.dumps(row["raw_payload"], default=str, sort_keys=True)
            finalized.append(row)
        return finalized

    @staticmethod
    def _build_cost_row(
        billing_period_start: date,
        billing_period_end: date,
        usage_date: date,
        cloud_provider: str,
        service_name: str,
        cost_category: str,
        currency_code: str,
        usage_quantity: float,
        usage_unit: Optional[str],
        cost_amount: float,
        raw_payload: Optional[Any],
        resource_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        canonical_values = NormalizationService.normalize_cost(
            cloud_provider=cloud_provider,
            service_name=service_name,
            usage_unit=usage_unit,
            raw_payload=raw_payload,
            cost_category=cost_category,
        )
        return {
            "resource_id": resource_id,
            "canonical_cloud_provider": cloud_provider,
            "billing_period_start": billing_period_start,
            "billing_period_end": billing_period_end,
            "usage_date": usage_date,
            "service_name": service_name,
            "cost_category": cost_category,
            "currency_code": currency_code,
            "usage_quantity": usage_quantity,
            "usage_unit": usage_unit,
            "cost_amount": cost_amount,
            "canonical_service_category": canonical_values["canonical_service_category"],
            "canonical_pricing_model": canonical_values["canonical_pricing_model"],
            "canonical_unit_family": canonical_values["canonical_unit_family"],
            "canonical_dimension_json": canonical_values["canonical_dimension_json"],
            "raw_payload": raw_payload,
        }

    def _build_daily_cost_row(
        self,
        billing_period_start: date,
        billing_period_end: date,
        usage_date: date,
        cloud_provider: str,
        service_name: str,
        currency_code: str,
        usage_quantity: float,
        usage_unit: Optional[str],
        cost_amount: float,
        raw_payload: Optional[Any],
    ) -> Dict[str, Any]:
        return self._build_cost_row(
            billing_period_start=billing_period_start,
            billing_period_end=billing_period_end,
            usage_date=usage_date,
            cloud_provider=cloud_provider,
            service_name=service_name,
            cost_category="DAILY",
            currency_code=currency_code,
            usage_quantity=usage_quantity,
            usage_unit=usage_unit,
            cost_amount=cost_amount,
            raw_payload=raw_payload,
        )

    @staticmethod
    def _build_provider_credentials(account, decrypted_credentials: Dict[str, str]) -> Dict[str, str]:
        credentials = dict(decrypted_credentials)

        if account.cloud_provider == "AZURE":
            credentials.setdefault("subscription_id", account.account_identifier)
            if account.tenant_identifier:
                credentials.setdefault("tenant_id", account.tenant_identifier)
            if account.region_code:
                credentials.setdefault("region", account.region_code)
        elif account.cloud_provider == "GCP":
            credentials.setdefault("project_id", account.account_identifier)
            if account.tenant_identifier:
                credentials.setdefault("client_email", account.tenant_identifier)
            if account.region_code:
                credentials.setdefault("bigquery_location", account.region_code)
        elif account.cloud_provider == "OCI":
            credentials.setdefault("tenancy_ocid", account.account_identifier)
            if account.tenant_identifier:
                credentials.setdefault("user_ocid", account.tenant_identifier)
            if account.region_code:
                credentials.setdefault("region", account.region_code)
        elif account.cloud_provider == "AWS" and account.region_code:
            credentials.setdefault("region", account.region_code)

        return credentials

    @staticmethod
    def _month_end(month_start: date) -> date:
        return (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)

    @staticmethod
    def _parse_azure_usage_date(value: Any) -> date:
        if value is None:
            raise CostDiscoveryError("Azure response did not include UsageDate.")
        return datetime.strptime(str(value), "%Y%m%d").date()

    @staticmethod
    def _normalize_multiline_secret(value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.replace("\\n", "\n")
