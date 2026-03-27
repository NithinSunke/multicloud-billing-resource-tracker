from datetime import datetime, timezone

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health_check() -> dict:
    return {
        "status": "ok",
        "service": "multicloud-bill-tracker-api",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
