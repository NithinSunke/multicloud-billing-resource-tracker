from datetime import datetime
from typing import Any, Dict, List, Optional

from app.db.oracle import oracle_pool
from app.schemas.recommendation import RecommendationActionResponse, RecommendationListItemResponse
from app.services.analytics_service import AnalyticsService
from app.services.audit_service import AuditService


class RecommendationService:
    def __init__(self) -> None:
        self.audit_service = AuditService()
        self.analytics_service = AnalyticsService()

    async def list_recommendations(
        self,
        user_id: int,
        status: Optional[str] = None,
    ) -> List[RecommendationListItemResponse]:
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
                mr.created_at,
                mr.reviewed_at
            FROM mct_optimization_recommendations mr
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = mr.cloud_account_id
            LEFT JOIN mct_resources r
              ON r.resource_id = mr.resource_id
            WHERE ca.user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if status:
            sql += " AND mr.status = :status"
            params["status"] = status.upper()
        sql += " ORDER BY mr.estimated_monthly_savings DESC, mr.created_at DESC"

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            RecommendationListItemResponse(
                recommendation_id=row[0],
                cloud_account_id=row[1],
                cloud_provider=row[2],
                account_name=row[3],
                resource_id=row[4],
                resource_name=row[5],
                recommendation_type=row[6],
                recommendation_title=row[7],
                recommendation_details=row[8].read() if hasattr(row[8], "read") else row[8],
                estimated_monthly_savings=float(row[9] or 0),
                implementation_effort=row[10],
                status=row[11],
                owner_tag=row[12],
                application_tag=row[13],
                cost_center_tag=row[14],
                recommended_action=self._resolve_recommendation_action(row[6]),
                action_owner=row[12] or row[13] or row[3],
                created_at=row[15],
                reviewed_at=row[16],
            )
            for row in rows
        ]

    async def approve_recommendation(
        self,
        recommendation_id: int,
        user_id: int,
        actor_email: str,
    ) -> RecommendationActionResponse:
        return await self._update_status(
            recommendation_id=recommendation_id,
            user_id=user_id,
            actor_email=actor_email,
            target_status="ACCEPTED",
            audit_action="APPROVE_RECOMMENDATION",
            success_message="Recommendation approved successfully",
        )

    async def dismiss_recommendation(
        self,
        recommendation_id: int,
        user_id: int,
        actor_email: str,
    ) -> RecommendationActionResponse:
        return await self._update_status(
            recommendation_id=recommendation_id,
            user_id=user_id,
            actor_email=actor_email,
            target_status="DISMISSED",
            audit_action="DISMISS_RECOMMENDATION",
            success_message="Recommendation dismissed successfully",
        )

    async def sync_generated_recommendations(
        self,
        *,
        user_id: int,
        account_rows: List[Dict[str, Any]],
        resource_rows: List[Dict[str, Any]],
        daily_cost_rows: List[Dict[str, Any]],
        monthly_account_cost_rows: List[Dict[str, Any]],
        service_comparison_rows: List[Dict[str, Any]],
        actor_email: str = "SYSTEM",
    ) -> Dict[str, int]:
        account_ids = sorted(
            {
                int(row["cloud_account_id"])
                for row in account_rows
                if row.get("cloud_account_id") is not None
            }
        )
        if not account_ids:
            return {"inserted": 0, "updated": 0, "skipped": 0}

        candidates = self.build_generated_recommendation_candidates(
            account_rows=account_rows,
            resource_rows=resource_rows,
            daily_cost_rows=daily_cost_rows,
            monthly_account_cost_rows=monthly_account_cost_rows,
            service_comparison_rows=service_comparison_rows,
        )
        if not candidates:
            return {"inserted": 0, "updated": 0, "skipped": 0}

        existing_rows = await self._fetch_existing_recommendations(account_ids)
        existing_by_key: Dict[tuple, List[Dict[str, Any]]] = {}
        for row in existing_rows:
            existing_by_key.setdefault(self._recommendation_key(row), []).append(row)

        inserted = 0
        updated = 0
        skipped = 0

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                for candidate in candidates:
                    key = self._recommendation_key(candidate)
                    matches = existing_by_key.get(key, [])
                    active_match = next(
                        (
                            row for row in matches
                            if (row.get("status") or "").upper() in {"OPEN", "ACCEPTED"}
                        ),
                        None,
                    )
                    historical_match = next(
                        (
                            row for row in matches
                            if (row.get("status") or "").upper() in {"DISMISSED", "IMPLEMENTED"}
                        ),
                        None,
                    )

                    if active_match is not None:
                        await cursor.execute(
                            """
                            UPDATE mct_optimization_recommendations
                            SET recommendation_title = :recommendation_title,
                                recommendation_details = :recommendation_details,
                                estimated_monthly_savings = :estimated_monthly_savings,
                                implementation_effort = :implementation_effort
                            WHERE recommendation_id = :recommendation_id
                            """,
                            {
                                "recommendation_id": active_match["recommendation_id"],
                                "recommendation_title": candidate["recommendation_title"],
                                "recommendation_details": candidate["recommendation_details"],
                                "estimated_monthly_savings": candidate["estimated_monthly_savings"],
                                "implementation_effort": candidate["implementation_effort"],
                            },
                        )
                        updated += 1
                        continue

                    if historical_match is not None:
                        skipped += 1
                        continue

                    await cursor.execute(
                        """
                        INSERT INTO mct_optimization_recommendations (
                            cloud_account_id,
                            resource_id,
                            recommendation_type,
                            recommendation_title,
                            recommendation_details,
                            estimated_monthly_savings,
                            implementation_effort,
                            status
                        ) VALUES (
                            :cloud_account_id,
                            :resource_id,
                            :recommendation_type,
                            :recommendation_title,
                            :recommendation_details,
                            :estimated_monthly_savings,
                            :implementation_effort,
                            'OPEN'
                        )
                        """,
                        candidate,
                    )
                    inserted += 1

                await connection.commit()

        if inserted or updated:
            await self.audit_service.log_event(
                entity_name="MCT_OPTIMIZATION_RECOMMENDATIONS",
                entity_key=f"user:{user_id}",
                action_name="SYNC_RECOMMENDATIONS",
                action_by=actor_email,
                action_notes="Generated dashboard recommendation pipeline refresh",
                context={
                    "inserted": inserted,
                    "updated": updated,
                    "skipped": skipped,
                    "account_count": len(account_ids),
                },
            )

        return {"inserted": inserted, "updated": updated, "skipped": skipped}

    def build_generated_recommendation_candidates(
        self,
        *,
        account_rows: List[Dict[str, Any]],
        resource_rows: List[Dict[str, Any]],
        daily_cost_rows: List[Dict[str, Any]],
        monthly_account_cost_rows: List[Dict[str, Any]],
        service_comparison_rows: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        account_category_cost_index = self.analytics_service._build_account_category_cost_index(  # type: ignore[attr-defined]
            service_comparison_rows
        )
        idle_candidates = self.analytics_service._build_idle_scored_resources(  # type: ignore[attr-defined]
            resource_rows,
            account_category_cost_index,
        )
        rightsizing_items = self.analytics_service._build_rightsizing_recommendations(  # type: ignore[attr-defined]
            idle_candidates,
            account_category_cost_index,
            service_comparison_rows,
        )
        commitment_items = self.analytics_service._build_commitment_planning(  # type: ignore[attr-defined]
            monthly_account_cost_rows,
            service_comparison_rows,
        )

        candidates: List[Dict[str, Any]] = []
        for item in rightsizing_items:
            candidates.append(
                {
                    "cloud_account_id": item["cloud_account_id"],
                    "resource_id": item["resource_id"],
                    "recommendation_type": item["recommendation_type"],
                    "recommendation_title": self._build_rightsizing_title(item),
                    "recommendation_details": self._build_rightsizing_details(item),
                    "estimated_monthly_savings": round(float(item["estimated_monthly_savings"] or 0), 2),
                    "implementation_effort": self._resolve_effort_from_recommendation_type(
                        item["recommendation_type"]
                    ),
                }
            )

        for item in commitment_items:
            candidates.append(
                {
                    "cloud_account_id": item["cloud_account_id"],
                    "resource_id": None,
                    "recommendation_type": "COMMITMENT_PLANNING",
                    "recommendation_title": f"Commit baseline spend for {item['account_name']}",
                    "recommendation_details": (
                        f"{item['recommendation']} Confidence {item['confidence']}. "
                        f"Current eligible monthly spend {item['current_monthly_cost']:.2f}. "
                        f"Estimated monthly savings {item['estimated_monthly_savings']:.2f}."
                    ),
                    "estimated_monthly_savings": round(float(item["estimated_monthly_savings"] or 0), 2),
                    "implementation_effort": "MEDIUM",
                }
            )

        for row in resource_rows:
            if not row.get("owner_tag") or not row.get("cost_center_tag"):
                candidates.append(
                    {
                        "cloud_account_id": row["cloud_account_id"],
                        "resource_id": row["resource_id"],
                        "recommendation_type": "FIX_OWNERSHIP_TAGS",
                        "recommendation_title": f"Apply ownership tags for {row['resource_name']}",
                        "recommendation_details": self._build_tag_gap_details(row),
                        "estimated_monthly_savings": 0.0,
                        "implementation_effort": "LOW",
                    }
                )

            exposure = self.analytics_service.identify_public_exposure(row)
            if exposure is not None:
                candidates.append(
                    {
                        "cloud_account_id": row["cloud_account_id"],
                        "resource_id": row["resource_id"],
                        "recommendation_type": "REVIEW_PUBLIC_EXPOSURE",
                        "recommendation_title": f"Review public exposure for {row['resource_name']}",
                        "recommendation_details": (
                            f"{row['resource_type']} in {row['account_name']} appears internet-reachable. "
                            f"{exposure['reason']}"
                        ),
                        "estimated_monthly_savings": 0.0,
                        "implementation_effort": "MEDIUM",
                    }
                )

        candidates.sort(
            key=lambda item: (
                -float(item["estimated_monthly_savings"] or 0),
                str(item["recommendation_title"]).lower(),
            )
        )
        return candidates

    async def _update_status(
        self,
        recommendation_id: int,
        user_id: int,
        actor_email: str,
        target_status: str,
        audit_action: str,
        success_message: str,
    ) -> RecommendationActionResponse:
        recommendation = await self._get_recommendation(recommendation_id, user_id)
        if recommendation is None:
            raise ValueError("Recommendation not found")

        reviewed_at = datetime.utcnow()

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    UPDATE mct_optimization_recommendations
                    SET status = :status,
                        reviewed_at = SYSTIMESTAMP
                    WHERE recommendation_id = :recommendation_id
                    """,
                    {
                        "status": target_status,
                        "recommendation_id": recommendation_id,
                    },
                )
                await connection.commit()

        await self.audit_service.log_event(
            entity_name="MCT_OPTIMIZATION_RECOMMENDATIONS",
            entity_key=str(recommendation_id),
            action_name=audit_action,
            action_by=actor_email,
            action_notes=f"{target_status.title()} recommendation {recommendation['recommendation_title']}",
            context={
                "cloud_account_id": recommendation["cloud_account_id"],
                "previous_status": recommendation["status"],
                "new_status": target_status,
            },
        )

        return RecommendationActionResponse(
            recommendation_id=recommendation_id,
            cloud_account_id=recommendation["cloud_account_id"],
            status=target_status,
            recommendation_title=recommendation["recommendation_title"],
            recommended_action=self._resolve_recommendation_action(recommendation["recommendation_type"]),
            action_owner=recommendation["owner_tag"] or recommendation["application_tag"] or recommendation["account_name"],
            reviewed_at=reviewed_at,
            message=success_message,
        )

    async def _get_recommendation(self, recommendation_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    SELECT
                        mr.recommendation_id,
                        mr.cloud_account_id,
                        mr.recommendation_title,
                        mr.recommendation_type,
                        mr.status,
                        ca.account_name,
                        r.owner_tag,
                        r.application_tag
                    FROM mct_optimization_recommendations mr
                    JOIN mct_cloud_accounts ca
                      ON ca.cloud_account_id = mr.cloud_account_id
                    LEFT JOIN mct_resources r
                      ON r.resource_id = mr.resource_id
                    WHERE mr.recommendation_id = :recommendation_id
                      AND ca.user_id = :user_id
                    """,
                    {
                        "recommendation_id": recommendation_id,
                        "user_id": user_id,
                    },
                )
                row = await cursor.fetchone()

        if row is None:
            return None
        return {
            "recommendation_id": row[0],
            "cloud_account_id": row[1],
            "recommendation_title": row[2],
            "recommendation_type": row[3],
            "status": row[4],
            "account_name": row[5],
            "owner_tag": row[6],
            "application_tag": row[7],
        }

    async def _fetch_existing_recommendations(self, account_ids: List[int]) -> List[Dict[str, Any]]:
        bind_placeholders = []
        params: Dict[str, Any] = {}
        for index, account_id in enumerate(account_ids):
            bind_name = f"account_id_{index}"
            bind_placeholders.append(f":{bind_name}")
            params[bind_name] = account_id

        sql = f"""
            SELECT
                recommendation_id,
                cloud_account_id,
                resource_id,
                recommendation_type,
                status
            FROM mct_optimization_recommendations
            WHERE cloud_account_id IN ({", ".join(bind_placeholders)})
            ORDER BY created_at DESC
        """

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(sql, params)
                rows = await cursor.fetchall()

        return [
            {
                "recommendation_id": row[0],
                "cloud_account_id": row[1],
                "resource_id": row[2],
                "recommendation_type": row[3],
                "status": row[4],
            }
            for row in rows
        ]

    @staticmethod
    def _recommendation_key(row: Dict[str, Any]) -> tuple:
        return (
            int(row["cloud_account_id"]),
            row.get("resource_id"),
            (row.get("recommendation_type") or "").upper(),
        )

    @staticmethod
    def _resolve_effort_from_recommendation_type(recommendation_type: str) -> str:
        normalized_type = (recommendation_type or "").upper()
        if normalized_type in {"OVERSIZED_COMPUTE", "UNDERUSED_DATABASE", "COMMITMENT_PLANNING"}:
            return "MEDIUM"
        if normalized_type in {"FIX_OWNERSHIP_TAGS", "STORAGE_CLEANUP"}:
            return "LOW"
        return "MEDIUM"

    @staticmethod
    def _build_rightsizing_title(item: Dict[str, Any]) -> str:
        recommendation_type = (item.get("recommendation_type") or "").upper()
        resource_name = item.get("resource_name") or "resource"
        if recommendation_type == "OVERSIZED_COMPUTE":
            return f"Right-size compute resource {resource_name}"
        if recommendation_type == "UNDERUSED_DATABASE":
            return f"Review database sizing for {resource_name}"
        return f"Clean up storage resource {resource_name}"

    @staticmethod
    def _build_rightsizing_details(item: Dict[str, Any]) -> str:
        current_shape = item.get("current_shape") or "Current size not captured"
        return (
            f"{item['resource_type']} in {item['account_name']} shows optimization signals. "
            f"Current shape: {current_shape}. "
            f"Recommended action: {item['recommended_shape']}. "
            f"Confidence: {item['confidence']}. "
            f"Rationale: {item['rationale']}."
        )

    @staticmethod
    def _build_tag_gap_details(row: Dict[str, Any]) -> str:
        missing_fields = []
        if not row.get("owner_tag"):
            missing_fields.append("owner")
        if not row.get("cost_center_tag"):
            missing_fields.append("cost center")
        missing = ", ".join(missing_fields) if missing_fields else "required governance"
        return (
            f"{row['resource_type']} in {row['account_name']} is missing {missing} tags. "
            "Apply ownership metadata so chargeback, reporting, and approvals are accurate."
        )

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
