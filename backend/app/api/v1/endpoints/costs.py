from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.cost import (
    CostDataListResponse,
    CostDataResponse,
    CostDiscoveryResponse,
    MonthlyCostSummaryListResponse,
    MonthlyCostSummaryResponse,
)
from app.services.cost_service import CostDiscoveryError, CostService

router = APIRouter()


@router.post("/cloud-accounts/{cloud_account_id}/cost/discover", response_model=CostDiscoveryResponse)
async def discover_cost_data(
    cloud_account_id: int,
    month_start: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    cost_service: CostService = Depends(CostService),
) -> CostDiscoveryResponse:
    try:
        result = await cost_service.discover_cost_data(
            cloud_account_id=cloud_account_id,
            user_id=current_user.user_id,
            month_start=month_start,
            actor_email=current_user.email,
        )
        return CostDiscoveryResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except CostDiscoveryError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/cost-data", response_model=CostDataListResponse)
async def list_cost_data(
    cloud_account_id: Optional[int] = None,
    month_start: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    cost_service: CostService = Depends(CostService),
) -> CostDataListResponse:
    rows = await cost_service.list_cost_data(
        user_id=current_user.user_id,
        cloud_account_id=cloud_account_id,
        month_start=month_start,
    )
    return CostDataListResponse(
        items=[
            CostDataResponse(
                cost_data_id=row.cost_data_id,
                cloud_account_id=row.cloud_account_id,
                resource_id=row.resource_id,
                billing_period_start=row.billing_period_start,
                billing_period_end=row.billing_period_end,
                usage_date=row.usage_date,
                service_name=row.service_name,
                cost_category=row.cost_category,
                currency_code=row.currency_code,
                usage_quantity=float(row.usage_quantity),
                usage_unit=row.usage_unit,
                cost_amount=float(row.cost_amount),
                canonical_service_category=row.canonical_service_category,
                canonical_pricing_model=row.canonical_pricing_model,
                canonical_unit_family=row.canonical_unit_family,
                canonical_dimension_json=row.canonical_dimension_json,
                raw_payload=row.raw_payload,
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


@router.get("/cost-data/monthly-summary", response_model=MonthlyCostSummaryListResponse)
async def monthly_cost_summary(
    month_start: date,
    cloud_account_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    cost_service: CostService = Depends(CostService),
) -> MonthlyCostSummaryListResponse:
    rows = await cost_service.aggregate_monthly_cost(
        user_id=current_user.user_id,
        month_start=month_start,
        cloud_account_id=cloud_account_id,
    )
    return MonthlyCostSummaryListResponse(
        items=[
            MonthlyCostSummaryResponse(
                cloud_provider=row.cloud_provider,
                account_name=row.account_name,
                service_name=row.service_name,
                canonical_service_category=row.canonical_service_category,
                currency_code=row.currency_code,
                total_monthly_cost=float(row.total_monthly_cost),
                total_usage_quantity=float(row.total_usage_quantity),
            )
            for row in rows
        ]
    )
