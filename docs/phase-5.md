# Phase 5: Resource Discovery Engine

## Scope

- Integrate AWS discovery with `boto3`
- Integrate Azure discovery with the Azure SDK
- Integrate GCP discovery with the Google Cloud SDK
- Integrate OCI discovery with the OCI SDK
- Fetch compute, storage, and networking resources
- Store discovered records in `MCT_RESOURCES`

## Backend Endpoints

- `POST /api/v1/cloud-accounts/{id}/discover`
- `GET /api/v1/resources`

## Discovery Coverage

- AWS: EC2, S3, VPC
- Azure: Virtual Machines, Storage Accounts, Virtual Networks
- GCP: Compute Engine instances, Cloud Storage buckets, VPC networks
- OCI: Compute instances, Object Storage buckets, VCNs

## Validation Commands

### 1. Fetch Resources from One Provider

```bash
curl -X POST http://localhost:8001/api/v1/cloud-accounts/1/discover \
  -H "Authorization: Bearer <jwt>"
```

Expected:

```json
{
  "message": "Resource discovery completed",
  "resource_count": 3
}
```

### 2. Retrieve Resources via API

```bash
curl "http://localhost:8001/api/v1/resources?cloud_account_id=1" \
  -H "Authorization: Bearer <jwt>"
```

Expected:

```json
{
  "items": [
    {
      "resource_id": 1,
      "cloud_account_id": 1,
      "resource_type": "Compute Instance",
      "resource_name": "test-instance-01",
      "resource_identifier": "i-1234567890abcdef0",
      "region_code": "us-east-1a",
      "service_name": "EC2",
      "lifecycle_state": "RUNNING",
      "tags_json": "{\"environment\":\"test\"}",
      "created_at": "<timestamp>",
      "updated_at": "<timestamp>"
    }
  ]
}
```

### 3. Verify DB Resource Count

Run:

`@/app/multicloud_bill_tracker/database/009_phase5_validation.sql`

## Validation Flow

1. Choose one linked cloud account
2. Trigger `POST /api/v1/cloud-accounts/{id}/discover`
3. Confirm the API returns `resource_count`
4. Query `MCT_RESOURCES` through the Phase 5 SQL validation script
5. Call `GET /api/v1/resources` and confirm the resource list is returned

## Expected Outcome

- Resources stored in `MCT_RESOURCES`
- Resource counts visible in Oracle
- `GET /api/v1/resources` returns discovered resources for the signed-in user
