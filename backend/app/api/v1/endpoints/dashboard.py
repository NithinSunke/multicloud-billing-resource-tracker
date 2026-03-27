from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard_service import DashboardService

router = APIRouter()


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard(
    month_start: date,
    cloud_account_id: Optional[int] = None,
    provider: Optional[str] = None,
    region: Optional[str] = None,
    environment: Optional[str] = None,
    owner: Optional[str] = None,
    application: Optional[str] = None,
    saved_view: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    dashboard_service: DashboardService = Depends(DashboardService),
) -> DashboardResponse:
    payload = await dashboard_service.get_dashboard_metrics(
        user_id=current_user.user_id,
        month_start=month_start,
        cloud_account_id=cloud_account_id,
        provider=provider,
        region=region,
        environment=environment,
        owner=owner,
        application=application,
        saved_view=saved_view,
    )
    return DashboardResponse(**payload)
