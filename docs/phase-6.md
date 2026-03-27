# Phase 6: Cost & Billing Integration

## Scope

- Integrate AWS Cost Explorer
- Integrate Azure Cost Management
- Integrate GCP Billing Export
- Integrate OCI Cost Analysis
- Store daily, monthly, and service-wise cost data in `MCT_COST_DATA`
- Provide user-scoped APIs for cost discovery and monthly aggregation

## Backend Endpoints

- `POST /api/v1/cloud-accounts/{id}/cost/discover?month_start=2026-03-01`
- `GET /api/v1/cost-data?cloud_account_id=1&month_start=2026-03-01`
- `GET /api/v1/cost-data/monthly-summary?month_start=2026-03-01`

## Validation Commands

### 1. Fetch and Store Cost Data

```bash
curl -X POST "http://localhost:8001/api/v1/cloud-accounts/1/cost/discover?month_start=2026-03-01" \
  -H "Authorization: Bearer <jwt>"
```

Expected:

```json
{
  "message": "Cost ingestion completed",
  "inserted_count": 5,
  "total_cost": 123.45,
  "billing_period_start": "2026-03-01",
  "billing_period_end": "2026-03-31"
}
```

### 2. Retrieve Cost Rows

```bash
curl "http://localhost:8001/api/v1/cost-data?cloud_account_id=1&month_start=2026-03-01" \
  -H "Authorization: Bearer <jwt>"
```

### 3. Retrieve Monthly Aggregation

```bash
curl "http://localhost:8001/api/v1/cost-data/monthly-summary?month_start=2026-03-01" \
  -H "Authorization: Bearer <jwt>"
```

### 4. Verify Oracle Data

Run:

`@/app/multicloud_bill_tracker/database/011_phase6_validation.sql`

## Expected Outcome

- Cost data available in `MCT_COST_DATA`
- Daily, service-wise, and monthly rollups stored
- Monthly aggregation available through API and Oracle package validation
