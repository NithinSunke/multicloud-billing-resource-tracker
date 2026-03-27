# Phase 4: Cloud Account Management

## Scope

- Add/edit/delete cloud accounts
- Support AWS, Azure, GCP, and OCI providers
- Store account credentials in encrypted form

## Backend Endpoints

- `POST /api/v1/cloud-accounts`
- `GET /api/v1/cloud-accounts`
- `PUT /api/v1/cloud-accounts/{id}`
- `DELETE /api/v1/cloud-accounts/{id}`

## Validation Commands

### 1. Add Account via API

```bash
curl -X POST http://localhost:8001/api/v1/cloud-accounts \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <jwt>" \
  -d '{
    "cloud_provider": "AWS",
    "account_name": "Production AWS Account",
    "account_identifier": "aws-prod-001",
    "tenant_identifier": "tenant-prod-aws",
    "region_code": "us-east-1",
    "credentials_ref": "vault://cloud/aws/prod",
    "credentials": {
      "access_key_id": "AKIAEXAMPLE123",
      "secret_access_key": "secret-example-value"
    }
  }'
```

Expected:

```json
{
  "cloud_account_id": 1,
  "user_id": 1,
  "cloud_provider": "AWS",
  "account_name": "Production AWS Account",
  "account_identifier": "aws-prod-001",
  "tenant_identifier": "tenant-prod-aws",
  "region_code": "us-east-1",
  "credentials_ref": "vault://cloud/aws/prod",
  "credentials_algorithm": "FERNET",
  "status": "ACTIVE",
  "created_at": "<timestamp>",
  "updated_at": "<timestamp>"
}
```

### 2. Retrieve Accounts

```bash
curl http://localhost:8001/api/v1/cloud-accounts \
  -H "Authorization: Bearer <jwt>"
```

Expected:

```json
{
  "items": [
    {
      "cloud_account_id": 1,
      "user_id": 1,
      "cloud_provider": "AWS",
      "account_name": "Production AWS Account",
      "account_identifier": "aws-prod-001",
      "tenant_identifier": "tenant-prod-aws",
      "region_code": "us-east-1",
      "credentials_ref": "vault://cloud/aws/prod",
      "credentials_algorithm": "FERNET",
      "status": "ACTIVE",
      "created_at": "<timestamp>",
      "updated_at": "<timestamp>"
    }
  ]
}
```

### 3. Delete Account

```bash
curl -X DELETE http://localhost:8001/api/v1/cloud-accounts/1 \
  -H "Authorization: Bearer <jwt>" \
  -i
```

Expected:

- HTTP status `204 No Content`

## Validation Flow

1. Authenticate and capture a JWT token
2. Create a cloud account with `POST /api/v1/cloud-accounts`
3. Retrieve stored accounts with `GET /api/v1/cloud-accounts`
4. Query Oracle to confirm the row exists and `CREDENTIALS_ENCRYPTED` is populated
5. Confirm the encrypted value does not match the plaintext credential JSON
6. Delete a cloud account and confirm the row is removed

## DB Validation Script

Run:

`@/app/multicloud_bill_tracker/database/008_phase4_validation.sql`

This validation script:

1. Lists persisted cloud account rows
2. Checks encryption status and encrypted payload length
3. Verifies audit log records for create/update/delete events
4. Prints provider coverage counts

## Expected Outcome

- Accounts stored securely in `MCT_CLOUD_ACCOUNTS`
- `CREDENTIALS_ENCRYPTED` populated with encrypted content
- `CREDENTIALS_ALGORITHM` set to `FERNET`
- API create/list/delete flows working correctly
