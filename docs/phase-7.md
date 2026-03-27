# Phase 7: Dashboard APIs

## Scope

- Total cost
- Cost by provider
- Cost trend
- Resource summary

## Backend Endpoint

- `GET /api/v1/dashboard?month_start=2026-03-01`

## Validation Commands

### 1. Call Dashboard API

```bash
curl "http://localhost:8001/api/v1/dashboard?month_start=2026-03-01" \
  -H "Authorization: Bearer <jwt>"
```

### 2. Verify with Oracle

Run:

`@/app/multicloud_bill_tracker/database/012_phase7_validation.sql`

## Expected Outcome

- Accurate total cost
- Accurate provider-level cost
- Daily cost trend aligned with raw `MCT_COST_DATA`
- Resource summary aligned with `MCT_RESOURCES`
