from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

CloudProvider = Literal["AWS", "AZURE", "GCP", "OCI"]


class CloudAccountCreateRequest(BaseModel):
    cloud_provider: CloudProvider
    account_name: str = Field(min_length=2, max_length=150)
    account_identifier: str = Field(min_length=2, max_length=100)
    tenant_identifier: Optional[str] = Field(default=None, max_length=100)
    region_code: Optional[str] = Field(default=None, max_length=50)
    credentials_ref: Optional[str] = Field(default=None, max_length=200)
    credentials: Dict[str, str]

    @field_validator("credentials")
    @classmethod
    def validate_credentials(cls, value: Dict[str, str]) -> Dict[str, str]:
        sanitized = {
            key.strip(): credential.strip()
            for key, credential in value.items()
            if key.strip() and credential.strip()
        }
        if not sanitized:
            raise ValueError("credentials must include at least one non-empty key/value pair")
        return sanitized


class CloudAccountUpdateRequest(CloudAccountCreateRequest):
    status: Literal["ACTIVE", "INACTIVE", "ERROR"] = "ACTIVE"


class CloudAccountResponse(BaseModel):
    cloud_account_id: int
    user_id: int
    cloud_provider: CloudProvider
    account_name: str
    account_identifier: str
    tenant_identifier: Optional[str]
    region_code: Optional[str]
    credentials_ref: Optional[str]
    credentials_algorithm: str
    status: str
    latest_discovery_job_id: Optional[int] = None
    latest_discovery_db_status: Optional[str] = None
    latest_discovery_ui_status: Optional[str] = None
    latest_discovery_progress: Optional[int] = None
    latest_discovery_message: Optional[str] = None
    latest_discovery_started_at: Optional[datetime] = None
    latest_discovery_completed_at: Optional[datetime] = None
    last_successful_sync_at: Optional[datetime] = None
    last_discovery_run_status: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class CloudAccountListResponse(BaseModel):
    items: List[CloudAccountResponse]


class CredentialRotationResponse(BaseModel):
    message: str
    rotated_count: int
    skipped_count: int
    failed_count: int
    target_algorithm: str
    errors: List[str]
