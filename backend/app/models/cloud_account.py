from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class CloudAccount:
    cloud_account_id: int
    user_id: int
    cloud_provider: str
    account_name: str
    account_identifier: str
    tenant_identifier: Optional[str]
    region_code: Optional[str]
    credentials_ref: Optional[str]
    credentials_encrypted: str
    credentials_algorithm: str
    status: str
    created_at: datetime
    updated_at: datetime
