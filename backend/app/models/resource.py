from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Resource:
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
