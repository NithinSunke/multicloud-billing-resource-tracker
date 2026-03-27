from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel


class ResourceResponse(BaseModel):
    resource_id: int
    cloud_account_id: int
    resource_type: str
    resource_name: str
    resource_identifier: str
    region_code: Optional[str]
    service_name: str
    lifecycle_state: str
    tags_json: Optional[str]
    resource_metadata_json: Optional[str]
    public_ip_address: Optional[str]
    private_ip_address: Optional[str]
    subnet_identifier: Optional[str]
    subnet_type: Optional[str]
    network_exposure_level: Optional[str]
    load_balancer_visibility: Optional[str]
    bucket_public_access: Optional[str]
    db_endpoint_exposure: Optional[str]
    owner_tag: Optional[str]
    environment_tag: Optional[str]
    cost_center_tag: Optional[str]
    application_tag: Optional[str]
    business_unit_tag: Optional[str]
    canonical_resource_category: Optional[str]
    canonical_service_category: Optional[str]
    canonical_exposure_category: Optional[str]
    canonical_ownership_json: Optional[str]
    created_at: datetime
    updated_at: datetime


class ResourceListResponse(BaseModel):
    items: list[ResourceResponse]


class JobLogEntryResponse(BaseModel):
    timestamp: str
    level: str
    message: str


class PartialFailureResponse(BaseModel):
    scope_type: str
    scope_name: str
    status: str
    message: str


class DiscoveryJobEnqueueResponse(BaseModel):
    accepted: bool
    message: str
    job_request_id: int
    cloud_account_id: int
    request_type: Literal["DISCOVERY"]
    db_status: str
    ui_status: str
    progress_percent: int
    current_step: Optional[str] = None
    run_id: Optional[int] = None
    resource_count: int = 0
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    last_successful_sync_at: Optional[datetime] = None


class DiscoveryJobStatusResponse(BaseModel):
    job_request_id: int
    cloud_account_id: int
    request_type: str
    db_status: str
    ui_status: str
    progress_percent: int
    current_step: Optional[str] = None
    message: Optional[str] = None
    run_id: Optional[int] = None
    resource_count: int = 0
    logs: list[JobLogEntryResponse]
    errors: list[str]
    partial_failures: list[PartialFailureResponse]
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    last_successful_sync_at: Optional[datetime] = None
