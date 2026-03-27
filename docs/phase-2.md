# Phase 2: Oracle Database Schema

## Scope

- Add Oracle tables for cloud accounts, resources, cost data, alerts, and optimization recommendations
- Preserve the existing user and audit foundation from Phase 1
- Add performance indexes
- Add PL/SQL procedures for cost ingestion, monthly aggregation, and cleanup
- Add validation SQL with sample inserts

## Physical Table Mapping

- `USERS` logical entity -> `MCT_USERS`
- `CLOUD_ACCOUNTS` logical entity -> `MCT_CLOUD_ACCOUNTS`
- `RESOURCES` logical entity -> `MCT_RESOURCES`
- `COST_DATA` logical entity -> `MCT_COST_DATA`
- `ALERTS` logical entity -> `MCT_ALERTS`
- `OPTIMIZATION_RECOMMENDATIONS` logical entity -> `MCT_OPTIMIZATION_RECOMMENDATIONS`

The `MCT_` prefix keeps the schema namespaced and compatible with the backend created in Phase 1.

## Run Order

1. `001_schema.sql`
2. `002_packages.sql`
3. `003_seed.sql`
4. `004_phase2_schema.sql`
5. `005_phase2_packages.sql`
6. `006_phase2_validation.sql`

## SQL*Plus Runbook

Use the single-run Phase 2 SQL*Plus script:

`@/app/multicloud_bill_tracker/database/010_phase2_sqlplus_runbook.sql`

This runbook:

1. Executes the schema and package scripts in order
2. Seeds the admin user if missing
3. Runs the Phase 2 validation SQL
4. Checks for invalid Oracle objects
5. Prints a final row-count summary

## Validation Summary

1. Query `USER_TABLES` for the six required business tables
2. Verify `MCT_COST_PKG` exists in `USER_OBJECTS`
3. Insert sample cloud account, resource, alert, recommendation, and cost data
4. Run `MCT_COST_PKG.AGGREGATE_MONTHLY_COST`
5. Verify rows in `MCT_COST_DATA`

## Expected Outcome

- All Phase 2 tables created successfully
- Validation script can be rerun safely against existing seeded objects
- Sample data inserted successfully
- `MCT_COST_PKG.INSERT_COST_DATA` inserts into `MCT_COST_DATA`
- Monthly aggregation returns a cost summary row for March 2026
