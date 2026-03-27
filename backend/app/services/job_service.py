import inspect
import json
from datetime import datetime
from typing import Any, Dict, Optional

import oracledb

from app.db.oracle import oracle_pool
from app.schemas.resource import (
    DiscoveryJobEnqueueResponse,
    DiscoveryJobStatusResponse,
    JobLogEntryResponse,
    PartialFailureResponse,
)


_IN_MEMORY_JOBS: Dict[int, Dict[str, Any]] = {}
_NEXT_IN_MEMORY_JOB_ID = 1_000_000


class JobService:
    ACTIVE_STATUSES = {"PENDING", "RUNNING"}

    async def recover_orphaned_jobs(self) -> int:
        recovery_message = "Discovery was cancelled because the backend service restarted."
        recovered_count = 0
        try:
            async with oracle_pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(
                        """
                        SELECT
                            job_request_id,
                            payload_json
                        FROM mct_job_requests
                        WHERE request_type = 'DISCOVERY'
                          AND status IN ('PENDING', 'RUNNING')
                        """
                    )
                    rows = await cursor.fetchall()

                    for row in rows:
                        payload = await self._deserialize_payload(row[1])
                        logs = list(payload.get("logs", []))
                        logs.append(self._build_log_entry(level="WARNING", message=recovery_message))
                        payload["logs"] = logs[-50:]
                        payload["progress_percent"] = 100
                        payload["current_step"] = "Discovery cancelled"
                        payload["message"] = recovery_message
                        payload["final_status"] = "CANCELLED"
                        payload["completed_at"] = datetime.utcnow().isoformat()
                        if not payload.get("started_at"):
                            payload["started_at"] = datetime.utcnow().isoformat()

                        await cursor.execute(
                            """
                            UPDATE mct_job_requests
                            SET status = 'CANCELLED',
                                payload_json = :payload_json,
                                processed_at = SYSTIMESTAMP,
                                error_message = :error_message
                            WHERE job_request_id = :job_request_id
                            """,
                            {
                                "payload_json": json.dumps(payload),
                                "error_message": recovery_message,
                                "job_request_id": int(row[0]),
                            },
                        )
                        recovered_count += 1
                await connection.commit()
        except oracledb.DatabaseError as exc:
            if not self._is_missing_job_table_error(exc):
                raise
            recovered_count = 0
            for job in _IN_MEMORY_JOBS.values():
                if str(job.get("request_type") or "").upper() != "DISCOVERY":
                    continue
                if str(job.get("db_status") or "").upper() not in self.ACTIVE_STATUSES:
                    continue
                payload = dict(job.get("payload", {}))
                logs = list(payload.get("logs", []))
                logs.append(self._build_log_entry(level="WARNING", message=recovery_message))
                payload["logs"] = logs[-50:]
                payload["progress_percent"] = 100
                payload["current_step"] = "Discovery cancelled"
                payload["message"] = recovery_message
                payload["final_status"] = "CANCELLED"
                payload["completed_at"] = datetime.utcnow().isoformat()
                if not payload.get("started_at"):
                    payload["started_at"] = datetime.utcnow().isoformat()
                job["db_status"] = "CANCELLED"
                job["payload"] = payload
                job["processed_at"] = datetime.utcnow()
                job["error_message"] = recovery_message
                recovered_count += 1
        return recovered_count

    async def cancel_job(
        self,
        job_request_id: int,
        user_id: int,
        *,
        message: str = "Discovery cancelled by user.",
    ) -> Optional[DiscoveryJobStatusResponse]:
        try:
            row = await self._fetch_one(
                """
                SELECT
                    jr.job_request_id,
                    jr.cloud_account_id,
                    jr.request_type,
                    jr.status,
                    jr.payload_json,
                    jr.created_at,
                    jr.processed_at,
                    jr.error_message,
                    (
                        SELECT dr.end_time
                        FROM mct_discovery_runs dr
                        WHERE dr.cloud_account_id = jr.cloud_account_id
                          AND dr.status IN ('SUCCESS', 'PARTIAL')
                        ORDER BY dr.end_time DESC NULLS LAST, dr.run_id DESC
                        FETCH FIRST 1 ROWS ONLY
                    ) AS last_successful_sync_at
                FROM mct_job_requests jr
                JOIN mct_cloud_accounts ca
                  ON ca.cloud_account_id = jr.cloud_account_id
                WHERE jr.job_request_id = :job_request_id
                  AND ca.user_id = :user_id
                """,
                {"job_request_id": job_request_id, "user_id": user_id},
            )
            if row is None:
                return None
            payload = await self._deserialize_payload(row[4])
            logs = list(payload.get("logs", []))
            logs.append(self._build_log_entry(level="WARNING", message=message))
            payload["logs"] = logs[-50:]
            payload["progress_percent"] = 100
            payload["current_step"] = "Discovery cancelled"
            payload["message"] = message
            payload["final_status"] = "CANCELLED"
            payload["completed_at"] = datetime.utcnow().isoformat()
            if not payload.get("started_at"):
                payload["started_at"] = datetime.utcnow().isoformat()

            async with oracle_pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(
                        """
                        UPDATE mct_job_requests
                        SET status = 'CANCELLED',
                            payload_json = :payload_json,
                            processed_at = SYSTIMESTAMP,
                            error_message = :error_message
                        WHERE job_request_id = :job_request_id
                        """,
                        {
                            "payload_json": json.dumps(payload),
                            "error_message": message,
                            "job_request_id": job_request_id,
                        },
                    )
                await connection.commit()
            return await self.get_job_status(job_request_id, user_id)
        except oracledb.DatabaseError as exc:
            if not self._is_missing_job_table_error(exc):
                raise
            job = _IN_MEMORY_JOBS.get(job_request_id)
            if job is None or job.get("user_id") != user_id:
                return None
            payload = dict(job.get("payload", {}))
            logs = list(payload.get("logs", []))
            logs.append(self._build_log_entry(level="WARNING", message=message))
            payload["logs"] = logs[-50:]
            payload["progress_percent"] = 100
            payload["current_step"] = "Discovery cancelled"
            payload["message"] = message
            payload["final_status"] = "CANCELLED"
            payload["completed_at"] = datetime.utcnow().isoformat()
            if not payload.get("started_at"):
                payload["started_at"] = datetime.utcnow().isoformat()
            job["db_status"] = "CANCELLED"
            job["payload"] = payload
            job["processed_at"] = datetime.utcnow()
            job["error_message"] = message
            return self._build_status_response_from_memory(job)

    async def get_active_discovery_job_for_account(
        self,
        cloud_account_id: int,
        user_id: int,
    ) -> Optional[DiscoveryJobStatusResponse]:
        query = """
            SELECT
                jr.job_request_id,
                jr.cloud_account_id,
                jr.request_type,
                jr.status,
                jr.payload_json,
                jr.created_at,
                jr.processed_at,
                jr.error_message,
                (
                    SELECT dr.end_time
                    FROM mct_discovery_runs dr
                    WHERE dr.cloud_account_id = jr.cloud_account_id
                      AND dr.status IN ('SUCCESS', 'PARTIAL')
                    ORDER BY dr.end_time DESC NULLS LAST, dr.run_id DESC
                    FETCH FIRST 1 ROWS ONLY
                ) AS last_successful_sync_at
            FROM mct_job_requests jr
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = jr.cloud_account_id
            WHERE jr.cloud_account_id = :cloud_account_id
              AND ca.user_id = :user_id
              AND jr.request_type = 'DISCOVERY'
              AND jr.status IN ('PENDING', 'RUNNING')
            ORDER BY jr.created_at DESC, jr.job_request_id DESC
            FETCH FIRST 1 ROWS ONLY
        """
        try:
            row = await self._fetch_one(
                query,
                {"cloud_account_id": cloud_account_id, "user_id": user_id},
            )
            if row is None:
                return None
            return self._build_status_response(row)
        except oracledb.DatabaseError as exc:
            if not self._is_missing_job_table_error(exc):
                raise
            return self._get_in_memory_active_job(cloud_account_id, user_id)

    async def enqueue_discovery_job(
        self,
        cloud_account_id: int,
        requested_by: str,
        user_id: Optional[int] = None,
    ) -> DiscoveryJobEnqueueResponse:
        payload = {
            "progress_percent": 5,
            "current_step": "Queued for discovery",
            "message": "Discovery job queued.",
            "resource_count": 0,
            "errors": [],
            "partial_failures": [],
            "logs": [
                self._build_log_entry(
                    level="INFO",
                    message="Discovery request queued.",
                )
            ],
        }
        payload_json = json.dumps(payload)

        try:
            async with oracle_pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(
                        """
                        INSERT INTO mct_job_requests (
                            cloud_account_id,
                            request_type,
                            status,
                            payload_json,
                            requested_by
                        ) VALUES (
                            :cloud_account_id,
                            'DISCOVERY',
                            'PENDING',
                            :payload_json,
                            :requested_by
                        )
                        """,
                        {
                            "cloud_account_id": cloud_account_id,
                            "payload_json": payload_json,
                            "requested_by": requested_by or "SYSTEM",
                        },
                    )
                    await cursor.execute(
                        """
                        SELECT
                            job_request_id,
                            cloud_account_id,
                            request_type,
                            status,
                            payload_json,
                            created_at,
                            processed_at,
                            error_message,
                            (
                                SELECT dr.end_time
                                FROM mct_discovery_runs dr
                                WHERE dr.cloud_account_id = :cloud_account_id
                                  AND dr.status IN ('SUCCESS', 'PARTIAL')
                                ORDER BY dr.end_time DESC NULLS LAST, dr.run_id DESC
                                FETCH FIRST 1 ROWS ONLY
                            ) AS last_successful_sync_at
                        FROM mct_job_requests
                        WHERE cloud_account_id = :cloud_account_id
                          AND request_type = 'DISCOVERY'
                        ORDER BY job_request_id DESC
                        FETCH FIRST 1 ROWS ONLY
                        """,
                        {"cloud_account_id": cloud_account_id},
                    )
                    row = await cursor.fetchone()
                await connection.commit()

            status_response = self._build_status_response(row)
        except oracledb.DatabaseError as exc:
            if not self._is_missing_job_table_error(exc):
                raise
            status_response = self._enqueue_in_memory_job(
                cloud_account_id=cloud_account_id,
                user_id=user_id,
                requested_by=requested_by,
                payload=payload,
            )
        return DiscoveryJobEnqueueResponse(
            accepted=True,
            message="Discovery job queued.",
            job_request_id=status_response.job_request_id,
            cloud_account_id=status_response.cloud_account_id,
            request_type="DISCOVERY",
            db_status=status_response.db_status,
            ui_status=status_response.ui_status,
            progress_percent=status_response.progress_percent,
            current_step=status_response.current_step,
            run_id=status_response.run_id,
            resource_count=status_response.resource_count,
            started_at=status_response.started_at,
            completed_at=status_response.completed_at,
            last_successful_sync_at=status_response.last_successful_sync_at,
        )

    async def mark_running(
        self,
        job_request_id: int,
        *,
        message: str,
    ) -> None:
        await self.update_job_progress(
            job_request_id,
            db_status="RUNNING",
            progress_percent=10,
            current_step="Discovery started",
            message=message,
            level="INFO",
            set_started_at=True,
        )

    async def update_job_progress(
        self,
        job_request_id: int,
        *,
        db_status: Optional[str] = None,
        progress_percent: Optional[int] = None,
        current_step: Optional[str] = None,
        message: Optional[str] = None,
        level: str = "INFO",
        run_id: Optional[int] = None,
        resource_count: Optional[int] = None,
        errors: Optional[list[str]] = None,
        partial_failure: Optional[Dict[str, Any]] = None,
        set_started_at: bool = False,
        final_status: Optional[str] = None,
        completed: bool = False,
    ) -> None:
        try:
            row = await self._fetch_job_row(job_request_id)
        except oracledb.DatabaseError as exc:
            if not self._is_missing_job_table_error(exc):
                raise
            await self._update_in_memory_job_progress(
                job_request_id,
                db_status=db_status,
                progress_percent=progress_percent,
                current_step=current_step,
                message=message,
                level=level,
                run_id=run_id,
                resource_count=resource_count,
                errors=errors,
                partial_failure=partial_failure,
                set_started_at=set_started_at,
                final_status=final_status,
                completed=completed,
            )
            return
        if row is None:
            return

        payload = await self._deserialize_payload(row[4])
        logs = payload.get("logs", [])
        if message:
            logs.append(self._build_log_entry(level=level, message=message))
        payload["logs"] = logs[-50:]

        if progress_percent is not None:
            payload["progress_percent"] = max(0, min(100, int(progress_percent)))
        if current_step is not None:
            payload["current_step"] = current_step
        if message is not None:
            payload["message"] = message
        if run_id is not None:
            payload["run_id"] = run_id
        if resource_count is not None:
            payload["resource_count"] = int(resource_count)
        if errors:
            merged_errors = list(payload.get("errors", []))
            for error in errors:
                if error and error not in merged_errors:
                    merged_errors.append(error)
            payload["errors"] = merged_errors
        if partial_failure:
            partial_failures = list(payload.get("partial_failures", []))
            partial_failures.append(partial_failure)
            payload["partial_failures"] = partial_failures
        if set_started_at and not payload.get("started_at"):
            payload["started_at"] = datetime.utcnow().isoformat()
        if final_status is not None:
            payload["final_status"] = final_status
        if completed:
            payload["completed_at"] = datetime.utcnow().isoformat()

        effective_db_status = db_status or row[3]
        error_message = "\n".join(payload.get("errors", [])) if payload.get("errors") else None

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    UPDATE mct_job_requests
                    SET status = :status,
                        payload_json = :payload_json,
                        processed_at = CASE
                            WHEN :completed = 1 THEN SYSTIMESTAMP
                            ELSE processed_at
                        END,
                        error_message = :error_message
                    WHERE job_request_id = :job_request_id
                    """,
                    {
                        "status": effective_db_status,
                        "payload_json": json.dumps(payload),
                        "completed": 1 if completed else 0,
                        "error_message": error_message,
                        "job_request_id": job_request_id,
                    },
                )
            await connection.commit()

    async def mark_completed(
        self,
        job_request_id: int,
        *,
        final_status: str,
        message: str,
        run_id: Optional[int],
        resource_count: int,
        errors: Optional[list[str]] = None,
        partial_failures: Optional[list[Dict[str, Any]]] = None,
    ) -> None:
        try:
            row = await self._fetch_job_row(job_request_id)
        except oracledb.DatabaseError as exc:
            if not self._is_missing_job_table_error(exc):
                raise
            await self._mark_in_memory_job_completed(
                job_request_id,
                final_status=final_status,
                message=message,
                run_id=run_id,
                resource_count=resource_count,
                errors=errors,
                partial_failures=partial_failures,
            )
            return
        if row is None:
            return

        payload = await self._deserialize_payload(row[4])
        logs = list(payload.get("logs", []))
        logs.append(self._build_log_entry(level="INFO", message=message))
        payload["logs"] = logs[-50:]
        payload["progress_percent"] = 100
        payload["current_step"] = "Discovery finished"
        payload["message"] = message
        payload["run_id"] = run_id
        payload["resource_count"] = int(resource_count)
        payload["errors"] = errors or []
        payload["partial_failures"] = partial_failures or []
        payload["final_status"] = final_status
        payload["completed_at"] = datetime.utcnow().isoformat()
        if not payload.get("started_at"):
            payload["started_at"] = datetime.utcnow().isoformat()

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    UPDATE mct_job_requests
                    SET status = 'COMPLETED',
                        payload_json = :payload_json,
                        processed_at = SYSTIMESTAMP,
                        error_message = :error_message
                    WHERE job_request_id = :job_request_id
                    """,
                    {
                        "payload_json": json.dumps(payload),
                        "error_message": "\n".join(errors or []) if errors else None,
                        "job_request_id": job_request_id,
                    },
                )
            await connection.commit()

    async def mark_failed(
        self,
        job_request_id: int,
        *,
        message: str,
        run_id: Optional[int] = None,
        errors: Optional[list[str]] = None,
    ) -> None:
        try:
            row = await self._fetch_job_row(job_request_id)
        except oracledb.DatabaseError as exc:
            if not self._is_missing_job_table_error(exc):
                raise
            await self._mark_in_memory_job_failed(
                job_request_id,
                message=message,
                run_id=run_id,
                errors=errors,
            )
            return
        if row is None:
            return

        payload = await self._deserialize_payload(row[4])
        merged_errors = list(payload.get("errors", []))
        for error in errors or [message]:
            if error and error not in merged_errors:
                merged_errors.append(error)

        logs = list(payload.get("logs", []))
        logs.append(self._build_log_entry(level="ERROR", message=message))
        payload["logs"] = logs[-50:]
        payload["progress_percent"] = 100
        payload["current_step"] = "Discovery failed"
        payload["message"] = message
        payload["run_id"] = run_id
        payload["errors"] = merged_errors
        payload["final_status"] = "FAILED"
        payload["completed_at"] = datetime.utcnow().isoformat()
        if not payload.get("started_at"):
            payload["started_at"] = datetime.utcnow().isoformat()

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    UPDATE mct_job_requests
                    SET status = 'FAILED',
                        payload_json = :payload_json,
                        processed_at = SYSTIMESTAMP,
                        error_message = :error_message
                    WHERE job_request_id = :job_request_id
                    """,
                    {
                        "payload_json": json.dumps(payload),
                        "error_message": "\n".join(merged_errors) if merged_errors else message,
                        "job_request_id": job_request_id,
                    },
                )
            await connection.commit()

    async def get_job_status(
        self,
        job_request_id: int,
        user_id: int,
    ) -> Optional[DiscoveryJobStatusResponse]:
        try:
            row = await self._fetch_one(
                """
                SELECT
                    jr.job_request_id,
                    jr.cloud_account_id,
                    jr.request_type,
                    jr.status,
                    jr.payload_json,
                    jr.created_at,
                    jr.processed_at,
                    jr.error_message,
                    (
                        SELECT dr.end_time
                        FROM mct_discovery_runs dr
                        WHERE dr.cloud_account_id = jr.cloud_account_id
                          AND dr.status IN ('SUCCESS', 'PARTIAL')
                        ORDER BY dr.end_time DESC NULLS LAST, dr.run_id DESC
                        FETCH FIRST 1 ROWS ONLY
                    ) AS last_successful_sync_at
                FROM mct_job_requests jr
                JOIN mct_cloud_accounts ca
                  ON ca.cloud_account_id = jr.cloud_account_id
                WHERE jr.job_request_id = :job_request_id
                  AND ca.user_id = :user_id
                """,
                {"job_request_id": job_request_id, "user_id": user_id},
            )
            if row is None:
                return None
            return self._build_status_response(row)
        except oracledb.DatabaseError as exc:
            if not self._is_missing_job_table_error(exc):
                raise
            return self._get_in_memory_job_status(job_request_id, user_id)

    async def _fetch_job_row(self, job_request_id: int) -> Optional[tuple]:
        return await self._fetch_one(
            """
            SELECT
                jr.job_request_id,
                jr.cloud_account_id,
                jr.request_type,
                jr.status,
                jr.payload_json,
                jr.created_at,
                jr.processed_at,
                jr.error_message
            FROM mct_job_requests jr
            WHERE jr.job_request_id = :job_request_id
            """,
            {"job_request_id": job_request_id},
        )

    async def _fetch_one(self, query: str, params: Dict[str, Any]) -> Optional[tuple]:
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(query, params)
                return await cursor.fetchone()

    def _build_status_response(self, row: tuple) -> DiscoveryJobStatusResponse:
        payload = self._deserialize_payload_sync(row[4])
        errors = list(payload.get("errors", []))
        if row[7]:
            row_error = str(row[7]).strip()
            if row_error and row_error not in errors:
                errors.append(row_error)

        logs = [
            JobLogEntryResponse(
                timestamp=str(log.get("timestamp", "")),
                level=str(log.get("level", "INFO")),
                message=str(log.get("message", "")),
            )
            for log in payload.get("logs", [])
            if isinstance(log, dict)
        ]
        partial_failures = [
            PartialFailureResponse(
                scope_type=str(item.get("scope_type", "service")),
                scope_name=str(item.get("scope_name", "unknown")),
                status=str(item.get("status", "FAILED")),
                message=str(item.get("message", "")),
            )
            for item in payload.get("partial_failures", [])
            if isinstance(item, dict)
        ]

        return DiscoveryJobStatusResponse(
            job_request_id=int(row[0]),
            cloud_account_id=int(row[1]),
            request_type=str(row[2]),
            db_status=str(row[3]),
            ui_status=self._derive_ui_status(str(row[3]), payload),
            progress_percent=int(payload.get("progress_percent", self._default_progress(str(row[3])))),
            current_step=payload.get("current_step"),
            message=payload.get("message"),
            run_id=int(payload["run_id"]) if payload.get("run_id") is not None else None,
            resource_count=int(payload.get("resource_count", 0)),
            logs=logs,
            errors=errors,
            partial_failures=partial_failures,
            started_at=self._coalesce_datetime(payload.get("started_at"), row[5]),
            completed_at=self._coalesce_datetime(payload.get("completed_at"), row[6]),
            last_successful_sync_at=row[8],
        )

    def _build_status_response_from_memory(self, job: Dict[str, Any]) -> DiscoveryJobStatusResponse:
        payload = dict(job.get("payload", {}))
        errors = list(payload.get("errors", []))
        error_message = job.get("error_message")
        if error_message and error_message not in errors:
            errors.append(error_message)
        logs = [
            JobLogEntryResponse(
                timestamp=str(log.get("timestamp", "")),
                level=str(log.get("level", "INFO")),
                message=str(log.get("message", "")),
            )
            for log in payload.get("logs", [])
            if isinstance(log, dict)
        ]
        partial_failures = [
            PartialFailureResponse(
                scope_type=str(item.get("scope_type", "service")),
                scope_name=str(item.get("scope_name", "unknown")),
                status=str(item.get("status", "FAILED")),
                message=str(item.get("message", "")),
            )
            for item in payload.get("partial_failures", [])
            if isinstance(item, dict)
        ]
        db_status = str(job.get("db_status") or "PENDING")
        return DiscoveryJobStatusResponse(
            job_request_id=int(job["job_request_id"]),
            cloud_account_id=int(job["cloud_account_id"]),
            request_type=str(job.get("request_type") or "DISCOVERY"),
            db_status=db_status,
            ui_status=self._derive_ui_status(db_status, payload),
            progress_percent=int(payload.get("progress_percent", self._default_progress(db_status))),
            current_step=payload.get("current_step"),
            message=payload.get("message"),
            run_id=int(payload["run_id"]) if payload.get("run_id") is not None else None,
            resource_count=int(payload.get("resource_count", 0)),
            logs=logs,
            errors=errors,
            partial_failures=partial_failures,
            started_at=self._coalesce_datetime(payload.get("started_at"), job.get("created_at")),
            completed_at=self._coalesce_datetime(payload.get("completed_at"), job.get("processed_at")),
            last_successful_sync_at=job.get("last_successful_sync_at"),
        )

    async def _deserialize_payload(self, raw_payload: Any) -> Dict[str, Any]:
        return self._deserialize_payload_sync(await self._read_lob_text(raw_payload))

    def _deserialize_payload_sync(self, raw_payload: Any) -> Dict[str, Any]:
        if raw_payload is None:
            return {}
        read_method = getattr(raw_payload, "read", None)
        if callable(read_method):
            read_result = read_method()
            if inspect.isawaitable(read_result):
                return {}
            raw_payload = read_result
        if isinstance(raw_payload, str):
            payload_text = raw_payload
        else:
            payload_text = str(raw_payload)
        payload_text = payload_text.strip()
        if not payload_text:
            return {}
        try:
            loaded = json.loads(payload_text)
        except json.JSONDecodeError:
            return {}
        return loaded if isinstance(loaded, dict) else {}

    async def _read_lob_text(self, value: Any) -> Any:
        if value is None:
            return None
        read_method = getattr(value, "read", None)
        if callable(read_method):
            result = read_method()
            if inspect.isawaitable(result):
                return await result
            return result
        return value

    @staticmethod
    def _build_log_entry(*, level: str, message: str) -> Dict[str, str]:
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "level": level.upper(),
            "message": message,
        }

    @staticmethod
    def _derive_ui_status(db_status: str, payload: Dict[str, Any]) -> str:
        normalized = (db_status or "").upper()
        final_status = str(payload.get("final_status", "")).upper()
        if normalized == "PENDING":
            return "QUEUED"
        if normalized == "RUNNING":
            return "RUNNING"
        if normalized == "COMPLETED" and final_status == "PARTIAL":
            return "PARTIAL_SUCCESS"
        if normalized == "COMPLETED":
            return "COMPLETED"
        if normalized == "FAILED":
            return "FAILED"
        if normalized == "CANCELLED":
            return "CANCELLED"
        return "QUEUED"

    @staticmethod
    def _default_progress(db_status: str) -> int:
        normalized = (db_status or "").upper()
        if normalized == "PENDING":
            return 5
        if normalized == "RUNNING":
            return 25
        return 100

    @staticmethod
    def _is_missing_job_table_error(exc: oracledb.DatabaseError) -> bool:
        message = str(exc).upper()
        return "ORA-00942" in message and (
            "MCT_JOB_REQUESTS" in message or "MCT_DISCOVERY_RUNS" in message
        )

    def _get_in_memory_active_job(
        self,
        cloud_account_id: int,
        user_id: int,
    ) -> Optional[DiscoveryJobStatusResponse]:
        matching_jobs = [
            job for job in _IN_MEMORY_JOBS.values()
            if job["cloud_account_id"] == cloud_account_id
            and job.get("user_id") == user_id
            and str(job.get("request_type") or "").upper() == "DISCOVERY"
            and str(job.get("db_status") or "").upper() in self.ACTIVE_STATUSES
        ]
        if not matching_jobs:
            return None
        latest_job = sorted(matching_jobs, key=lambda item: item["job_request_id"], reverse=True)[0]
        return self._build_status_response_from_memory(latest_job)

    def _enqueue_in_memory_job(
        self,
        *,
        cloud_account_id: int,
        user_id: Optional[int],
        requested_by: str,
        payload: Dict[str, Any],
    ) -> DiscoveryJobStatusResponse:
        global _NEXT_IN_MEMORY_JOB_ID
        _NEXT_IN_MEMORY_JOB_ID += 1
        now = datetime.utcnow()
        job = {
            "job_request_id": _NEXT_IN_MEMORY_JOB_ID,
            "cloud_account_id": cloud_account_id,
            "user_id": user_id,
            "requested_by": requested_by or "SYSTEM",
            "request_type": "DISCOVERY",
            "db_status": "PENDING",
            "payload": dict(payload),
            "created_at": now,
            "processed_at": None,
            "error_message": None,
            "last_successful_sync_at": None,
        }
        _IN_MEMORY_JOBS[job["job_request_id"]] = job
        return self._build_status_response_from_memory(job)

    def _get_in_memory_job_status(
        self,
        job_request_id: int,
        user_id: int,
    ) -> Optional[DiscoveryJobStatusResponse]:
        job = _IN_MEMORY_JOBS.get(job_request_id)
        if job is None or job.get("user_id") != user_id:
            return None
        return self._build_status_response_from_memory(job)

    async def _update_in_memory_job_progress(
        self,
        job_request_id: int,
        *,
        db_status: Optional[str] = None,
        progress_percent: Optional[int] = None,
        current_step: Optional[str] = None,
        message: Optional[str] = None,
        level: str = "INFO",
        run_id: Optional[int] = None,
        resource_count: Optional[int] = None,
        errors: Optional[list[str]] = None,
        partial_failure: Optional[Dict[str, Any]] = None,
        set_started_at: bool = False,
        final_status: Optional[str] = None,
        completed: bool = False,
    ) -> None:
        job = _IN_MEMORY_JOBS.get(job_request_id)
        if job is None:
            return
        payload = dict(job.get("payload", {}))
        logs = list(payload.get("logs", []))
        if message:
            logs.append(self._build_log_entry(level=level, message=message))
        payload["logs"] = logs[-50:]
        if progress_percent is not None:
            payload["progress_percent"] = max(0, min(100, int(progress_percent)))
        if current_step is not None:
            payload["current_step"] = current_step
        if message is not None:
            payload["message"] = message
        if run_id is not None:
            payload["run_id"] = run_id
        if resource_count is not None:
            payload["resource_count"] = int(resource_count)
        if errors:
            merged_errors = list(payload.get("errors", []))
            for error in errors:
                if error and error not in merged_errors:
                    merged_errors.append(error)
            payload["errors"] = merged_errors
            job["error_message"] = "\n".join(merged_errors)
        if partial_failure:
            partial_failures = list(payload.get("partial_failures", []))
            partial_failures.append(partial_failure)
            payload["partial_failures"] = partial_failures
        if set_started_at and not payload.get("started_at"):
            payload["started_at"] = datetime.utcnow().isoformat()
        if final_status is not None:
            payload["final_status"] = final_status
        if completed:
            payload["completed_at"] = datetime.utcnow().isoformat()
            job["processed_at"] = datetime.utcnow()
        job["db_status"] = db_status or job.get("db_status") or "PENDING"
        job["payload"] = payload

    async def _mark_in_memory_job_completed(
        self,
        job_request_id: int,
        *,
        final_status: str,
        message: str,
        run_id: Optional[int],
        resource_count: int,
        errors: Optional[list[str]] = None,
        partial_failures: Optional[list[Dict[str, Any]]] = None,
    ) -> None:
        job = _IN_MEMORY_JOBS.get(job_request_id)
        if job is None:
            return
        payload = dict(job.get("payload", {}))
        logs = list(payload.get("logs", []))
        logs.append(self._build_log_entry(level="INFO", message=message))
        payload["logs"] = logs[-50:]
        payload["progress_percent"] = 100
        payload["current_step"] = "Discovery finished"
        payload["message"] = message
        payload["run_id"] = run_id
        payload["resource_count"] = int(resource_count)
        payload["errors"] = errors or []
        payload["partial_failures"] = partial_failures or []
        payload["final_status"] = final_status
        payload["completed_at"] = datetime.utcnow().isoformat()
        if not payload.get("started_at"):
            payload["started_at"] = datetime.utcnow().isoformat()
        job["db_status"] = "COMPLETED"
        job["payload"] = payload
        job["processed_at"] = datetime.utcnow()
        job["error_message"] = "\n".join(errors or []) if errors else None
        if final_status.upper() in {"SUCCESS", "PARTIAL"}:
            job["last_successful_sync_at"] = job["processed_at"]

    async def _mark_in_memory_job_failed(
        self,
        job_request_id: int,
        *,
        message: str,
        run_id: Optional[int] = None,
        errors: Optional[list[str]] = None,
    ) -> None:
        job = _IN_MEMORY_JOBS.get(job_request_id)
        if job is None:
            return
        payload = dict(job.get("payload", {}))
        merged_errors = list(payload.get("errors", []))
        for error in errors or [message]:
            if error and error not in merged_errors:
                merged_errors.append(error)
        logs = list(payload.get("logs", []))
        logs.append(self._build_log_entry(level="ERROR", message=message))
        payload["logs"] = logs[-50:]
        payload["progress_percent"] = 100
        payload["current_step"] = "Discovery failed"
        payload["message"] = message
        payload["run_id"] = run_id
        payload["errors"] = merged_errors
        payload["final_status"] = "FAILED"
        payload["completed_at"] = datetime.utcnow().isoformat()
        if not payload.get("started_at"):
            payload["started_at"] = datetime.utcnow().isoformat()
        job["db_status"] = "FAILED"
        job["payload"] = payload
        job["processed_at"] = datetime.utcnow()
        job["error_message"] = "\n".join(merged_errors) if merged_errors else message

    @staticmethod
    def _coalesce_datetime(payload_value: Optional[str], fallback_value: Optional[datetime]) -> Optional[datetime]:
        if isinstance(payload_value, str) and payload_value.strip():
            try:
                return datetime.fromisoformat(payload_value)
            except ValueError:
                return fallback_value
        return fallback_value
