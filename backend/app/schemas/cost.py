from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel


class CostDiscoveryResponse(BaseModel):
    message: str
    inserted_count: int
    total_cost: float
    billing_period_start: date
    billing_period_end: date


class CostDataResponse(BaseModel):
    cost_data_id: int
    cloud_account_id: int
    resource_id: Optional[int]
    billing_period_start: date
    billing_period_end: date
    usage_date: date
    service_name: str
    cost_category: str
    currency_code: str
    usage_quantity: float
    usage_unit: Optional[str]
    cost_amount: float
    canonical_service_category: Optional[str]
    canonical_pricing_model: Optional[str]
    canonical_unit_family: Optional[str]
    canonical_dimension_json: Optional[str]
    raw_payload: Optional[str]
    created_at: datetime


class CostDataListResponse(BaseModel):
    items: list[CostDataResponse]


class MonthlyCostSummaryResponse(BaseModel):
    cloud_provider: str
    account_name: str
    service_name: str
    canonical_service_category: Optional[str]
    currency_code: str
    total_monthly_cost: float
    total_usage_quantity: float


class MonthlyCostSummaryListResponse(BaseModel):
    items: list[MonthlyCostSummaryResponse]
