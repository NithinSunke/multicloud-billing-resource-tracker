import logging

import oracledb
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.services.job_service import JobService

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    async def recover_orphaned_discovery_jobs() -> None:
        try:
            await JobService().recover_orphaned_jobs()
        except oracledb.Error:
            logger.exception(
                "Skipping orphaned discovery job recovery because Oracle is unavailable during startup."
            )

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
