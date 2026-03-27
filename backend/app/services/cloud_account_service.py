from typing import Dict, List, Optional

import oracledb

from app.core.credentials_crypto import credential_cipher
from app.db.oracle import oracle_pool
from app.models.cloud_account import CloudAccount
from app.schemas.cloud_account import (
    CloudAccountCreateRequest,
    CredentialRotationResponse,
    CloudAccountResponse,
    CloudAccountUpdateRequest,
)
from app.services.audit_service import AuditService
from app.services.job_service import JobService


class CloudAccountService:
    def __init__(self) -> None:
        self.audit_service = AuditService()
        self.job_service = JobService()

    async def create_account(
        self,
        user_id: int,
        actor_email: str,
        payload: CloudAccountCreateRequest,
    ) -> CloudAccountResponse:
        encrypted_credentials = credential_cipher.encrypt(payload.credentials)

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    INSERT INTO mct_cloud_accounts (
                        user_id,
                        cloud_provider,
                        account_name,
                        account_identifier,
                        tenant_identifier,
                        region_code,
                        credentials_ref,
                        credentials_encrypted,
                        credentials_algorithm,
                        status
                    ) VALUES (
                        :user_id,
                        :cloud_provider,
                        :account_name,
                        :account_identifier,
                        :tenant_identifier,
                        :region_code,
                        :credentials_ref,
                        :credentials_encrypted,
                        :credentials_algorithm,
                        'ACTIVE'
                    )
                    """,
                    {
                        "user_id": user_id,
                        "cloud_provider": payload.cloud_provider,
                        "account_name": payload.account_name.strip(),
                        "account_identifier": payload.account_identifier.strip(),
                        "tenant_identifier": self._normalized_value(payload.tenant_identifier),
                        "region_code": self._normalized_value(payload.region_code),
                        "credentials_ref": self._normalized_value(payload.credentials_ref),
                        "credentials_encrypted": encrypted_credentials,
                        "credentials_algorithm": credential_cipher.current_algorithm,
                    },
                )
                await connection.commit()

        account = await self.get_account_by_identifier(
            user_id=user_id,
            cloud_provider=payload.cloud_provider,
            account_identifier=payload.account_identifier.strip(),
        )
        if account is None:
            raise ValueError("Cloud account creation failed")
        await self.audit_service.log_event(
            entity_name="MCT_CLOUD_ACCOUNTS",
            entity_key=str(account.cloud_account_id),
            action_name="CREATE_CLOUD_ACCOUNT",
            action_by=actor_email,
            action_notes=f"Created cloud account {account.account_name}",
            context={
                "cloud_provider": account.cloud_provider,
                "account_identifier": account.account_identifier,
                "credentials_algorithm": account.credentials_algorithm,
            },
        )
        return self._to_response(account)

    async def update_account(
        self,
        cloud_account_id: int,
        user_id: int,
        actor_email: str,
        payload: CloudAccountUpdateRequest,
    ) -> CloudAccountResponse:
        encrypted_credentials = credential_cipher.encrypt(payload.credentials)

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    UPDATE mct_cloud_accounts
                    SET cloud_provider = :cloud_provider,
                        account_name = :account_name,
                        account_identifier = :account_identifier,
                        tenant_identifier = :tenant_identifier,
                        region_code = :region_code,
                        credentials_ref = :credentials_ref,
                        credentials_encrypted = :credentials_encrypted,
                        credentials_algorithm = :credentials_algorithm,
                        status = :status,
                        updated_at = SYSTIMESTAMP
                    WHERE cloud_account_id = :cloud_account_id
                      AND user_id = :user_id
                    """,
                    {
                        "cloud_provider": payload.cloud_provider,
                        "account_name": payload.account_name.strip(),
                        "account_identifier": payload.account_identifier.strip(),
                        "tenant_identifier": self._normalized_value(payload.tenant_identifier),
                        "region_code": self._normalized_value(payload.region_code),
                        "credentials_ref": self._normalized_value(payload.credentials_ref),
                        "credentials_encrypted": encrypted_credentials,
                        "credentials_algorithm": credential_cipher.current_algorithm,
                        "status": payload.status,
                        "cloud_account_id": cloud_account_id,
                        "user_id": user_id,
                    },
                )
                if cursor.rowcount == 0:
                    raise ValueError("Cloud account not found")
                await connection.commit()

        account = await self.get_account_by_id(cloud_account_id=cloud_account_id, user_id=user_id)
        if account is None:
            raise ValueError("Cloud account update failed")
        await self.audit_service.log_event(
            entity_name="MCT_CLOUD_ACCOUNTS",
            entity_key=str(account.cloud_account_id),
            action_name="UPDATE_CLOUD_ACCOUNT",
            action_by=actor_email,
            action_notes=f"Updated cloud account {account.account_name}",
            context={
                "cloud_provider": account.cloud_provider,
                "status": account.status,
                "credentials_algorithm": account.credentials_algorithm,
            },
        )
        return self._to_response(account)

    async def list_accounts(self, user_id: int) -> List[CloudAccountResponse]:
        try:
            async with oracle_pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(
                        """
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
                            (
                                SELECT jr.job_request_id
                                FROM mct_job_requests jr
                                WHERE jr.cloud_account_id = mct_cloud_accounts.cloud_account_id
                                  AND jr.request_type = 'DISCOVERY'
                                ORDER BY jr.created_at DESC, jr.job_request_id DESC
                                FETCH FIRST 1 ROWS ONLY
                            ) AS latest_discovery_job_id,
                            (
                                SELECT jr.status
                                FROM mct_job_requests jr
                                WHERE jr.cloud_account_id = mct_cloud_accounts.cloud_account_id
                                  AND jr.request_type = 'DISCOVERY'
                                ORDER BY jr.created_at DESC, jr.job_request_id DESC
                                FETCH FIRST 1 ROWS ONLY
                            ) AS latest_discovery_db_status,
                            (
                                SELECT jr.payload_json
                                FROM mct_job_requests jr
                                WHERE jr.cloud_account_id = mct_cloud_accounts.cloud_account_id
                                  AND jr.request_type = 'DISCOVERY'
                                ORDER BY jr.created_at DESC, jr.job_request_id DESC
                                FETCH FIRST 1 ROWS ONLY
                            ) AS latest_discovery_payload_json,
                            (
                                SELECT jr.created_at
                                FROM mct_job_requests jr
                                WHERE jr.cloud_account_id = mct_cloud_accounts.cloud_account_id
                                  AND jr.request_type = 'DISCOVERY'
                                ORDER BY jr.created_at DESC, jr.job_request_id DESC
                                FETCH FIRST 1 ROWS ONLY
                            ) AS latest_discovery_created_at,
                            (
                                SELECT jr.processed_at
                                FROM mct_job_requests jr
                                WHERE jr.cloud_account_id = mct_cloud_accounts.cloud_account_id
                                  AND jr.request_type = 'DISCOVERY'
                                ORDER BY jr.created_at DESC, jr.job_request_id DESC
                                FETCH FIRST 1 ROWS ONLY
                            ) AS latest_discovery_processed_at,
                            (
                                SELECT dr.end_time
                                FROM mct_discovery_runs dr
                                WHERE dr.cloud_account_id = mct_cloud_accounts.cloud_account_id
                                  AND dr.status IN ('SUCCESS', 'PARTIAL')
                                ORDER BY dr.end_time DESC NULLS LAST, dr.run_id DESC
                                FETCH FIRST 1 ROWS ONLY
                            ) AS last_successful_sync_at,
                            (
                                SELECT dr.status
                                FROM mct_discovery_runs dr
                                WHERE dr.cloud_account_id = mct_cloud_accounts.cloud_account_id
                                ORDER BY dr.start_time DESC, dr.run_id DESC
                                FETCH FIRST 1 ROWS ONLY
                            ) AS last_discovery_run_status,
                            created_at,
                            updated_at
                        FROM mct_cloud_accounts
                        WHERE user_id = :user_id
                        ORDER BY updated_at DESC, cloud_account_id DESC
                        """,
                        {"user_id": user_id},
                    )
                    rows = await cursor.fetchall()
        except oracledb.DatabaseError as exc:
            if not self._is_missing_optional_table_error(exc):
                raise
            rows = await self._list_accounts_without_job_tables(user_id)

        items: List[CloudAccountResponse] = []
        for row in rows:
            account = self._to_model(
                (
                    row[0],
                    row[1],
                    row[2],
                    row[3],
                    row[4],
                    row[5],
                    row[6],
                    row[7],
                    row[8],
                    row[9],
                    row[10],
                    row[18],
                    row[19],
                )
            )
            items.append(
                self._to_response(
                    account,
                    summary=await self._build_discovery_summary(
                        latest_job_id=row[11],
                        latest_db_status=row[12],
                        latest_payload=row[13],
                        latest_created_at=row[14],
                        latest_processed_at=row[15],
                        last_successful_sync_at=row[16],
                        last_discovery_run_status=row[17],
                    ),
                )
            )
        return items

    async def _list_accounts_without_job_tables(self, user_id: int) -> List[tuple]:
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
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
                        NULL AS latest_discovery_job_id,
                        NULL AS latest_discovery_db_status,
                        NULL AS latest_discovery_payload_json,
                        NULL AS latest_discovery_created_at,
                        NULL AS latest_discovery_processed_at,
                        NULL AS last_successful_sync_at,
                        NULL AS last_discovery_run_status,
                        created_at,
                        updated_at
                    FROM mct_cloud_accounts
                    WHERE user_id = :user_id
                    ORDER BY updated_at DESC, cloud_account_id DESC
                    """,
                    {"user_id": user_id},
                )
                return await cursor.fetchall()

    async def delete_account(self, cloud_account_id: int, user_id: int, actor_email: str) -> None:
        account = await self.get_account_by_id(cloud_account_id=cloud_account_id, user_id=user_id)
        if account is None:
            raise ValueError("Cloud account not found")

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    DELETE FROM mct_cloud_accounts
                    WHERE cloud_account_id = :cloud_account_id
                      AND user_id = :user_id
                    """,
                    {"cloud_account_id": cloud_account_id, "user_id": user_id},
                )
                if cursor.rowcount == 0:
                    raise ValueError("Cloud account not found")
                await connection.commit()

        await self.audit_service.log_event(
            entity_name="MCT_CLOUD_ACCOUNTS",
            entity_key=str(cloud_account_id),
            action_name="DELETE_CLOUD_ACCOUNT",
            action_by=actor_email,
            action_notes=f"Deleted cloud account {account.account_name}",
            context={
                "cloud_provider": account.cloud_provider,
                "account_identifier": account.account_identifier,
            },
        )

    async def rotate_encryption_keys(self, user_id: int, actor_email: str) -> CredentialRotationResponse:
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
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
                    WHERE user_id = :user_id
                    ORDER BY cloud_account_id
                    """,
                    {"user_id": user_id},
                )
                rows = await cursor.fetchall()

            accounts = [self._to_model(row) for row in rows]
            rotated_count = 0
            skipped_count = 0
            failed_count = 0
            errors: List[str] = []

            for account in accounts:
                try:
                    if not credential_cipher.needs_rotation(account.credentials_encrypted):
                        skipped_count += 1
                        continue

                    rotated_payload = credential_cipher.rotate_ciphertext(account.credentials_encrypted)
                    async with connection.cursor() as cursor:
                        await cursor.execute(
                            """
                            UPDATE mct_cloud_accounts
                            SET credentials_encrypted = :credentials_encrypted,
                                credentials_algorithm = :credentials_algorithm,
                                updated_at = SYSTIMESTAMP
                            WHERE cloud_account_id = :cloud_account_id
                              AND user_id = :user_id
                            """,
                            {
                                "credentials_encrypted": rotated_payload,
                                "credentials_algorithm": credential_cipher.current_algorithm,
                                "cloud_account_id": account.cloud_account_id,
                                "user_id": user_id,
                            },
                        )
                    rotated_count += 1
                except Exception as exc:
                    failed_count += 1
                    errors.append(f"{account.account_name}: {exc}")

            await connection.commit()

        await self.audit_service.log_event(
            entity_name="MCT_CLOUD_ACCOUNTS",
            entity_key=str(user_id),
            action_name="ROTATE_CREDENTIAL_ENCRYPTION",
            action_by=actor_email,
            action_notes="Completed credential encryption rotation sweep",
            context={
                "rotated_count": rotated_count,
                "skipped_count": skipped_count,
                "failed_count": failed_count,
                "target_algorithm": credential_cipher.current_algorithm,
            },
        )

        return CredentialRotationResponse(
            message="Credential encryption rotation completed",
            rotated_count=rotated_count,
            skipped_count=skipped_count,
            failed_count=failed_count,
            target_algorithm=credential_cipher.current_algorithm,
            errors=errors,
        )

    async def get_account_by_id(self, cloud_account_id: int, user_id: int) -> Optional[CloudAccount]:
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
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
                      AND user_id = :user_id
                    """,
                    {"cloud_account_id": cloud_account_id, "user_id": user_id},
                )
                row = await cursor.fetchone()

        if row is None:
            return None
        return self._to_model(row)

    async def get_account_by_identifier(
        self,
        user_id: int,
        cloud_provider: str,
        account_identifier: str,
    ) -> Optional[CloudAccount]:
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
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
                    WHERE user_id = :user_id
                      AND cloud_provider = :cloud_provider
                      AND account_identifier = :account_identifier
                    """,
                    {
                        "user_id": user_id,
                        "cloud_provider": cloud_provider,
                        "account_identifier": account_identifier,
                    },
                )
                row = await cursor.fetchone()

        if row is None:
            return None
        return self._to_model(row)

    @staticmethod
    def _normalized_value(value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @staticmethod
    def _to_model(row: tuple) -> CloudAccount:
        return CloudAccount(
            cloud_account_id=row[0],
            user_id=row[1],
            cloud_provider=row[2],
            account_name=row[3],
            account_identifier=row[4],
            tenant_identifier=row[5],
            region_code=row[6],
            credentials_ref=row[7],
            credentials_encrypted=row[8],
            credentials_algorithm=row[9],
            status=row[10],
            created_at=row[11],
            updated_at=row[12],
        )

    @staticmethod
    def _is_missing_optional_table_error(exc: oracledb.DatabaseError) -> bool:
        message = str(exc).upper()
        return "ORA-00942" in message and (
            "MCT_JOB_REQUESTS" in message or "MCT_DISCOVERY_RUNS" in message
        )

    async def _build_discovery_summary(
        self,
        *,
        latest_job_id,
        latest_db_status,
        latest_payload,
        latest_created_at,
        latest_processed_at,
        last_successful_sync_at,
        last_discovery_run_status,
    ) -> Dict[str, Optional[object]]:
        payload = await self.job_service._deserialize_payload(latest_payload)  # pylint: disable=protected-access
        latest_db_status_text = str(latest_db_status) if latest_db_status is not None else None
        latest_ui_status = (
            self.job_service._derive_ui_status(latest_db_status_text, payload)  # pylint: disable=protected-access
            if latest_db_status_text
            else None
        )
        return {
            "latest_discovery_job_id": int(latest_job_id) if latest_job_id is not None else None,
            "latest_discovery_db_status": latest_db_status_text,
            "latest_discovery_ui_status": latest_ui_status,
            "latest_discovery_progress": int(payload.get("progress_percent", 0)) if latest_job_id is not None else None,
            "latest_discovery_message": payload.get("message") or payload.get("current_step"),
            "latest_discovery_started_at": self.job_service._coalesce_datetime(  # pylint: disable=protected-access
                payload.get("started_at"),
                latest_created_at,
            ),
            "latest_discovery_completed_at": self.job_service._coalesce_datetime(  # pylint: disable=protected-access
                payload.get("completed_at"),
                latest_processed_at,
            ),
            "last_successful_sync_at": last_successful_sync_at,
            "last_discovery_run_status": str(last_discovery_run_status) if last_discovery_run_status else None,
        }

    @staticmethod
    def _to_response(
        account: CloudAccount,
        summary: Optional[Dict[str, Optional[object]]] = None,
    ) -> CloudAccountResponse:
        summary = summary or {}
        return CloudAccountResponse(
            cloud_account_id=account.cloud_account_id,
            user_id=account.user_id,
            cloud_provider=account.cloud_provider,
            account_name=account.account_name,
            account_identifier=account.account_identifier,
            tenant_identifier=account.tenant_identifier,
            region_code=account.region_code,
            credentials_ref=account.credentials_ref,
            credentials_algorithm=account.credentials_algorithm,
            status=account.status,
            latest_discovery_job_id=summary.get("latest_discovery_job_id"),
            latest_discovery_db_status=summary.get("latest_discovery_db_status"),
            latest_discovery_ui_status=summary.get("latest_discovery_ui_status"),
            latest_discovery_progress=summary.get("latest_discovery_progress"),
            latest_discovery_message=summary.get("latest_discovery_message"),
            latest_discovery_started_at=summary.get("latest_discovery_started_at"),
            latest_discovery_completed_at=summary.get("latest_discovery_completed_at"),
            last_successful_sync_at=summary.get("last_successful_sync_at"),
            last_discovery_run_status=summary.get("last_discovery_run_status"),
            created_at=account.created_at,
            updated_at=account.updated_at,
        )
