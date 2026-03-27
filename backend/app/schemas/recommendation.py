from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class RecommendationListItemResponse(BaseModel):
    recommendation_id: int
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    resource_id: Optional[int]
    resource_name: Optional[str]
    recommendation_type: str
    recommendation_title: str
    recommendation_details: str
    estimated_monthly_savings: float
    implementation_effort: str
    status: str
    owner_tag: Optional[str] = None
    application_tag: Optional[str] = None
    cost_center_tag: Optional[str] = None
    recommended_action: Optional[str] = None
    action_owner: Optional[str] = None
    created_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None


class RecommendationListResponse(BaseModel):
    items: list[RecommendationListItemResponse]


class RecommendationActionResponse(BaseModel):
    recommendation_id: int
    cloud_account_id: int
    status: str
    recommendation_title: str
    recommended_action: Optional[str] = None
    action_owner: Optional[str] = None
    reviewed_at: datetime
    message: str
