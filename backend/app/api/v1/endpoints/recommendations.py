from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.models.user import User
from typing import Optional

from app.schemas.recommendation import RecommendationActionResponse, RecommendationListResponse
from app.services.recommendation_service import RecommendationService

router = APIRouter(prefix="/recommendations")


@router.get("", response_model=RecommendationListResponse)
async def list_recommendations(
    status_filter: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    recommendation_service: RecommendationService = Depends(RecommendationService),
) -> RecommendationListResponse:
    items = await recommendation_service.list_recommendations(
        user_id=current_user.user_id,
        status=status_filter,
    )
    return RecommendationListResponse(items=items)


@router.post("/{recommendation_id}/approve", response_model=RecommendationActionResponse)
async def approve_recommendation(
    recommendation_id: int,
    current_user: User = Depends(get_current_user),
    recommendation_service: RecommendationService = Depends(RecommendationService),
) -> RecommendationActionResponse:
    try:
        return await recommendation_service.approve_recommendation(
            recommendation_id=recommendation_id,
            user_id=current_user.user_id,
            actor_email=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/{recommendation_id}/dismiss", response_model=RecommendationActionResponse)
async def dismiss_recommendation(
    recommendation_id: int,
    current_user: User = Depends(get_current_user),
    recommendation_service: RecommendationService = Depends(RecommendationService),
) -> RecommendationActionResponse:
    try:
        return await recommendation_service.dismiss_recommendation(
            recommendation_id=recommendation_id,
            user_id=current_user.user_id,
            actor_email=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
