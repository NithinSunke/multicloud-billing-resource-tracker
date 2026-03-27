from fastapi import APIRouter

from app.api.v1.endpoints import auth, cloud_accounts, costs, dashboard, health, infrastructure, recommendations, resources

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(cloud_accounts.router, tags=["Cloud Accounts"])
api_router.include_router(resources.router, tags=["Resources"])
api_router.include_router(costs.router, tags=["Costs"])
api_router.include_router(dashboard.router, tags=["Dashboard"])
api_router.include_router(infrastructure.router, tags=["Infrastructure"])
api_router.include_router(recommendations.router, tags=["Recommendations"])
