import json
import logging
from datetime import date, datetime
from typing import Any, Dict, Optional

from app.db.oracle import oracle_pool

logger = logging.getLogger(__name__)


class AuditService:
    async def log_event(
        self,
        entity_name: str,
        entity_key: str,
        action_name: str,
        action_by: Optional[str],
        action_notes: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        notes = self._build_notes(action_notes=action_notes, context=context)

        try:
            async with oracle_pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(
                        """
                        INSERT INTO mct_audit_logs (
                            entity_name,
                            entity_key,
                            action_name,
                            action_by,
                            action_notes
                        ) VALUES (
                            :entity_name,
                            :entity_key,
                            :action_name,
                            :action_by,
                            :action_notes
                        )
                        """,
                        {
                            "entity_name": entity_name[:100],
                            "entity_key": (entity_key or "UNKNOWN")[:100],
                            "action_name": action_name[:100],
                            "action_by": (action_by or "SYSTEM")[:255],
                            "action_notes": notes,
                        },
                    )
                    await connection.commit()
        except Exception:
            logger.exception(
                "Audit logging failed for action=%s entity=%s entity_key=%s",
                action_name,
                entity_name,
                entity_key,
            )

    def _build_notes(
        self,
        action_notes: Optional[str],
        context: Optional[Dict[str, Any]],
    ) -> Optional[str]:
        parts = []
        if action_notes:
            parts.append(action_notes.strip())
        if context:
            serialized_context = json.dumps(
                self._normalize_context(context),
                sort_keys=True,
                separators=(",", ":"),
            )
            parts.append(f"context={serialized_context}")
        if not parts:
            return None
        return " | ".join(parts)[:1000]

    def _normalize_context(self, context: Dict[str, Any]) -> Dict[str, Any]:
        normalized: Dict[str, Any] = {}
        for key, value in context.items():
            if isinstance(value, datetime):
                normalized[key] = value.isoformat()
            elif isinstance(value, date):
                normalized[key] = value.isoformat()
            elif isinstance(value, (str, int, float, bool)) or value is None:
                normalized[key] = value
            elif isinstance(value, list):
                normalized[key] = [self._normalize_list_item(item) for item in value]
            else:
                normalized[key] = str(value)
        return normalized

    def _normalize_list_item(self, value: Any) -> Any:
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        return str(value)
