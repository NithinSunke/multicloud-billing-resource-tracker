import asyncio
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.resource import (
    DiscoveryJobEnqueueResponse,
    DiscoveryJobStatusResponse,
    ResourceListResponse,
    ResourceResponse,
)
from app.services.job_service import JobService
from app.services.resource_service import ResourceDiscoveryError, ResourceService

router = APIRouter()
active_discovery_tasks: Dict[int, asyncio.Task] = {}


async def _run_discovery_job(
    *,
    job_request_id: int,
    cloud_account_id: int,
    user_id: int,
    actor_email: str,
) -> None:
    job_service = JobService()
    resource_service = ResourceService()

    async def progress_callback(event: dict) -> None:
        await job_service.update_job_progress(job_request_id, **event)

    try:
        await job_service.mark_running(
            job_request_id,
            message=f"Discovery worker started for cloud account {cloud_account_id}.",
        )
        result = await resource_service.discover_resources(
            cloud_account_id,
            user_id=user_id,
            actor_email=actor_email,
            progress_callback=progress_callback,
        )
        await job_service.mark_completed(
            job_request_id,
            final_status=(result.get("status") or "SUCCESS").upper(),
            message=result.get("message") or "Discovery completed.",
            run_id=result.get("run_id"),
            resource_count=int(result.get("resource_count") or 0),
            errors=result.get("errors") or [],
            partial_failures=result.get("partial_failures") or [],
        )
    except ValueError as exc:
        await job_service.mark_failed(
            job_request_id,
            message=str(exc),
            errors=[str(exc)],
        )
    except ResourceDiscoveryError as exc:
        await job_service.mark_failed(
            job_request_id,
            message=str(exc),
            errors=[str(exc)],
        )
    except TimeoutError as exc:
        await job_service.mark_failed(
            job_request_id,
            message=str(exc),
            errors=[str(exc)],
        )
    except asyncio.CancelledError:
        await job_service.cancel_job(
            job_request_id=job_request_id,
            user_id=user_id,
            message="Discovery cancelled by user.",
        )
        raise
    except Exception as exc:
        await job_service.mark_failed(
            job_request_id,
            message=str(exc),
            errors=[str(exc)],
        )
    finally:
        active_discovery_tasks.pop(job_request_id, None)


@router.post("/cloud-accounts/{cloud_account_id}/discover", response_model=DiscoveryJobEnqueueResponse)
async def discover_resources(
    cloud_account_id: int,
    current_user: User = Depends(get_current_user),
    job_service: JobService = Depends(JobService),
    resource_service: ResourceService = Depends(ResourceService),
):
    account = await resource_service._get_cloud_account(  # pylint: disable=protected-access
        cloud_account_id,
        user_id=current_user.user_id,
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Cloud account not found")

    active_job = await job_service.get_active_discovery_job_for_account(
        cloud_account_id=cloud_account_id,
        user_id=current_user.user_id,
    )
    if active_job is not None:
        if active_job.job_request_id not in active_discovery_tasks:
            active_discovery_tasks[active_job.job_request_id] = asyncio.create_task(
                _run_discovery_job(
                    job_request_id=active_job.job_request_id,
                    cloud_account_id=cloud_account_id,
                    user_id=current_user.user_id,
                    actor_email=current_user.email,
                )
            )
        return DiscoveryJobEnqueueResponse(
            accepted=False,
            message="A discovery job is already queued or running for this account.",
            job_request_id=active_job.job_request_id,
            cloud_account_id=active_job.cloud_account_id,
            request_type="DISCOVERY",
            db_status=active_job.db_status,
            ui_status=active_job.ui_status,
            progress_percent=active_job.progress_percent,
            current_step=active_job.current_step,
            run_id=active_job.run_id,
            resource_count=active_job.resource_count,
            started_at=active_job.started_at,
            completed_at=active_job.completed_at,
            last_successful_sync_at=active_job.last_successful_sync_at,
        )

    try:
        queued_job = await job_service.enqueue_discovery_job(
            cloud_account_id=cloud_account_id,
            requested_by=current_user.email,
            user_id=current_user.user_id,
        )
        active_discovery_tasks[queued_job.job_request_id] = asyncio.create_task(
            _run_discovery_job(
                job_request_id=queued_job.job_request_id,
                cloud_account_id=cloud_account_id,
                user_id=current_user.user_id,
                actor_email=current_user.email,
            )
        )
        return queued_job
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/job-requests/{job_request_id}/cancel", response_model=DiscoveryJobStatusResponse)
async def cancel_job(
    job_request_id: int,
    current_user: User = Depends(get_current_user),
    job_service: JobService = Depends(JobService),
):
    active_task = active_discovery_tasks.pop(job_request_id, None)
    if active_task is not None and not active_task.done():
        active_task.cancel()

    status_payload = await job_service.cancel_job(
        job_request_id=job_request_id,
        user_id=current_user.user_id,
        message="Discovery cancelled by user.",
    )
    if status_payload is None:
        raise HTTPException(status_code=404, detail="Job request not found")
    return status_payload


@router.get("/job-requests/{job_request_id}", response_model=DiscoveryJobStatusResponse)
async def get_job_status(
    job_request_id: int,
    current_user: User = Depends(get_current_user),
    job_service: JobService = Depends(JobService),
):
    status_payload = await job_service.get_job_status(
        job_request_id=job_request_id,
        user_id=current_user.user_id,
    )
    if status_payload is None:
        raise HTTPException(status_code=404, detail="Job request not found")
    return status_payload


@router.get("/resources", response_model=ResourceListResponse)
async def list_resources(
    cloud_account_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    resource_service: ResourceService = Depends(ResourceService),
):
    resources = await resource_service.list_resources(
        user_id=current_user.user_id,
        cloud_account_id=cloud_account_id,
    )
    return ResourceListResponse(items=[ResourceResponse(
        resource_id=r.resource_id,
        cloud_account_id=r.cloud_account_id,
        resource_type=r.resource_type,
        resource_name=r.resource_name,
        resource_identifier=r.resource_identifier,
        region_code=r.region_code,
        service_name=r.service_name,
        lifecycle_state=r.lifecycle_state,
        tags_json=r.tags_json,
        resource_metadata_json=r.resource_metadata_json,
        public_ip_address=r.public_ip_address,
        private_ip_address=r.private_ip_address,
        subnet_identifier=r.subnet_identifier,
        subnet_type=r.subnet_type,
        network_exposure_level=r.network_exposure_level,
        load_balancer_visibility=r.load_balancer_visibility,
        bucket_public_access=r.bucket_public_access,
        db_endpoint_exposure=r.db_endpoint_exposure,
        owner_tag=r.owner_tag,
        environment_tag=r.environment_tag,
        cost_center_tag=r.cost_center_tag,
        application_tag=r.application_tag,
        business_unit_tag=r.business_unit_tag,
        canonical_resource_category=r.canonical_resource_category,
        canonical_service_category=r.canonical_service_category,
        canonical_exposure_category=r.canonical_exposure_category,
        canonical_ownership_json=r.canonical_ownership_json,
        created_at=r.created_at,
        updated_at=r.updated_at,
    ) for r in resources])
