# Multi-Cloud Cost & Resource Tracker

## DBA Runbook

## 1. Purpose

This runbook is for Oracle DBAs responsible for:

- schema creation
- object validation
- package compilation
- scheduler jobs
- materialized views
- backup and support checks

## 2. Application Schema Responsibilities

The Oracle schema stores:

- users and audit logs
- cloud accounts
- resources
- cost data
- alerts
- recommendations
- telemetry and anomaly events
- discovery runs
- job requests
- tags and relationships
- inventory snapshots
- dashboard materialized views
- scheduler jobs

## 3. Required Capabilities

The application schema owner should be able to:

- create tables
- create indexes
- create views
- create materialized views
- create procedures and packages
- create jobs
- compile schema objects

## 4. Primary DBA Scripts

### Validation

- [024_required_objects_validation.sql](/app/multicloud_bill_tracker/database/024_required_objects_validation.sql)

### Bootstrap / repair

- [025_bootstrap_required_objects.sql](/app/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql)

### Phase 2 runbook

- [010_phase2_sqlplus_runbook.sql](/app/multicloud_bill_tracker/database/010_phase2_sqlplus_runbook.sql)

## 5. Recommended New-Environment Procedure

Connect as the application schema owner and run:

```sql
@/app/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql
```

This script:

- validates current state
- applies all required SQL
- compiles the schema
- asserts required objects are present and valid

## 6. Post-Deployment DBA Validation

Run:

```sql
@/app/multicloud_bill_tracker/database/024_required_objects_validation.sql
```

Review:

- required tables
- required views
- required materialized views
- required packages
- required scheduler jobs
- required indexes
- required constraints
- critical columns
- invalid objects
- compile errors

## 7. Key Objects to Verify

## 7.1 Tables

Verify at least:

- `MCT_USERS`
- `MCT_AUDIT_LOGS`
- `MCT_CLOUD_ACCOUNTS`
- `MCT_RESOURCES`
- `MCT_COST_DATA`
- `MCT_ALERTS`
- `MCT_OPTIMIZATION_RECOMMENDATIONS`
- `MCT_DISCOVERY_RUNS`
- `MCT_JOB_REQUESTS`
- `MCT_RESOURCE_TAGS`
- `MCT_RESOURCE_RELATIONSHIPS`
- `MCT_PROVIDER_API_SNAPSHOTS`
- `MCT_INVENTORY_RESOURCE_SNAPSHOTS`

## 7.2 Packages

Verify these are `VALID`:

- `MCT_AUTH_PKG`
- `MCT_COST_PKG`
- `MCT_DASHBOARD_PKG`
- `MCT_RECOMMENDATION_PKG`
- `MCT_ANOMALY_PKG`
- `MCT_MAINTENANCE_PKG`

## 7.3 Materialized Views

Verify:

- `MCT_MV_DASH_PROVIDER_MONTHLY`
- `MCT_MV_DASH_SERVICE_MONTHLY`
- `MCT_MV_DASH_ACCOUNT_DAILY`
- `MCT_MV_DASH_RESOURCE_POSTURE`
- `MCT_MV_DASH_ACCOUNT_HEALTH`

## 7.4 Scheduler Jobs

Verify:

- `MCT_JOB_NIGHTLY_DISCOVERY`
- `MCT_JOB_HOURLY_COST_SYNC`
- `MCT_JOB_DAILY_ROLLUPS`
- `MCT_JOB_STALE_ACCOUNT_CHECK`

## 8. Useful DBA Queries

### Invalid objects

```sql
SELECT object_name, object_type, status
FROM user_objects
WHERE status <> 'VALID'
ORDER BY object_type, object_name;
```

### Compile errors

```sql
SELECT name, type, line, position, text
FROM user_errors
ORDER BY name, sequence;
```

### Scheduler jobs

```sql
SELECT job_name, enabled, state, repeat_interval
FROM user_scheduler_jobs
ORDER BY job_name;
```

### Materialized views

```sql
SELECT mview_name, staleness, last_refresh_type, last_refresh_date
FROM user_mviews
ORDER BY mview_name;
```

### Table row counts

```sql
SELECT 'MCT_USERS' AS table_name, COUNT(*) FROM mct_users
UNION ALL
SELECT 'MCT_CLOUD_ACCOUNTS', COUNT(*) FROM mct_cloud_accounts
UNION ALL
SELECT 'MCT_RESOURCES', COUNT(*) FROM mct_resources
UNION ALL
SELECT 'MCT_COST_DATA', COUNT(*) FROM mct_cost_data
UNION ALL
SELECT 'MCT_DISCOVERY_RUNS', COUNT(*) FROM mct_discovery_runs
UNION ALL
SELECT 'MCT_JOB_REQUESTS', COUNT(*) FROM mct_job_requests;
```

## 9. DBA Troubleshooting

## 9.1 Missing objects

Action:

```sql
@/app/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql
```

## 9.2 Invalid package or view

Actions:

```sql
BEGIN
  DBMS_UTILITY.COMPILE_SCHEMA(schema => USER, compile_all => FALSE);
END;
/
```

Then:

```sql
SELECT name, type, line, position, text
FROM user_errors
ORDER BY name, sequence;
```

## 9.3 Scheduler jobs missing

Re-run:

```sql
@/app/multicloud_bill_tracker/database/021_phase11_oracle_ops.sql
```

Then validate again.

## 9.4 Materialized view issues

Check:

- invalid base objects
- package validity
- user privileges
- scheduler job state

## 9.5 Constraint errors during app runtime

Typical causes:

- stale child rows
- incomplete cleanup logic
- partially applied SQL

Actions:

- validate object state
- review recent application errors
- check referential integrity around affected table

## 10. Backup Guidance

Protect:

- full application schema
- scheduler metadata
- audit history
- cost and inventory history tables

Recommended:

- daily backup
- pre-upgrade backup
- restore validation in lower environment

## 11. Change Control Guidance

Before applying new SQL in production:

1. export current schema DDL
2. take backup or restore point
3. run validation script and save output
4. apply bootstrap or targeted SQL
5. compile schema
6. re-run validation script
7. confirm application health endpoints

