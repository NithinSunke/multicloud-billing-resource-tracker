import asyncio
import hashlib
import ipaddress
import json
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.core.config import settings
from app.core.credentials_crypto import credential_cipher
from app.db.oracle import oracle_pool
from app.models.resource import Resource
from app.services.audit_service import AuditService
from app.services.normalization_service import NormalizationService

logger = logging.getLogger(__name__)


class ResourceDiscoveryError(Exception):
    pass


class ResourceService:
    def __init__(self) -> None:
        self.audit_service = AuditService()

    async def discover_resources(
        self,
        cloud_account_id: int,
        user_id: Optional[int] = None,
        actor_email: str = "SYSTEM",
        progress_callback: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        account = await self._get_cloud_account(cloud_account_id, user_id=user_id)
        if not account:
            raise ValueError("Cloud account not found")

        await self._publish_progress(
            progress_callback,
            progress_percent=10,
            current_step="Account validated",
            message=f"Validated {account.cloud_provider} account {account.account_name}.",
        )

        run_id = await self._create_discovery_run(account)
        await self._publish_progress(
            progress_callback,
            progress_percent=15,
            current_step="Discovery run created",
            run_id=run_id if run_id > 0 else None,
            message=(
                f"Created discovery run #{run_id}."
                if run_id > 0
                else "Discovery run tracking unavailable. Continuing with discovery."
            ),
        )
        await self.audit_service.log_event(
            entity_name="MCT_CLOUD_ACCOUNTS",
            entity_key=str(account.cloud_account_id),
            action_name="TRIGGER_RESOURCE_DISCOVERY",
            action_by=actor_email,
            action_notes=f"Triggered resource discovery for {account.account_name}",
            context={
                "cloud_provider": account.cloud_provider,
                "run_id": run_id,
            },
        )

        credentials = self._build_provider_credentials(
            account,
            credential_cipher.decrypt(account.credentials_encrypted),
        )
        await self._publish_progress(
            progress_callback,
            progress_percent=20,
            current_step="Credentials loaded",
            run_id=run_id if run_id > 0 else None,
            message=f"Loaded encrypted credentials for {account.cloud_provider} discovery.",
        )

        try:
            if account.cloud_provider == "OCI":
                result = await self._discover_oci_resources_incremental(
                    account,
                    credentials,
                    run_id,
                    progress_callback=progress_callback,
                )
                await self._complete_discovery_run(
                    run_id,
                    result["status"],
                    result["resource_count"],
                    result.get("errors", []),
                )
                await self.audit_service.log_event(
                    entity_name="MCT_CLOUD_ACCOUNTS",
                    entity_key=str(account.cloud_account_id),
                    action_name="COMPLETE_RESOURCE_DISCOVERY",
                    action_by=actor_email,
                    action_notes=result["message"],
                    context={
                        "run_id": run_id,
                        "status": result["status"],
                        "resource_count": result["resource_count"],
                        "errors": result.get("errors", []),
                    },
                )
                await self._publish_progress(
                    progress_callback,
                    progress_percent=100,
                    current_step="Discovery finished",
                    message=result["message"],
                    run_id=run_id if run_id > 0 else None,
                    resource_count=result["resource_count"],
                    errors=result.get("errors", []),
                )
                return result

            await self._publish_progress(
                progress_callback,
                progress_percent=25,
                current_step=f"{account.cloud_provider} discovery in progress",
                run_id=run_id if run_id > 0 else None,
                message=f"Fetching provider inventory from {account.cloud_provider}.",
            )
            resources = await asyncio.wait_for(
                self._fetch_resources_for_provider(account, credentials),
                timeout=settings.resource_discovery_timeout_seconds,
            )
            await self._publish_progress(
                progress_callback,
                progress_percent=80,
                current_step="Provider inventory collected",
                run_id=run_id if run_id > 0 else None,
                resource_count=len(resources),
                message=f"Fetched {len(resources)} resources from {account.cloud_provider}.",
            )
        except asyncio.TimeoutError as exc:
            logger.error(
                "Resource discovery timed out for cloud_account_id=%s provider=%s after %s seconds",
                account.cloud_account_id,
                account.cloud_provider,
                settings.resource_discovery_timeout_seconds,
            )
            timeout_message = (
                f"Resource discovery timed out after {settings.resource_discovery_timeout_seconds} seconds. "
                "Check credentials, provider connectivity, and try again."
            )
            await self._complete_discovery_run(run_id, "FAILED", 0, [timeout_message])
            await self.audit_service.log_event(
                entity_name="MCT_CLOUD_ACCOUNTS",
                entity_key=str(account.cloud_account_id),
                action_name="FAIL_RESOURCE_DISCOVERY",
                action_by=actor_email,
                action_notes="Resource discovery timed out",
                context={
                    "run_id": run_id,
                    "cloud_provider": account.cloud_provider,
                    "error": timeout_message,
                },
            )
            await self._publish_progress(
                progress_callback,
                progress_percent=100,
                current_step="Discovery failed",
                run_id=run_id if run_id > 0 else None,
                message=timeout_message,
                errors=[timeout_message],
                level="ERROR",
            )
            raise TimeoutError(
                timeout_message
            ) from exc
        except Exception as exc:
            await self._complete_discovery_run(run_id, "FAILED", 0, [str(exc)])
            await self.audit_service.log_event(
                entity_name="MCT_CLOUD_ACCOUNTS",
                entity_key=str(account.cloud_account_id),
                action_name="FAIL_RESOURCE_DISCOVERY",
                action_by=actor_email,
                action_notes="Resource discovery failed",
                context={
                    "run_id": run_id,
                    "cloud_provider": account.cloud_provider,
                    "error": str(exc),
                },
            )
            await self._publish_progress(
                progress_callback,
                progress_percent=100,
                current_step="Discovery failed",
                run_id=run_id if run_id > 0 else None,
                message=str(exc),
                errors=[str(exc)],
                level="ERROR",
            )
            raise

        await self._publish_progress(
            progress_callback,
            progress_percent=90,
            current_step="Persisting resources",
            run_id=run_id if run_id > 0 else None,
            resource_count=len(resources),
            message=f"Persisting {len(resources)} discovered resources into Oracle.",
        )
        await self._replace_resources(
            account.cloud_account_id,
            account.cloud_provider,
            resources,
            run_id,
        )
        await self._complete_discovery_run(run_id, "SUCCESS", len(resources), [])
        result = {
            "message": "Resource discovery completed",
            "resource_count": len(resources),
            "run_id": run_id,
            "status": "SUCCESS",
            "errors": [],
        }
        await self._publish_progress(
            progress_callback,
            progress_percent=100,
            current_step="Discovery finished",
            run_id=run_id if run_id > 0 else None,
            resource_count=len(resources),
            message=f"Discovery completed successfully with {len(resources)} resources.",
        )
        await self.audit_service.log_event(
            entity_name="MCT_CLOUD_ACCOUNTS",
            entity_key=str(account.cloud_account_id),
            action_name="COMPLETE_RESOURCE_DISCOVERY",
            action_by=actor_email,
            action_notes="Resource discovery completed successfully",
            context={
                "run_id": run_id,
                "status": "SUCCESS",
                "resource_count": len(resources),
            },
        )
        return result

    async def _discover_oci_resources_incremental(
        self,
        account,
        credentials: Dict[str, str],
        run_id: int,
        progress_callback: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        issues: List[str] = []
        partial_failures: List[Dict[str, Any]] = []
        seen_resource_keys = set()
        total_inserted = 0
        successful_regions = 0
        replaced_existing = False
        region_timeout_seconds = max(
            120,
            settings.resource_discovery_timeout_seconds,
            settings.oci_region_discovery_timeout_seconds,
        )
        inserted_resource_map: Dict[str, int] = {}
        inserted_resources: List[Dict[str, Any]] = []

        try:
            subscribed_regions = await asyncio.to_thread(
                self._load_oci_subscribed_regions,
                account,
                credentials,
            )
            await self._publish_progress(
                progress_callback,
                progress_percent=25,
                current_step="OCI regions loaded",
                run_id=run_id if run_id > 0 else None,
                message=f"Loaded {len(subscribed_regions)} subscribed OCI regions.",
            )
        except Exception as exc:
            raise ResourceDiscoveryError(f"OCI identity discovery failed. {exc}") from exc

        async with oracle_pool.connection() as connection:
            total_regions = max(len(subscribed_regions), 1)
            for index, region_name in enumerate(subscribed_regions, start=1):
                progress_base = 25 + int((index - 1) / total_regions * 55)
                await self._publish_progress(
                    progress_callback,
                    progress_percent=progress_base,
                    current_step=f"Discovering region {region_name}",
                    run_id=run_id if run_id > 0 else None,
                    resource_count=total_inserted,
                    message=f"Discovering OCI resources in region {region_name}.",
                )
                try:
                    regional_resources = await asyncio.wait_for(
                        asyncio.to_thread(
                            self._fetch_oci_region_resources,
                            account,
                            credentials,
                            region_name,
                        ),
                        timeout=region_timeout_seconds,
                    )
                    successful_regions += 1
                except asyncio.TimeoutError:
                    logger.warning(
                        "OCI region discovery timed out for account %s in region %s after %s seconds",
                        account.cloud_account_id,
                        region_name,
                        region_timeout_seconds,
                    )
                    issue_message = f"Region timeout ({region_name})"
                    issues.append(issue_message)
                    partial_failure = {
                        "scope_type": "region",
                        "scope_name": region_name,
                        "status": "FAILED",
                        "message": issue_message,
                    }
                    partial_failures.append(partial_failure)
                    await self._publish_progress(
                        progress_callback,
                        progress_percent=progress_base,
                        current_step=f"Region timeout {region_name}",
                        run_id=run_id if run_id > 0 else None,
                        resource_count=total_inserted,
                        message=issue_message,
                        partial_failure=partial_failure,
                        errors=[issue_message],
                        level="WARNING",
                    )
                    continue
                except Exception as exc:
                    logger.warning(
                        "OCI region discovery failed for account %s in region %s: %s",
                        account.cloud_account_id,
                        region_name,
                        exc,
                    )
                    issue_message = f"Region failure ({region_name}): {exc}"
                    issues.append(issue_message)
                    partial_failure = {
                        "scope_type": "region",
                        "scope_name": region_name,
                        "status": "FAILED",
                        "message": str(exc),
                    }
                    partial_failures.append(partial_failure)
                    await self._publish_progress(
                        progress_callback,
                        progress_percent=progress_base,
                        current_step=f"Region failed {region_name}",
                        run_id=run_id if run_id > 0 else None,
                        resource_count=total_inserted,
                        message=issue_message,
                        partial_failure=partial_failure,
                        errors=[issue_message],
                        level="WARNING",
                    )
                    continue

                deduped_resources: List[Dict[str, Any]] = []
                for resource in regional_resources:
                    resource_key = (
                        resource["resource_type"],
                        resource["resource_identifier"],
                        resource.get("region_code"),
                    )
                    if resource_key in seen_resource_keys:
                        continue
                    seen_resource_keys.add(resource_key)
                    deduped_resources.append(resource)

                if not deduped_resources:
                    continue

                if not replaced_existing:
                    await self._delete_existing_account_resources(connection, account.cloud_account_id)
                    await connection.commit()
                    replaced_existing = True

                for resource in deduped_resources:
                    resource_id = await self._insert_resource(connection, account.cloud_account_id, resource)
                    inserted_resource_map[resource["resource_identifier"]] = resource_id
                    inserted_resources.append({**resource, "resource_id": resource_id})
                    await self._persist_resource_artifacts(
                        connection,
                        run_id,
                        account.cloud_account_id,
                        account.cloud_provider,
                        resource_id,
                        resource,
                    )
                await connection.commit()
                total_inserted += len(deduped_resources)
                await self._publish_progress(
                    progress_callback,
                    progress_percent=25 + int(index / total_regions * 55),
                    current_step=f"Region completed {region_name}",
                    run_id=run_id if run_id > 0 else None,
                    resource_count=total_inserted,
                    message=f"Region {region_name} completed with {len(deduped_resources)} new resources.",
                )

            if inserted_resources:
                try:
                    await self._insert_resource_relationships(
                        connection,
                        account.cloud_account_id,
                        inserted_resources,
                        inserted_resource_map,
                    )
                except Exception as exc:
                    logger.warning(
                        "Unable to persist OCI resource relationships for account %s: %s",
                        account.cloud_account_id,
                        exc,
                    )
                await connection.commit()

        if total_inserted > 0:
            return {
                "message": "Resource discovery completed" if not issues else "Resource discovery completed with partial errors",
                "resource_count": total_inserted,
                "run_id": run_id,
                "status": "SUCCESS" if not issues else "PARTIAL",
                "errors": issues,
                "partial_failures": partial_failures,
            }

        if successful_regions > 0 and not issues:
            async with oracle_pool.connection() as connection:
                await self._delete_existing_account_resources(connection, account.cloud_account_id)
                await connection.commit()
            return {
                "message": "Resource discovery completed",
                "resource_count": 0,
                "run_id": run_id,
                "status": "SUCCESS",
                "errors": [],
                "partial_failures": [],
            }

        raise ResourceDiscoveryError(self._format_provider_issues("OCI", issues or ["No resources discovered"]))

    async def _publish_progress(
        self,
        progress_callback: Optional[Callable[[Dict[str, Any]], Awaitable[None]]],
        **event: Any,
    ) -> None:
        if progress_callback is None:
            return
        await progress_callback(event)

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
                credentials.setdefault("region", account.region_code)
        elif account.cloud_provider == "OCI":
            credentials.setdefault("tenancy_ocid", account.account_identifier)
            if account.tenant_identifier:
                credentials.setdefault("user_ocid", account.tenant_identifier)
            if account.region_code:
                credentials.setdefault("region", account.region_code)
        elif account.cloud_provider == "AWS" and account.region_code:
            credentials.setdefault("region", account.region_code)

        return credentials

    async def list_resources(
        self,
        user_id: int,
        cloud_account_id: Optional[int] = None,
    ) -> List[Resource]:
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                if cloud_account_id is not None:
                    await cursor.execute(
                        """
                        SELECT
                            r.resource_id,
                            r.cloud_account_id,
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
                            r.created_at,
                            r.updated_at
                        FROM mct_resources r
                        JOIN mct_cloud_accounts ca
                          ON ca.cloud_account_id = r.cloud_account_id
                        WHERE ca.user_id = :user_id
                          AND r.cloud_account_id = :cloud_account_id
                        ORDER BY r.updated_at DESC, r.resource_id DESC
                        """,
                        {
                            "user_id": user_id,
                            "cloud_account_id": cloud_account_id,
                        },
                    )
                else:
                    await cursor.execute(
                        """
                        SELECT
                            r.resource_id,
                            r.cloud_account_id,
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
                            r.created_at,
                            r.updated_at
                        FROM mct_resources r
                        JOIN mct_cloud_accounts ca
                          ON ca.cloud_account_id = r.cloud_account_id
                        WHERE ca.user_id = :user_id
                        ORDER BY r.updated_at DESC, r.resource_id DESC
                        """,
                        {"user_id": user_id},
                    )
                rows = await cursor.fetchall()

        return [self._to_model(row) for row in rows]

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

    async def _replace_resources(
        self,
        cloud_account_id: int,
        cloud_provider: str,
        resources: List[Dict[str, Any]],
        run_id: int,
    ) -> None:
        async with oracle_pool.connection() as connection:
            await self._delete_existing_account_resources(connection, cloud_account_id)

            inserted_resource_map: Dict[str, int] = {}
            inserted_resources: List[Dict[str, Any]] = []
            for resource in resources:
                resource_id = await self._insert_resource(connection, cloud_account_id, resource)
                inserted_resource_map[resource["resource_identifier"]] = resource_id
                inserted_resources.append({**resource, "resource_id": resource_id})
                await self._persist_resource_artifacts(
                    connection,
                    run_id,
                    cloud_account_id,
                    cloud_provider,
                    resource_id,
                    resource,
                )

            try:
                await self._insert_resource_relationships(
                    connection,
                    cloud_account_id,
                    inserted_resources,
                    inserted_resource_map,
                )
            except Exception as exc:
                logger.warning("Unable to persist resource relationships for account %s: %s", cloud_account_id, exc)

            await connection.commit()

    async def _delete_existing_account_resources(self, connection, cloud_account_id: int) -> None:
        async with connection.cursor() as cursor:
            await cursor.execute(
                """
                UPDATE mct_cost_data
                SET resource_id = NULL
                WHERE resource_id IN (
                    SELECT resource_id
                    FROM mct_resources
                    WHERE cloud_account_id = :cloud_account_id
                )
                """,
                {"cloud_account_id": cloud_account_id},
            )
            await cursor.execute(
                """
                DELETE FROM mct_resource_utilization_snapshots
                WHERE resource_id IN (
                    SELECT resource_id
                    FROM mct_resources
                    WHERE cloud_account_id = :cloud_account_id
                )
                """,
                {"cloud_account_id": cloud_account_id},
            )
            await cursor.execute(
                """
                DELETE FROM mct_optimization_recommendations
                WHERE resource_id IN (
                    SELECT resource_id
                    FROM mct_resources
                    WHERE cloud_account_id = :cloud_account_id
                )
                """,
                {"cloud_account_id": cloud_account_id},
            )
            await cursor.execute(
                """
                DELETE FROM mct_resources
                WHERE cloud_account_id = :cloud_account_id
                """,
                {"cloud_account_id": cloud_account_id},
            )

    async def _insert_resource(
        self,
        connection,
        cloud_account_id: int,
        resource: Dict[str, Any],
    ) -> int:
        async with connection.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO mct_resources (
                    cloud_account_id,
                    resource_type,
                    resource_name,
                    resource_identifier,
                    region_code,
                    service_name,
                    lifecycle_state,
                    tags_json,
                    resource_metadata_json,
                    public_ip_address,
                    private_ip_address,
                    subnet_identifier,
                    subnet_type,
                    network_exposure_level,
                    load_balancer_visibility,
                    bucket_public_access,
                    db_endpoint_exposure,
                    owner_tag,
                    environment_tag,
                    cost_center_tag,
                    application_tag,
                    business_unit_tag,
                    canonical_resource_category,
                    canonical_service_category,
                    canonical_exposure_category,
                    canonical_ownership_json
                ) VALUES (
                    :cloud_account_id,
                    :resource_type,
                    :resource_name,
                    :resource_identifier,
                    :region_code,
                    :service_name,
                    :lifecycle_state,
                    :tags_json,
                    :resource_metadata_json,
                    :public_ip_address,
                    :private_ip_address,
                    :subnet_identifier,
                    :subnet_type,
                    :network_exposure_level,
                    :load_balancer_visibility,
                    :bucket_public_access,
                    :db_endpoint_exposure,
                    :owner_tag,
                    :environment_tag,
                    :cost_center_tag,
                    :application_tag,
                    :business_unit_tag,
                    :canonical_resource_category,
                    :canonical_service_category,
                    :canonical_exposure_category,
                    :canonical_ownership_json
                )
                """,
                {
                    "cloud_account_id": cloud_account_id,
                    "resource_type": resource["resource_type"],
                    "resource_name": resource["resource_name"],
                    "resource_identifier": resource["resource_identifier"],
                    "region_code": resource.get("region_code"),
                    "service_name": resource["service_name"],
                    "lifecycle_state": resource["lifecycle_state"],
                    "tags_json": resource.get("tags_json"),
                    "resource_metadata_json": resource.get("resource_metadata_json"),
                    "public_ip_address": resource.get("public_ip_address"),
                    "private_ip_address": resource.get("private_ip_address"),
                    "subnet_identifier": resource.get("subnet_identifier"),
                    "subnet_type": resource.get("subnet_type"),
                    "network_exposure_level": resource.get("network_exposure_level"),
                    "load_balancer_visibility": resource.get("load_balancer_visibility"),
                    "bucket_public_access": resource.get("bucket_public_access"),
                    "db_endpoint_exposure": resource.get("db_endpoint_exposure"),
                    "owner_tag": resource.get("owner_tag"),
                    "environment_tag": resource.get("environment_tag"),
                    "cost_center_tag": resource.get("cost_center_tag"),
                    "application_tag": resource.get("application_tag"),
                    "business_unit_tag": resource.get("business_unit_tag"),
                    "canonical_resource_category": resource.get("canonical_resource_category"),
                    "canonical_service_category": resource.get("canonical_service_category"),
                    "canonical_exposure_category": resource.get("canonical_exposure_category"),
                    "canonical_ownership_json": resource.get("canonical_ownership_json"),
                },
            )
            await cursor.execute(
                """
                SELECT resource_id
                FROM mct_resources
                WHERE cloud_account_id = :cloud_account_id
                  AND resource_identifier = :resource_identifier
                ORDER BY resource_id DESC
                FETCH FIRST 1 ROWS ONLY
                """,
                {
                    "cloud_account_id": cloud_account_id,
                    "resource_identifier": resource["resource_identifier"],
                },
            )
            row = await cursor.fetchone()
        return int(row[0])

    async def _fetch_resources_for_provider(
        self,
        account,
        credentials: Dict[str, str],
    ) -> List[Dict[str, Any]]:
        if account.cloud_provider == "AWS":
            return await self._discover_aws_resources(account, credentials)
        if account.cloud_provider == "AZURE":
            return await self._discover_azure_resources(account, credentials)
        if account.cloud_provider == "GCP":
            return await self._discover_gcp_resources(account, credentials)
        if account.cloud_provider == "OCI":
            return await self._discover_oci_resources(account, credentials)
        raise ValueError(f"Unsupported cloud provider: {account.cloud_provider}")

    async def _create_discovery_run(self, account) -> int:
        try:
            async with oracle_pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(
                        """
                        INSERT INTO mct_discovery_runs (
                            cloud_account_id,
                            cloud_provider,
                            start_time,
                            status,
                            resources_found
                        ) VALUES (
                            :cloud_account_id,
                            :cloud_provider,
                            SYSTIMESTAMP,
                            'RUNNING',
                            0
                        )
                        """,
                        {
                            "cloud_account_id": account.cloud_account_id,
                            "cloud_provider": account.cloud_provider,
                        },
                    )
                    await cursor.execute(
                        """
                        SELECT run_id
                        FROM mct_discovery_runs
                        WHERE cloud_account_id = :cloud_account_id
                        ORDER BY run_id DESC
                        FETCH FIRST 1 ROWS ONLY
                        """,
                        {"cloud_account_id": account.cloud_account_id},
                    )
                    row = await cursor.fetchone()
                await connection.commit()
            return int(row[0])
        except Exception as exc:
            logger.warning(
                "Discovery run tracking unavailable for account %s: %s",
                account.cloud_account_id,
                exc,
            )
            return 0

    async def _complete_discovery_run(
        self,
        run_id: int,
        status: str,
        resources_found: int,
        errors: List[str],
    ) -> None:
        if run_id <= 0:
            return
        error_text = "\n".join(error for error in errors if error) if errors else None
        try:
            async with oracle_pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(
                        """
                        UPDATE mct_discovery_runs
                        SET end_time = SYSTIMESTAMP,
                            status = :status,
                            resources_found = :resources_found,
                            errors = :errors
                        WHERE run_id = :run_id
                        """,
                        {
                            "run_id": run_id,
                            "status": status,
                            "resources_found": resources_found,
                            "errors": error_text,
                        },
                    )
                await connection.commit()
        except Exception as exc:
            logger.warning("Unable to finalize discovery run %s: %s", run_id, exc)

    async def _persist_resource_artifacts(
        self,
        connection,
        run_id: int,
        cloud_account_id: int,
        cloud_provider: str,
        resource_id: int,
        resource: Dict[str, Any],
    ) -> None:
        try:
            await self._insert_provider_api_snapshot(
                connection,
                run_id,
                cloud_account_id,
                cloud_provider,
                resource,
            )
            await self._insert_normalized_tags(connection, resource_id, resource)
            await self._insert_inventory_snapshot(
                connection,
                run_id,
                cloud_account_id,
                cloud_provider,
                resource_id,
                resource,
            )
        except Exception as exc:
            logger.warning(
                "Unable to persist discovery artifacts for resource %s on account %s: %s",
                resource.get("resource_identifier"),
                cloud_account_id,
                exc,
            )

    async def _insert_provider_api_snapshot(
        self,
        connection,
        run_id: int,
        cloud_account_id: int,
        cloud_provider: str,
        resource: Dict[str, Any],
    ) -> None:
        payload_json = resource.get("provider_payload_json")
        if not payload_json:
            return
        async with connection.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO mct_provider_api_snapshots (
                    run_id,
                    cloud_account_id,
                    cloud_provider,
                    snapshot_scope,
                    resource_identifier,
                    payload_json
                ) VALUES (
                    :run_id,
                    :cloud_account_id,
                    :cloud_provider,
                    :snapshot_scope,
                    :resource_identifier,
                    :payload_json
                )
                """,
                {
                    "run_id": run_id,
                    "cloud_account_id": cloud_account_id,
                    "cloud_provider": cloud_provider,
                    "snapshot_scope": resource.get("service_name"),
                    "resource_identifier": resource.get("resource_identifier"),
                    "payload_json": payload_json,
                },
            )

    async def _insert_normalized_tags(self, connection, resource_id: int, resource: Dict[str, Any]) -> None:
        normalized_tags = resource.get("normalized_tags_map") or {}
        if not isinstance(normalized_tags, dict) or not normalized_tags:
            return
        async with connection.cursor() as cursor:
            for tag_key, tag_value in normalized_tags.items():
                if tag_value is None:
                    continue
                key_text = str(tag_key).strip()
                value_text = str(tag_value).strip()
                if not key_text or not value_text:
                    continue
                namespace = key_text.split(".")[0] if "." in key_text else "default"
                await cursor.execute(
                    """
                    INSERT INTO mct_resource_tags (
                        resource_id,
                        tag_namespace,
                        tag_key,
                        tag_value,
                        normalized_key,
                        normalized_value
                    ) VALUES (
                        :resource_id,
                        :tag_namespace,
                        :tag_key,
                        :tag_value,
                        :normalized_key,
                        :normalized_value
                    )
                    """,
                    {
                        "resource_id": resource_id,
                        "tag_namespace": namespace,
                        "tag_key": key_text,
                        "tag_value": value_text,
                        "normalized_key": key_text.lower(),
                        "normalized_value": value_text.lower(),
                    },
                )

    async def _insert_inventory_snapshot(
        self,
        connection,
        run_id: int,
        cloud_account_id: int,
        cloud_provider: str,
        resource_id: int,
        resource: Dict[str, Any],
    ) -> None:
        async with connection.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO mct_inventory_resource_snapshots (
                    run_id,
                    cloud_account_id,
                    cloud_provider,
                    resource_id,
                    resource_identifier,
                    resource_name,
                    resource_type,
                    region_code,
                    service_name,
                    lifecycle_state,
                    canonical_resource_category,
                    canonical_service_category,
                    canonical_exposure_category,
                    tags_json,
                    resource_metadata_json,
                    resource_hash
                ) VALUES (
                    :run_id,
                    :cloud_account_id,
                    :cloud_provider,
                    :resource_id,
                    :resource_identifier,
                    :resource_name,
                    :resource_type,
                    :region_code,
                    :service_name,
                    :lifecycle_state,
                    :canonical_resource_category,
                    :canonical_service_category,
                    :canonical_exposure_category,
                    :tags_json,
                    :resource_metadata_json,
                    :resource_hash
                )
                """,
                {
                    "run_id": run_id,
                    "cloud_account_id": cloud_account_id,
                    "cloud_provider": cloud_provider,
                    "resource_id": resource_id,
                    "resource_identifier": resource.get("resource_identifier"),
                    "resource_name": resource.get("resource_name"),
                    "resource_type": resource.get("resource_type"),
                    "region_code": resource.get("region_code"),
                    "service_name": resource.get("service_name"),
                    "lifecycle_state": resource.get("lifecycle_state"),
                    "canonical_resource_category": resource.get("canonical_resource_category"),
                    "canonical_service_category": resource.get("canonical_service_category"),
                    "canonical_exposure_category": resource.get("canonical_exposure_category"),
                    "tags_json": resource.get("tags_json"),
                    "resource_metadata_json": resource.get("resource_metadata_json"),
                    "resource_hash": self._compute_resource_hash(resource),
                },
            )

    async def _insert_resource_relationships(
        self,
        connection,
        cloud_account_id: int,
        resources: List[Dict[str, Any]],
        inserted_resource_map: Dict[str, int],
    ) -> None:
        if not resources:
            return
        async with connection.cursor() as cursor:
            for resource in resources:
                source_resource_id = resource.get("resource_id")
                if source_resource_id is None:
                    continue
                for hint in resource.get("relationship_hints", []):
                    target_identifier = hint.get("target_identifier")
                    target_resource_id = inserted_resource_map.get(target_identifier) if target_identifier else None
                    await cursor.execute(
                        """
                        INSERT INTO mct_resource_relationships (
                            cloud_account_id,
                            source_resource_id,
                            target_resource_id,
                            target_identifier,
                            relationship_type,
                            relationship_notes
                        ) VALUES (
                            :cloud_account_id,
                            :source_resource_id,
                            :target_resource_id,
                            :target_identifier,
                            :relationship_type,
                            :relationship_notes
                        )
                        """,
                        {
                            "cloud_account_id": cloud_account_id,
                            "source_resource_id": source_resource_id,
                            "target_resource_id": target_resource_id,
                            "target_identifier": target_identifier,
                            "relationship_type": hint.get("relationship_type"),
                            "relationship_notes": hint.get("relationship_notes"),
                        },
                    )

    async def _discover_aws_resources(self, account, credentials: Dict[str, str]) -> List[Dict[str, Any]]:
        import boto3

        def fetch() -> List[Dict[str, Any]]:
            resources: List[Dict[str, Any]] = []
            issues: List[str] = []
            region = account.region_code or credentials.get("region", "us-east-1")
            session = boto3.Session(
                aws_access_key_id=credentials.get("access_key_id"),
                aws_secret_access_key=credentials.get("secret_access_key"),
                region_name=region,
            )

            ec2 = session.client("ec2")
            s3 = session.client("s3")
            subnet_lookup = self._aws_fetch_subnet_metadata(ec2)
            security_group_lookup = self._aws_fetch_security_group_metadata(ec2)
            vpc_public_lookup = self._aws_fetch_vpc_public_lookup(ec2)

            try:
                instances_response = ec2.describe_instances()
                for reservation in instances_response.get("Reservations", []):
                    for instance in reservation.get("Instances", []):
                        instance_id = instance["InstanceId"]
                        instance_name = self._find_tag_name(instance.get("Tags", []), f"EC2-{instance_id}")
                        state = instance.get("State", {}).get("Name", "unknown")
                        subnet_id = instance.get("SubnetId")
                        subnet_metadata = subnet_lookup.get(subnet_id, {})
                        security_groups = [
                            {
                                "group_id": group.get("GroupId"),
                                "group_name": group.get("GroupName"),
                            }
                            for group in instance.get("SecurityGroups", [])
                        ]
                        sg_exposure = self._merge_exposure_levels(
                            [security_group_lookup.get(group.get("GroupId"), {}).get("network_exposure_level") for group in instance.get("SecurityGroups", [])]
                        )
                        resources.append(
                            self._build_resource(
                                resource_type="Compute Instance",
                                resource_name=instance_name,
                                resource_identifier=instance_id,
                                region_code=instance.get("Placement", {}).get("AvailabilityZone", region),
                                service_name="EC2",
                                lifecycle_state=self._map_lifecycle_state(state),
                                tags=instance.get("Tags", []),
                                metadata={
                                    "public_ip_addresses": [instance.get("PublicIpAddress")] if instance.get("PublicIpAddress") else [],
                                    "private_ip_addresses": [instance.get("PrivateIpAddress")] if instance.get("PrivateIpAddress") else [],
                                    "subnet_identifier": subnet_id,
                                    "subnet_type": subnet_metadata.get("subnet_type"),
                                    "security_groups": security_groups,
                                    "security_exposure": {
                                        "network_exposure_level": sg_exposure or subnet_metadata.get("network_exposure_level"),
                                        "details": [
                                            security_group_lookup.get(group.get("GroupId"), {})
                                            for group in instance.get("SecurityGroups", [])
                                            if group.get("GroupId") in security_group_lookup
                                        ],
                                    },
                                },
                                provider_payload=instance,
                            )
                        )
            except Exception as exc:
                logger.warning("AWS EC2 discovery failed for account %s: %s", account.cloud_account_id, exc)
                issues.append(f"EC2: {exc}")

            try:
                buckets_response = s3.list_buckets()
                for bucket in buckets_response.get("Buckets", []):
                    bucket_name = bucket["Name"]
                    bucket_region = region
                    bucket_metadata: Dict[str, Any] = {
                        "bucket_public_access": "UNKNOWN",
                        "website_enabled": False,
                    }
                    try:
                        location = s3.get_bucket_location(Bucket=bucket_name)
                        bucket_region = location.get("LocationConstraint") or "us-east-1"
                    except Exception as exc:
                        logger.warning("AWS bucket region lookup failed for %s: %s", bucket_name, exc)
                    try:
                        policy_status = s3.get_bucket_policy_status(Bucket=bucket_name)
                        is_public = bool(policy_status.get("PolicyStatus", {}).get("IsPublic"))
                        bucket_metadata["bucket_public_access"] = "PUBLIC" if is_public else "PRIVATE"
                    except Exception:
                        pass
                    try:
                        public_access_block = s3.get_public_access_block(Bucket=bucket_name)
                        block_config = public_access_block.get("PublicAccessBlockConfiguration", {})
                        bucket_metadata["public_access_block"] = block_config
                        if bucket_metadata["bucket_public_access"] == "UNKNOWN":
                            bucket_metadata["bucket_public_access"] = (
                                "PRIVATE"
                                if all(bool(value) for value in block_config.values())
                                else "UNKNOWN"
                            )
                    except Exception:
                        pass
                    try:
                        website = s3.get_bucket_website(Bucket=bucket_name)
                        bucket_metadata["website_enabled"] = bool(website)
                    except Exception:
                        pass

                    resources.append(
                        self._build_resource(
                            resource_type="Storage Bucket",
                            resource_name=bucket_name,
                            resource_identifier=bucket_name,
                            region_code=bucket_region,
                            service_name="S3",
                            lifecycle_state="AVAILABLE",
                            tags={},
                            metadata=bucket_metadata,
                            provider_payload=bucket,
                        )
                        )
            except Exception as exc:
                logger.warning("AWS S3 discovery failed for account %s: %s", account.cloud_account_id, exc)
                issues.append(f"S3: {exc}")

            try:
                vpcs_response = ec2.describe_vpcs()
                for vpc in vpcs_response.get("Vpcs", []):
                    vpc_id = vpc["VpcId"]
                    vpc_name = self._find_tag_name(vpc.get("Tags", []), f"VPC-{vpc_id}")
                    resources.append(
                        self._build_resource(
                            resource_type="Network",
                            resource_name=vpc_name,
                            resource_identifier=vpc_id,
                            region_code=region,
                            service_name="VPC",
                            lifecycle_state="AVAILABLE",
                            tags=vpc.get("Tags", []),
                            metadata={
                                "network_exposure_level": "PUBLIC" if vpc_public_lookup.get(vpc_id) else "PRIVATE",
                                "internet_gateway_attached": bool(vpc_public_lookup.get(vpc_id)),
                                "vpc_id": vpc_id,
                            },
                            provider_payload=vpc,
                        )
                        )
            except Exception as exc:
                logger.warning("AWS VPC discovery failed for account %s: %s", account.cloud_account_id, exc)
                issues.append(f"VPC: {exc}")

            if not resources and issues:
                raise ResourceDiscoveryError(self._format_provider_issues("AWS", issues))

            return resources

        return await asyncio.to_thread(fetch)

    async def _discover_azure_resources(self, account, credentials: Dict[str, str]) -> List[Dict[str, Any]]:
        from azure.identity import ClientSecretCredential
        from azure.mgmt.compute import ComputeManagementClient
        from azure.mgmt.network import NetworkManagementClient
        from azure.mgmt.storage import StorageManagementClient

        def fetch() -> List[Dict[str, Any]]:
            resources: List[Dict[str, Any]] = []
            issues: List[str] = []
            credential = ClientSecretCredential(
                tenant_id=credentials.get("tenant_id"),
                client_id=credentials.get("client_id"),
                client_secret=credentials.get("client_secret"),
            )
            subscription_id = credentials.get("subscription_id") or account.account_identifier
            network_client = NetworkManagementClient(credential, subscription_id)

            try:
                compute_client = ComputeManagementClient(credential, subscription_id)
                for vm in compute_client.virtual_machines.list_all():
                    vm_metadata = self._azure_collect_vm_metadata(vm, network_client)
                    resources.append(
                        self._build_resource(
                            resource_type="Compute Instance",
                            resource_name=vm.name,
                            resource_identifier=vm.id or vm.vm_id or vm.name,
                            region_code=vm.location,
                            service_name="Compute",
                            lifecycle_state=self._map_lifecycle_state(getattr(vm, "provisioning_state", "running")),
                            tags=getattr(vm, "tags", {}) or {},
                            metadata=vm_metadata,
                            provider_payload=vm,
                        )
                        )
            except Exception as exc:
                logger.warning("Azure VM discovery failed for account %s: %s", account.cloud_account_id, exc)
                issues.append(f"Compute: {exc}")

            try:
                storage_client = StorageManagementClient(credential, subscription_id)
                for storage_account in storage_client.storage_accounts.list():
                    public_access = "PUBLIC" if getattr(storage_account, "allow_blob_public_access", None) else "PRIVATE"
                    public_network_access = getattr(storage_account, "public_network_access", None)
                    resources.append(
                        self._build_resource(
                            resource_type="Storage Account",
                            resource_name=storage_account.name,
                            resource_identifier=storage_account.id or storage_account.name,
                            region_code=storage_account.location,
                            service_name="Storage",
                            lifecycle_state="AVAILABLE",
                            tags=getattr(storage_account, "tags", {}) or {},
                            metadata={
                                "bucket_public_access": public_access,
                                "network_exposure_level": "PUBLIC" if str(public_network_access).lower() == "enabled" else "PRIVATE",
                                "public_network_access": str(public_network_access) if public_network_access is not None else None,
                                "primary_endpoints": getattr(storage_account, "primary_endpoints", None),
                            },
                            provider_payload=storage_account,
                        )
                        )
            except Exception as exc:
                logger.warning("Azure storage discovery failed for account %s: %s", account.cloud_account_id, exc)
                issues.append(f"Storage: {exc}")

            try:
                for network in network_client.virtual_networks.list_all():
                    subnet_types = []
                    for subnet in getattr(network, "subnets", []) or []:
                        subnet_types.append(
                            {
                                "subnet_id": getattr(subnet, "id", None),
                                "subnet_name": getattr(subnet, "name", None),
                                "subnet_type": self._infer_subnet_type_from_name(getattr(subnet, "name", None)),
                            }
                        )
                    resources.append(
                        self._build_resource(
                            resource_type="Network",
                            resource_name=network.name,
                            resource_identifier=network.id or network.name,
                            region_code=network.location,
                            service_name="Network",
                            lifecycle_state="AVAILABLE",
                            tags=getattr(network, "tags", {}) or {},
                            metadata={
                                "subnets": subnet_types,
                                "network_exposure_level": self._merge_exposure_levels(
                                    [item["subnet_type"] for item in subnet_types]
                                ),
                            },
                            provider_payload=network,
                        )
                        )
            except Exception as exc:
                logger.warning("Azure network discovery failed for account %s: %s", account.cloud_account_id, exc)
                issues.append(f"Network: {exc}")

            if not resources and issues:
                raise ResourceDiscoveryError(self._format_provider_issues("Azure", issues))

            return resources

        return await asyncio.to_thread(fetch)

    async def _discover_gcp_resources(self, account, credentials: Dict[str, str]) -> List[Dict[str, Any]]:
        from google.cloud import compute_v1, storage
        from google.oauth2 import service_account

        def fetch() -> List[Dict[str, Any]]:
            resources: List[Dict[str, Any]] = []
            issues: List[str] = []
            creds_dict = {
                "type": "service_account",
                "project_id": credentials.get("project_id"),
                "private_key_id": credentials.get("private_key_id"),
                "private_key": self._normalize_multiline_secret(credentials.get("private_key")),
                "client_email": credentials.get("client_email"),
                "client_id": credentials.get("client_id"),
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
                "client_x509_cert_url": credentials.get("client_x509_cert_url"),
            }
            project_id = credentials.get("project_id") or account.account_identifier
            gcp_credentials = service_account.Credentials.from_service_account_info(creds_dict)

            try:
                instances_client = compute_v1.InstancesClient(credentials=gcp_credentials)
                request = compute_v1.AggregatedListInstancesRequest(project=project_id)
                for zone_name, scoped_list in instances_client.aggregated_list(request=request):
                    for instance in getattr(scoped_list, "instances", []) or []:
                        zone = zone_name.split("/")[-1] if "/" in zone_name else zone_name
                        public_ips = []
                        private_ips = []
                        subnet_identifier = None
                        network_exposure_level = "PRIVATE"
                        for interface in getattr(instance, "network_interfaces", []) or []:
                            if getattr(interface, "network_i_p", None):
                                private_ips.append(interface.network_i_p)
                            if getattr(interface, "subnetwork", None) and subnet_identifier is None:
                                subnet_identifier = interface.subnetwork
                            for access_config in getattr(interface, "access_configs", []) or []:
                                nat_ip = getattr(access_config, "nat_i_p", None)
                                if nat_ip:
                                    public_ips.append(nat_ip)
                                    network_exposure_level = "PUBLIC"
                        resources.append(
                            self._build_resource(
                                resource_type="Compute Instance",
                                resource_name=instance.name,
                                resource_identifier=str(instance.id),
                                region_code=zone,
                                service_name="Compute Engine",
                                lifecycle_state=self._map_lifecycle_state(instance.status),
                                tags=getattr(instance, "labels", {}) or {},
                                metadata={
                                    "public_ip_addresses": public_ips,
                                    "private_ip_addresses": private_ips,
                                    "subnet_identifier": subnet_identifier,
                                    "subnet_type": "PUBLIC" if public_ips else "PRIVATE",
                                    "network_exposure_level": network_exposure_level,
                                },
                                provider_payload=instance,
                            )
                        )
            except Exception as exc:
                logger.warning("GCP compute discovery failed for account %s: %s", account.cloud_account_id, exc)
                issues.append(f"Compute Engine: {exc}")

            try:
                storage_client = storage.Client(credentials=gcp_credentials, project=project_id)
                for bucket in storage_client.list_buckets():
                    iam_configuration = getattr(bucket, "iam_configuration", None)
                    public_access_prevention = getattr(iam_configuration, "public_access_prevention", None)
                    bucket_public_access = "PRIVATE" if str(public_access_prevention).lower() == "enforced" else "UNKNOWN"
                    resources.append(
                        self._build_resource(
                            resource_type="Storage Bucket",
                            resource_name=bucket.name,
                            resource_identifier=bucket.name,
                            region_code=bucket.location,
                            service_name="Cloud Storage",
                            lifecycle_state="AVAILABLE",
                            tags=getattr(bucket, "labels", {}) or {},
                            metadata={
                                "bucket_public_access": bucket_public_access,
                                "public_access_prevention": public_access_prevention,
                                "website_enabled": bool(getattr(bucket, "website_main_page_suffix", None)),
                                "db_endpoint_exposure": None,
                            },
                            provider_payload=bucket,
                        )
                        )
            except Exception as exc:
                logger.warning("GCP storage discovery failed for account %s: %s", account.cloud_account_id, exc)
                issues.append(f"Cloud Storage: {exc}")

            try:
                networks_client = compute_v1.NetworksClient(credentials=gcp_credentials)
                request = compute_v1.ListNetworksRequest(project=project_id)
                for network in networks_client.list(request=request):
                    resources.append(
                        self._build_resource(
                            resource_type="Network",
                            resource_name=network.name,
                            resource_identifier=str(network.id),
                            region_code="global",
                            service_name="VPC",
                            lifecycle_state="AVAILABLE",
                            tags={},
                            metadata={
                                "network_exposure_level": "UNKNOWN",
                                "auto_create_subnetworks": getattr(network, "auto_create_subnetworks", None),
                            },
                            provider_payload=network,
                        )
                        )
            except Exception as exc:
                logger.warning("GCP network discovery failed for account %s: %s", account.cloud_account_id, exc)
                issues.append(f"VPC: {exc}")

            if not resources and issues:
                raise ResourceDiscoveryError(self._format_provider_issues("GCP", issues))

            return resources

        return await asyncio.to_thread(fetch)

    async def _discover_oci_resources(self, account, credentials: Dict[str, str]) -> List[Dict[str, Any]]:
        subscribed_regions = await asyncio.to_thread(
            self._load_oci_subscribed_regions,
            account,
            credentials,
        )
        resources: List[Dict[str, Any]] = []
        seen_resource_keys = set()

        for region_name in subscribed_regions:
            regional_resources = await asyncio.to_thread(
                self._fetch_oci_region_resources,
                account,
                credentials,
                region_name,
            )
            for resource in regional_resources:
                resource_key = (
                    resource["resource_type"],
                    resource["resource_identifier"],
                    resource.get("region_code"),
                )
                if resource_key in seen_resource_keys:
                    continue
                seen_resource_keys.add(resource_key)
                resources.append(resource)

        return resources

    def _load_oci_subscribed_regions(
        self,
        account,
        credentials: Dict[str, str],
    ) -> List[str]:
        from oci import identity, pagination

        oci_client_timeout = (10, 20)
        base_region = account.region_code or credentials.get("region", "us-ashburn-1")
        oci_config = {
            "user": credentials.get("user_ocid"),
            "key_content": credentials.get("private_key"),
            "fingerprint": credentials.get("fingerprint"),
            "tenancy": credentials.get("tenancy_ocid"),
            "region": base_region,
        }

        identity_client = identity.IdentityClient(oci_config, timeout=oci_client_timeout)
        subscribed_regions = {base_region}

        subscriptions = pagination.list_call_get_all_results(
            identity_client.list_region_subscriptions,
            credentials.get("tenancy_ocid"),
            retry_strategy=None,
        ).data
        for subscription in subscriptions:
            region_name = getattr(subscription, "region_name", None)
            if region_name:
                subscribed_regions.add(region_name)

        return sorted(subscribed_regions)

    def _fetch_oci_region_resources(
        self,
        account,
        credentials: Dict[str, str],
        region_name: str,
    ) -> List[Dict[str, Any]]:
        from oci import core, pagination, resource_search

        resources: List[Dict[str, Any]] = []
        oci_client_timeout = (10, 20)
        regional_config = {
            "user": credentials.get("user_ocid"),
            "key_content": credentials.get("private_key"),
            "fingerprint": credentials.get("fingerprint"),
            "tenancy": credentials.get("tenancy_ocid"),
            "region": region_name,
        }

        search_client = resource_search.ResourceSearchClient(
            regional_config,
            timeout=oci_client_timeout,
            retry_strategy=None,
        )
        compute_client = core.ComputeClient(
            regional_config,
            timeout=oci_client_timeout,
            retry_strategy=None,
        )
        network_client = core.VirtualNetworkClient(
            regional_config,
            timeout=oci_client_timeout,
            retry_strategy=None,
        )
        instance_network_context = self._build_oci_instance_network_context(compute_client, network_client)

        query_groups = [
            ("query instance resources", "Instance"),
            ("query bucket resources", "Bucket"),
            ("query vcn resources", "Vcn"),
            ("query loadbalancer resources", "LoadBalancer"),
            ("query subnet resources", "Subnet"),
            ("query publicip resources", "PublicIp"),
            ("query internetgateway resources", "InternetGateway"),
            ("query natgateway resources", "NatGateway"),
            ("query bastion resources", "Bastion"),
            ("query apigateway resources", "ApiGateway"),
            ("query dbsystem resources", "DbSystem"),
            ("query autonomousdatabase resources", "AutonomousDatabase"),
            ("query autonomouscontainerdatabase resources", "AutonomousContainerDatabase"),
        ]
        query_failures: List[str] = []
        successful_queries = 0

        for query, resource_type_name in query_groups:
            try:
                response = pagination.list_call_get_all_results(
                    search_client.search_resources,
                    resource_search.models.StructuredSearchDetails(query=query),
                    retry_strategy=None,
                )
                successful_queries += 1
            except Exception as exc:
                query_failures.append(f"{resource_type_name}: {exc}")
                logger.warning(
                    "OCI search discovery failed for account %s in region %s query %s: %s",
                    account.cloud_account_id,
                    region_name,
                    resource_type_name,
                    exc,
                )
                continue

            for item in response.data:
                mapped_resource = self._map_oci_search_result(
                    item,
                    region_name,
                    credentials.get("tenancy_ocid"),
                    compute_client,
                    network_client,
                    instance_network_context,
                )
                if mapped_resource:
                    resources.append(mapped_resource)

        if successful_queries == 0 and query_failures:
            raise ResourceDiscoveryError(
                f"OCI search queries failed in region {region_name}. " + "; ".join(query_failures[:3])
            )

        return resources

    def _map_oci_search_result(
        self,
        item,
        region_name: str,
        compartment_id: Optional[str] = None,
        compute_client=None,
        network_client=None,
        instance_network_context: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        resource_type = (getattr(item, "resource_type", "") or "").strip()
        mapped_type = {
            "Instance": ("Compute Instance", "Compute"),
            "Bucket": ("Storage Bucket", "Object Storage"),
            "Vcn": ("Network", "Networking"),
            "LoadBalancer": ("Load Balancer", "Networking"),
            "Subnet": ("Subnet", "Networking"),
            "PublicIp": ("Public IP", "Networking"),
            "InternetGateway": ("Internet Gateway", "Networking"),
            "NatGateway": ("NAT Gateway", "Networking"),
            "Bastion": ("Bastion", "Bastion"),
            "ApiGateway": ("API Gateway", "API Gateway"),
            "DbSystem": ("Database System", "Database"),
            "AutonomousDatabase": ("Autonomous Database", "Database"),
            "AutonomousContainerDatabase": ("Autonomous Container Database", "Database"),
        }.get(resource_type)

        if not mapped_type:
            return None

        tags = {
            "freeform": getattr(item, "freeform_tags", {}) or {},
            "defined": getattr(item, "defined_tags", {}) or {},
            "system": getattr(item, "system_tags", {}) or {},
        }
        additional_details = getattr(item, "additional_details", {}) or {}
        resource_name = getattr(item, "display_name", None) or getattr(item, "identifier", "OCI Resource")
        resource_identifier = getattr(item, "identifier", resource_name)
        lifecycle_state = self._map_lifecycle_state(getattr(item, "lifecycle_state", None))
        public_ips = self._oci_extract_ip_values(additional_details, "public")
        private_ips = self._oci_extract_ip_values(additional_details, "private")
        base_metadata = {
            "public_ip_addresses": public_ips,
            "private_ip_addresses": private_ips,
            "subnet_identifier": self._extract_first_present(additional_details, ["subnetId", "subnet_id"]),
            "subnet_type": self._infer_subnet_type_from_name(
                self._extract_first_present(additional_details, ["subnetName", "subnet_name"])
            ),
            "bucket_public_access": "UNKNOWN" if resource_type == "Bucket" else None,
            "network_exposure_level": "PUBLIC" if public_ips else "UNKNOWN",
            "additional_details": additional_details,
        }

        if resource_type == "Subnet":
            prohibit_public_ip = self._oci_extract_bool_value(additional_details, ["prohibitPublicIpOnVnic"])
            if prohibit_public_ip is True:
                base_metadata["subnet_type"] = "PRIVATE"
                base_metadata["network_exposure_level"] = "PRIVATE"
            elif prohibit_public_ip is False:
                base_metadata["subnet_type"] = "PUBLIC"
                base_metadata["network_exposure_level"] = "PUBLIC"

        if resource_type == "PublicIp":
            explicit_ip = self._oci_extract_first_present_ci(
                additional_details,
                ["ipAddress", "publicIpAddress", "publicIp", "ip_address"],
            )
            if explicit_ip and self._looks_like_ip(explicit_ip):
                base_metadata["public_ip_addresses"] = self._unique_strings(public_ips + [explicit_ip])
            base_metadata["network_exposure_level"] = "PUBLIC"
            base_metadata["subnet_type"] = "PUBLIC"

        if resource_type == "InternetGateway":
            base_metadata["network_exposure_level"] = "PUBLIC"

        if resource_type == "NatGateway":
            base_metadata["network_exposure_level"] = "PRIVATE"

        if resource_type == "Bastion":
            base_metadata["network_exposure_level"] = "PUBLIC"

        if resource_type == "ApiGateway":
            endpoint_type = (
                self._oci_extract_first_present_ci(additional_details, ["endpointType", "endpoint_type"])
                or ""
            ).strip().upper()
            if endpoint_type == "PUBLIC":
                base_metadata["network_exposure_level"] = "PUBLIC"
                base_metadata["load_balancer_visibility"] = "PUBLIC"
            elif endpoint_type == "PRIVATE":
                base_metadata["network_exposure_level"] = "PRIVATE"
                base_metadata["load_balancer_visibility"] = "PRIVATE"
            elif public_ips:
                base_metadata["network_exposure_level"] = "PUBLIC"
                base_metadata["load_balancer_visibility"] = "PUBLIC"

        if resource_type in {"DbSystem", "AutonomousDatabase", "AutonomousContainerDatabase"}:
            has_private_endpoint = self._oci_extract_first_present_ci(
                additional_details,
                ["privateEndpoint", "privateEndpointIp", "privateEndpointLabel"],
            )
            if public_ips:
                base_metadata["db_endpoint_exposure"] = "PUBLIC"
                base_metadata["network_exposure_level"] = "PUBLIC"
            elif has_private_endpoint:
                base_metadata["db_endpoint_exposure"] = "PRIVATE"
                base_metadata["network_exposure_level"] = "PRIVATE"

        if resource_type == "Instance" and compartment_id and compute_client is not None and network_client is not None:
            enriched_metadata = self._oci_collect_instance_network_metadata(
                compute_client=compute_client,
                network_client=network_client,
                compartment_id=getattr(item, "compartment_id", None) or compartment_id,
                instance_ocid=resource_identifier,
                instance_network_context=instance_network_context,
            )
            base_metadata = self._merge_metadata_dicts(base_metadata, enriched_metadata)

        if resource_type == "LoadBalancer":
            base_metadata["load_balancer_visibility"] = "PUBLIC" if base_metadata.get("public_ip_addresses") else "PRIVATE"
            if base_metadata.get("load_balancer_visibility") == "PUBLIC":
                base_metadata["network_exposure_level"] = "PUBLIC"

        return self._build_resource(
            resource_type=mapped_type[0],
            resource_name=resource_name,
            resource_identifier=resource_identifier,
            region_code=region_name,
            service_name=mapped_type[1],
            lifecycle_state=lifecycle_state,
            tags=tags,
            metadata=base_metadata,
            provider_payload=item,
        )

    @staticmethod
    def _format_provider_issues(provider: str, issues: List[str]) -> str:
        top_issues = "; ".join(issues[:3])
        return f"{provider} discovery failed. {top_issues}"

    @staticmethod
    def _normalize_multiline_secret(value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.replace("\\n", "\n")

    def _build_resource(
        self,
        resource_type: str,
        resource_name: str,
        resource_identifier: str,
        region_code: Optional[str],
        service_name: str,
        lifecycle_state: str,
        tags: Any,
        metadata: Optional[Dict[str, Any]] = None,
        provider_payload: Optional[Any] = None,
    ) -> Dict[str, Any]:
        normalized_tags = self._normalize_tags(tags)
        tag_values = self._extract_business_tags(normalized_tags)
        normalized_metadata = self._normalize_resource_metadata(metadata or {})
        canonical_values = NormalizationService.normalize_resource(
            cloud_provider=normalized_metadata.get("cloud_provider", "UNKNOWN"),
            resource_type=resource_type,
            service_name=service_name,
            metadata=normalized_metadata,
            ownership=tag_values,
        )
        return {
            "resource_type": resource_type,
            "resource_name": resource_name,
            "resource_identifier": resource_identifier,
            "region_code": region_code,
            "service_name": service_name,
            "lifecycle_state": lifecycle_state,
            "tags_json": json.dumps(tags or {}, sort_keys=True),
            "resource_metadata_json": json.dumps(normalized_metadata, sort_keys=True) if normalized_metadata else None,
            "public_ip_address": self._first_string(normalized_metadata.get("public_ip_addresses")),
            "private_ip_address": self._first_string(normalized_metadata.get("private_ip_addresses")),
            "subnet_identifier": normalized_metadata.get("subnet_identifier"),
            "subnet_type": normalized_metadata.get("subnet_type"),
            "network_exposure_level": normalized_metadata.get("network_exposure_level"),
            "load_balancer_visibility": normalized_metadata.get("load_balancer_visibility"),
            "bucket_public_access": normalized_metadata.get("bucket_public_access"),
            "db_endpoint_exposure": normalized_metadata.get("db_endpoint_exposure"),
            "owner_tag": tag_values.get("owner_tag"),
            "environment_tag": tag_values.get("environment_tag"),
            "cost_center_tag": tag_values.get("cost_center_tag"),
            "application_tag": tag_values.get("application_tag"),
            "business_unit_tag": tag_values.get("business_unit_tag"),
            "canonical_resource_category": canonical_values["canonical_resource_category"],
            "canonical_service_category": canonical_values["canonical_service_category"],
            "canonical_exposure_category": canonical_values["canonical_exposure_category"],
            "canonical_ownership_json": canonical_values["canonical_ownership_json"],
            "normalized_tags_map": normalized_tags,
            "relationship_hints": self._derive_relationship_hints(
                resource_type,
                service_name,
                resource_identifier,
                normalized_metadata,
            ),
            "provider_payload_json": self._serialize_provider_payload(provider_payload),
        }

    @classmethod
    def _normalize_tags(cls, tags: Any) -> Dict[str, str]:
        flattened: Dict[str, str] = {}
        cls._flatten_tags(tags, flattened)
        return flattened

    @classmethod
    def _flatten_tags(cls, value: Any, flattened: Dict[str, str], prefix: str = "") -> None:
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict) and "Key" in item and "Value" in item:
                    key = str(item.get("Key") or "").strip()
                    tag_value = str(item.get("Value") or "").strip()
                    if key and tag_value:
                        flattened[key] = tag_value
                elif isinstance(item, dict):
                    cls._flatten_tags(item, flattened, prefix)
            return

        if isinstance(value, dict):
            for key, item in value.items():
                cleaned_key = str(key).strip()
                child_prefix = f"{prefix}.{cleaned_key}" if prefix else cleaned_key
                if isinstance(item, (dict, list)):
                    cls._flatten_tags(item, flattened, child_prefix)
                elif item is not None and str(item).strip():
                    flattened[child_prefix] = str(item).strip()
                    flattened[cleaned_key] = str(item).strip()

    @classmethod
    def _extract_business_tags(cls, flattened_tags: Dict[str, str]) -> Dict[str, Optional[str]]:
        lower_map = {key.lower(): value for key, value in flattened_tags.items()}
        return {
            "owner_tag": cls._find_tag_value(lower_map, ["owner", "owner_name", "resource_owner", "createdby"]),
            "environment_tag": cls._find_tag_value(lower_map, ["environment", "env", "stage", "tier"]),
            "cost_center_tag": cls._find_tag_value(lower_map, ["costcenter", "cost_center", "cost-centre", "billing_code"]),
            "application_tag": cls._find_tag_value(lower_map, ["application", "app", "application_name", "app_name"]),
            "business_unit_tag": cls._find_tag_value(lower_map, ["businessunit", "business_unit", "bu", "department"]),
        }

    @staticmethod
    def _find_tag_value(lower_map: Dict[str, str], aliases: List[str]) -> Optional[str]:
        for key, value in lower_map.items():
            leaf_name = key.split(".")[-1]
            if leaf_name in aliases and value:
                return value
        return None

    def _normalize_resource_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        normalized = dict(metadata)
        extracted_signals = NormalizationService.extract_resource_metadata_signals(normalized)
        normalized["public_ip_addresses"] = self._unique_strings(
            normalized.get("public_ip_addresses") or extracted_signals.get("public_ip_addresses")
        )
        normalized["private_ip_addresses"] = self._unique_strings(
            normalized.get("private_ip_addresses") or extracted_signals.get("private_ip_addresses")
        )
        normalized["subnet_identifier"] = self._normalize_scalar(
            normalized.get("subnet_identifier") or extracted_signals.get("subnet_identifier")
        )
        normalized["subnet_type"] = self._normalize_enum(
            normalized.get("subnet_type") or extracted_signals.get("subnet_type"),
            {"PUBLIC", "PRIVATE", "UNKNOWN"},
        )
        normalized["network_exposure_level"] = self._normalize_enum(
            normalized.get("network_exposure_level") or extracted_signals.get("network_exposure_level"),
            {"PUBLIC", "PRIVATE", "MIXED", "UNKNOWN"},
        )
        normalized["load_balancer_visibility"] = self._normalize_enum(
            normalized.get("load_balancer_visibility") or extracted_signals.get("load_balancer_visibility"),
            {"PUBLIC", "PRIVATE", "UNKNOWN"},
        )
        normalized["bucket_public_access"] = self._normalize_enum(
            normalized.get("bucket_public_access") or extracted_signals.get("bucket_public_access"),
            {"PUBLIC", "PRIVATE", "UNKNOWN"},
        )
        normalized["db_endpoint_exposure"] = self._normalize_enum(
            normalized.get("db_endpoint_exposure") or extracted_signals.get("db_endpoint_exposure"),
            {"PUBLIC", "PRIVATE", "UNKNOWN"},
        )
        return {key: value for key, value in normalized.items() if value not in (None, "", [], {})}

    @staticmethod
    def _normalize_scalar(value: Any) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @staticmethod
    def _normalize_enum(value: Any, allowed: set) -> Optional[str]:
        if value is None:
            return None
        normalized = str(value).strip().upper()
        return normalized if normalized in allowed else None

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

    def _derive_relationship_hints(
        self,
        resource_type: str,
        service_name: str,
        resource_identifier: str,
        metadata: Dict[str, Any],
    ) -> List[Dict[str, Optional[str]]]:
        hints: List[Dict[str, Optional[str]]] = []
        target_keys = [
            ("subnet_identifier", "DEPLOYED_IN_SUBNET"),
            ("vpc_id", "CONNECTED_TO_NETWORK"),
            ("vcn_id", "CONNECTED_TO_NETWORK"),
            ("network_id", "CONNECTED_TO_NETWORK"),
            ("virtual_network_id", "CONNECTED_TO_NETWORK"),
            ("load_balancer_id", "EXPOSED_VIA_LOAD_BALANCER"),
            ("load_balancer_ocid", "EXPOSED_VIA_LOAD_BALANCER"),
        ]
        for key, relationship_type in target_keys:
            target_identifier = metadata.get(key)
            if target_identifier:
                hints.append(
                    {
                        "relationship_type": relationship_type,
                        "target_identifier": str(target_identifier),
                        "relationship_notes": f"{resource_type} ({service_name}) references {key}",
                    }
                )

        if metadata.get("db_endpoint_exposure") == "PUBLIC":
            hints.append(
                {
                    "relationship_type": "EXPOSED_VIA_PUBLIC_ENDPOINT",
                    "target_identifier": metadata.get("endpoint") or resource_identifier,
                    "relationship_notes": "Database endpoint is publicly exposed",
                }
            )
        if metadata.get("bucket_public_access") == "PUBLIC":
            hints.append(
                {
                    "relationship_type": "HAS_PUBLIC_ACCESS_POLICY",
                    "target_identifier": resource_identifier,
                    "relationship_notes": "Bucket public access policy detected",
                }
            )
        return hints

    @staticmethod
    def _serialize_provider_payload(payload: Optional[Any]) -> Optional[str]:
        if payload is None:
            return None
        try:
            if hasattr(payload, "as_dict"):
                payload = payload.as_dict()
            elif hasattr(payload, "__dict__") and not isinstance(payload, (dict, list, tuple, str, int, float, bool)):
                payload = {
                    key: value
                    for key, value in vars(payload).items()
                    if not key.startswith("_")
                }
            return json.dumps(payload, sort_keys=True, default=str)
        except Exception:
            try:
                return json.dumps(str(payload))
            except Exception:
                return None

    @staticmethod
    def _compute_resource_hash(resource: Dict[str, Any]) -> str:
        stable_payload = {
            "resource_identifier": resource.get("resource_identifier"),
            "resource_name": resource.get("resource_name"),
            "resource_type": resource.get("resource_type"),
            "region_code": resource.get("region_code"),
            "service_name": resource.get("service_name"),
            "lifecycle_state": resource.get("lifecycle_state"),
            "canonical_resource_category": resource.get("canonical_resource_category"),
            "canonical_service_category": resource.get("canonical_service_category"),
            "canonical_exposure_category": resource.get("canonical_exposure_category"),
            "tags_json": resource.get("tags_json"),
            "resource_metadata_json": resource.get("resource_metadata_json"),
        }
        return hashlib.sha256(json.dumps(stable_payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()

    @staticmethod
    def _find_tag_name(tags: List[Dict[str, Any]], fallback: str) -> str:
        for tag in tags:
            if tag.get("Key") == "Name" and tag.get("Value"):
                return str(tag["Value"])
        return fallback

    @staticmethod
    def _map_lifecycle_state(raw_state: Optional[str]) -> str:
        normalized = (raw_state or "").strip().upper()
        if normalized in {"RUNNING", "AVAILABLE"}:
            return normalized
        if normalized in {"STOPPED", "DEALLOCATED", "TERMINATED"}:
            return normalized if normalized != "DEALLOCATED" else "STOPPED"
        if normalized in {"SUCCEEDED", "PROVISIONING", "STARTING"}:
            return "RUNNING"
        return "AVAILABLE"

    def _azure_collect_vm_metadata(self, vm, network_client) -> Dict[str, Any]:
        public_ips: List[str] = []
        private_ips: List[str] = []
        subnet_identifier = None
        subnet_type = "UNKNOWN"
        security_groups: List[Dict[str, Any]] = []
        exposure_levels: List[str] = []

        for nic_ref in getattr(getattr(vm, "network_profile", None), "network_interfaces", []) or []:
            nic_id = getattr(nic_ref, "id", None)
            resource_group_name, nic_name = self._parse_azure_resource_id(nic_id, "networkInterfaces")
            if not resource_group_name or not nic_name:
                continue

            nic = network_client.network_interfaces.get(resource_group_name, nic_name)
            subnet_obj = None
            for ip_config in getattr(nic, "ip_configurations", []) or []:
                if getattr(ip_config, "private_ip_address", None):
                    private_ips.append(ip_config.private_ip_address)
                if getattr(ip_config, "subnet", None) and getattr(ip_config.subnet, "id", None) and subnet_identifier is None:
                    subnet_identifier = ip_config.subnet.id
                    subnet_obj = ip_config.subnet
                public_ip_ref = getattr(getattr(ip_config, "public_ip_address", None), "id", None)
                if public_ip_ref:
                    public_rg, public_ip_name = self._parse_azure_resource_id(public_ip_ref, "publicIPAddresses")
                    if public_rg and public_ip_name:
                        public_ip = network_client.public_ip_addresses.get(public_rg, public_ip_name)
                        ip_value = getattr(public_ip, "ip_address", None)
                        if ip_value:
                            public_ips.append(ip_value)

            nsg_id = getattr(getattr(nic, "network_security_group", None), "id", None)
            if nsg_id:
                nsg_rg, nsg_name = self._parse_azure_resource_id(nsg_id, "networkSecurityGroups")
                if nsg_rg and nsg_name:
                    nsg = network_client.network_security_groups.get(nsg_rg, nsg_name)
                    nsg_summary = self._azure_summarize_nsg(nsg)
                    security_groups.append(nsg_summary)
                    if nsg_summary.get("network_exposure_level"):
                        exposure_levels.append(nsg_summary["network_exposure_level"])

            if subnet_obj is not None and getattr(subnet_obj, "name", None):
                subnet_type = self._infer_subnet_type_from_name(subnet_obj.name)

        network_exposure_level = "PUBLIC" if public_ips else self._merge_exposure_levels(exposure_levels) or "UNKNOWN"
        return {
            "public_ip_addresses": public_ips,
            "private_ip_addresses": private_ips,
            "subnet_identifier": subnet_identifier,
            "subnet_type": subnet_type,
            "security_groups": security_groups,
            "network_exposure_level": network_exposure_level,
        }

    @staticmethod
    def _azure_summarize_nsg(nsg) -> Dict[str, Any]:
        exposure_level = "PRIVATE"
        open_rules: List[Dict[str, Any]] = []
        for rule in getattr(nsg, "security_rules", []) or []:
            access = str(getattr(rule, "access", "")).lower()
            direction = str(getattr(rule, "direction", "")).lower()
            source_prefix = str(getattr(rule, "source_address_prefix", "") or "").lower()
            if access == "allow" and direction == "inbound" and source_prefix in {"*", "0.0.0.0/0", "internet", "::/0"}:
                exposure_level = "PUBLIC"
                open_rules.append(
                    {
                        "name": getattr(rule, "name", None),
                        "source": getattr(rule, "source_address_prefix", None),
                        "destination_port": getattr(rule, "destination_port_range", None),
                    }
                )
        return {
            "nsg_id": getattr(nsg, "id", None),
            "nsg_name": getattr(nsg, "name", None),
            "network_exposure_level": exposure_level,
            "open_rules": open_rules,
        }

    @staticmethod
    def _parse_azure_resource_id(resource_id: Optional[str], resource_type_segment: str) -> tuple[Optional[str], Optional[str]]:
        if not resource_id:
            return None, None
        parts = [part for part in resource_id.split("/") if part]
        lower_parts = [part.lower() for part in parts]
        try:
            rg_index = lower_parts.index("resourcegroups")
            type_index = lower_parts.index(resource_type_segment.lower())
            return parts[rg_index + 1], parts[type_index + 1]
        except (ValueError, IndexError):
            return None, None

    @staticmethod
    def _infer_subnet_type_from_name(name: Optional[str]) -> str:
        haystack = (name or "").lower()
        if any(term in haystack for term in ["public", "dmz", "ingress", "edge"]):
            return "PUBLIC"
        if any(term in haystack for term in ["private", "backend", "internal"]):
            return "PRIVATE"
        return "UNKNOWN"

    @staticmethod
    def _aws_fetch_subnet_metadata(ec2_client) -> Dict[str, Dict[str, Any]]:
        lookup: Dict[str, Dict[str, Any]] = {}
        try:
            response = ec2_client.describe_subnets()
        except Exception:
            return lookup

        for subnet in response.get("Subnets", []):
            subnet_id = subnet.get("SubnetId")
            if not subnet_id:
                continue
            subnet_type = "PUBLIC" if subnet.get("MapPublicIpOnLaunch") else "PRIVATE"
            lookup[subnet_id] = {
                "subnet_type": subnet_type,
                "network_exposure_level": subnet_type,
            }
        return lookup

    def _aws_fetch_security_group_metadata(self, ec2_client) -> Dict[str, Dict[str, Any]]:
        lookup: Dict[str, Dict[str, Any]] = {}
        try:
            response = ec2_client.describe_security_groups()
        except Exception:
            return lookup

        for group in response.get("SecurityGroups", []):
            group_id = group.get("GroupId")
            if not group_id:
                continue
            network_exposure_level = "PRIVATE"
            ingress_rules: List[Dict[str, Any]] = []
            for permission in group.get("IpPermissions", []):
                sources = [item.get("CidrIp") for item in permission.get("IpRanges", [])] + [
                    item.get("CidrIpv6") for item in permission.get("Ipv6Ranges", [])
                ]
                public_sources = [source for source in sources if source in {"0.0.0.0/0", "::/0"}]
                if public_sources:
                    network_exposure_level = "PUBLIC"
                    ingress_rules.append(
                        {
                            "from_port": permission.get("FromPort"),
                            "to_port": permission.get("ToPort"),
                            "protocol": permission.get("IpProtocol"),
                            "sources": public_sources,
                        }
                    )
            lookup[group_id] = {
                "group_id": group_id,
                "group_name": group.get("GroupName"),
                "network_exposure_level": network_exposure_level,
                "ingress_rules": ingress_rules,
            }
        return lookup

    @staticmethod
    def _aws_fetch_vpc_public_lookup(ec2_client) -> Dict[str, bool]:
        lookup: Dict[str, bool] = {}
        try:
            response = ec2_client.describe_internet_gateways()
        except Exception:
            return lookup

        for gateway in response.get("InternetGateways", []):
            for attachment in gateway.get("Attachments", []):
                vpc_id = attachment.get("VpcId")
                if vpc_id:
                    lookup[vpc_id] = True
        return lookup

    @staticmethod
    def _merge_exposure_levels(values: List[Optional[str]]) -> Optional[str]:
        normalized = {str(value).strip().upper() for value in values if value}
        if not normalized:
            return None
        if "PUBLIC" in normalized:
            return "PUBLIC"
        if "MIXED" in normalized:
            return "MIXED"
        if "PRIVATE" in normalized:
            return "PRIVATE"
        if "UNKNOWN" in normalized:
            return "UNKNOWN"
        return None

    @staticmethod
    def _extract_first_present(payload: Dict[str, Any], keys: List[str]) -> Optional[str]:
        for key in keys:
            value = payload.get(key)
            if value:
                cleaned = str(value).strip()
                if cleaned:
                    return cleaned
        return None

    @classmethod
    def _oci_extract_ip_values(cls, payload: Dict[str, Any], keyword: str) -> List[str]:
        matches: List[str] = []
        target = keyword.lower()
        for key, value in payload.items():
            key_text = str(key).lower()
            if isinstance(value, dict):
                nested_matches = cls._oci_extract_ip_values(value, keyword)
                matches.extend(nested_matches)
                continue
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        matches.extend(cls._oci_extract_ip_values(item, keyword))
                        continue
                    candidate = str(item).strip()
                    if target in key_text and cls._looks_like_ip(candidate):
                        matches.append(candidate)
                continue
            if target not in key_text:
                continue
            if isinstance(value, str):
                candidate = value.strip()
                if cls._looks_like_ip(candidate):
                    matches.append(candidate)
        return cls._unique_strings(matches)

    @classmethod
    def _oci_extract_first_present_ci(cls, payload: Dict[str, Any], keys: List[str]) -> Optional[str]:
        wanted = {key.lower() for key in keys}
        for key, value in payload.items():
            if isinstance(value, dict):
                nested = cls._oci_extract_first_present_ci(value, keys)
                if nested:
                    return nested
                continue
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        nested = cls._oci_extract_first_present_ci(item, keys)
                        if nested:
                            return nested
                continue
            if str(key).lower() in wanted and value is not None:
                cleaned = str(value).strip()
                if cleaned:
                    return cleaned
        return None

    @classmethod
    def _oci_extract_bool_value(cls, payload: Dict[str, Any], keys: List[str]) -> Optional[bool]:
        raw_value = cls._oci_extract_first_present_ci(payload, keys)
        if raw_value is None:
            return None
        lowered = str(raw_value).strip().lower()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no"}:
            return False
        return None

    def _oci_collect_instance_network_metadata(
        self,
        compute_client,
        network_client,
        compartment_id: str,
        instance_ocid: str,
        instance_network_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from oci import pagination

        public_ips: List[str] = []
        private_ips: List[str] = []
        subnet_identifier: Optional[str] = None
        subnet_type = "UNKNOWN"
        nsg_ids: List[str] = []

        if instance_network_context is None:
            instance_network_context = self._build_oci_instance_network_context(compute_client, network_client)

        attachments_by_instance = instance_network_context["attachments_by_instance"]
        vnic_cache = instance_network_context["vnic_cache"]
        subnet_cache = instance_network_context["subnet_cache"]

        attachments = attachments_by_instance.get(compartment_id)
        if attachments is None:
            try:
                compartment_attachments = pagination.list_call_get_all_results(
                    compute_client.list_vnic_attachments,
                    compartment_id=compartment_id,
                    retry_strategy=None,
                ).data
            except Exception as exc:
                logger.warning(
                    "OCI VNIC attachment lookup failed for compartment %s while enriching instance %s: %s",
                    compartment_id,
                    instance_ocid,
                    exc,
                )
                return {}

            attachments = {}
            for attachment in compartment_attachments:
                attachment_instance_id = getattr(attachment, "instance_id", None)
                if not attachment_instance_id:
                    continue
                attachments.setdefault(str(attachment_instance_id), []).append(attachment)
            attachments_by_instance[compartment_id] = attachments

        instance_attachments = attachments.get(instance_ocid, [])

        for attachment in instance_attachments:
            vnic_id = getattr(attachment, "vnic_id", None)
            if not vnic_id:
                continue
            vnic = vnic_cache.get(vnic_id)
            if vnic is None:
                try:
                    vnic = network_client.get_vnic(vnic_id, retry_strategy=None).data
                    vnic_cache[vnic_id] = vnic
                except Exception as exc:
                    logger.warning("OCI VNIC lookup failed for instance %s VNIC %s: %s", instance_ocid, vnic_id, exc)
                    continue

            public_ip = getattr(vnic, "public_ip", None)
            private_ip = getattr(vnic, "private_ip", None)
            if public_ip:
                public_ips.append(str(public_ip))
            if private_ip:
                private_ips.append(str(private_ip))
            if subnet_identifier is None:
                subnet_identifier = getattr(vnic, "subnet_id", None)
            for nsg_id in getattr(vnic, "nsg_ids", []) or []:
                if nsg_id:
                    nsg_ids.append(str(nsg_id))

        if subnet_identifier:
            subnet = subnet_cache.get(subnet_identifier)
            if subnet is None:
                try:
                    subnet = network_client.get_subnet(subnet_identifier, retry_strategy=None).data
                    subnet_cache[subnet_identifier] = subnet
                except Exception as exc:
                    logger.warning("OCI subnet lookup failed for subnet %s: %s", subnet_identifier, exc)
                    subnet = None
            if subnet is not None:
                prohibit_public_ip_on_vnic = getattr(subnet, "prohibit_public_ip_on_vnic", None)
                if prohibit_public_ip_on_vnic is True:
                    subnet_type = "PRIVATE"
                elif prohibit_public_ip_on_vnic is False:
                    subnet_type = "PUBLIC"
                elif getattr(subnet, "display_name", None):
                    subnet_type = self._infer_subnet_type_from_name(subnet.display_name)

        return {
            "public_ip_addresses": self._unique_strings(public_ips),
            "private_ip_addresses": self._unique_strings(private_ips),
            "subnet_identifier": subnet_identifier,
            "subnet_type": subnet_type,
            "network_exposure_level": "PUBLIC" if public_ips else ("PRIVATE" if subnet_type == "PRIVATE" else "UNKNOWN"),
            "nsg_ids": self._unique_strings(nsg_ids),
        }

    @staticmethod
    def _build_oci_instance_network_context(compute_client, network_client) -> Dict[str, Any]:
        return {
            "compute_client": compute_client,
            "network_client": network_client,
            "attachments_by_instance": {},
            "vnic_cache": {},
            "subnet_cache": {},
        }

    @staticmethod
    def _merge_metadata_dicts(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
        merged = dict(base)
        for key, value in overlay.items():
            if value in (None, "", [], {}):
                continue
            existing = merged.get(key)
            if isinstance(existing, list) and isinstance(value, list):
                merged[key] = ResourceService._unique_strings(existing + value)
            elif not existing:
                merged[key] = value
            else:
                merged[key] = value
        return merged

    @staticmethod
    def _looks_like_ip(value: str) -> bool:
        try:
            ipaddress.ip_address(value)
            return True
        except ValueError:
            return False

    @staticmethod
    def _to_model(row: tuple) -> Resource:
        return Resource(
            resource_id=row[0],
            cloud_account_id=row[1],
            resource_type=row[2],
            resource_name=row[3],
            resource_identifier=row[4],
            region_code=row[5],
            service_name=row[6],
            lifecycle_state=row[7],
            tags_json=row[8],
            resource_metadata_json=row[9],
            public_ip_address=row[10],
            private_ip_address=row[11],
            subnet_identifier=row[12],
            subnet_type=row[13],
            network_exposure_level=row[14],
            load_balancer_visibility=row[15],
            bucket_public_access=row[16],
            db_endpoint_exposure=row[17],
            owner_tag=row[18],
            environment_tag=row[19],
            cost_center_tag=row[20],
            application_tag=row[21],
            business_unit_tag=row[22],
            canonical_resource_category=row[23],
            canonical_service_category=row[24],
            canonical_exposure_category=row[25],
            canonical_ownership_json=row[26],
            created_at=row[27],
            updated_at=row[28],
        )
