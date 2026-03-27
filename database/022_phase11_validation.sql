PROMPT ============================================================
PROMPT Phase 11 Validation
PROMPT ============================================================

PROMPT ------------------------------------------------------------
PROMPT Materialized Views
PROMPT ------------------------------------------------------------
SELECT mview_name, staleness, last_refresh_type
FROM user_mviews
WHERE mview_name IN (
    'MCT_MV_DASH_PROVIDER_MONTHLY',
    'MCT_MV_DASH_SERVICE_MONTHLY',
    'MCT_MV_DASH_ACCOUNT_DAILY',
    'MCT_MV_DASH_RESOURCE_POSTURE',
    'MCT_MV_DASH_ACCOUNT_HEALTH'
)
ORDER BY mview_name;

PROMPT ------------------------------------------------------------
PROMPT Package Status
PROMPT ------------------------------------------------------------
SELECT object_name, object_type, status
FROM user_objects
WHERE object_name IN (
    'MCT_DASHBOARD_PKG',
    'MCT_RECOMMENDATION_PKG',
    'MCT_ANOMALY_PKG',
    'MCT_MAINTENANCE_PKG'
)
ORDER BY object_name;

PROMPT ------------------------------------------------------------
PROMPT Package Compile Errors
PROMPT ------------------------------------------------------------
SELECT name, type, line, position, text
FROM user_errors
WHERE name IN (
    'MCT_DASHBOARD_PKG',
    'MCT_RECOMMENDATION_PKG',
    'MCT_ANOMALY_PKG',
    'MCT_MAINTENANCE_PKG'
)
ORDER BY name, sequence;

PROMPT ------------------------------------------------------------
PROMPT Scheduler Jobs
PROMPT ------------------------------------------------------------
SELECT job_name, enabled, state, repeat_interval
FROM user_scheduler_jobs
WHERE job_name IN (
    'MCT_JOB_NIGHTLY_DISCOVERY',
    'MCT_JOB_HOURLY_COST_SYNC',
    'MCT_JOB_DAILY_ROLLUPS',
    'MCT_JOB_STALE_ACCOUNT_CHECK'
)
ORDER BY job_name;

PROMPT ------------------------------------------------------------
PROMPT Partitioned History Tables
PROMPT ------------------------------------------------------------
SELECT table_name, partitioning_type, interval
FROM user_part_tables
WHERE table_name IN (
    'MCT_COST_DATA_HIST_P',
    'MCT_INVENTORY_SNAPSHOTS_P'
)
ORDER BY table_name;

PROMPT ------------------------------------------------------------
PROMPT Queue And Security Objects
PROMPT ------------------------------------------------------------
SELECT object_name, object_type, status
FROM user_objects
WHERE object_name IN (
    'MCT_JOB_REQUESTS',
    'MCT_V_CLOUD_ACCOUNTS_MASKED'
)
ORDER BY object_name;

PROMPT ------------------------------------------------------------
PROMPT Job Queue Sample
PROMPT ------------------------------------------------------------
SELECT request_type, status, COUNT(*) AS request_count
FROM mct_job_requests
GROUP BY request_type, status
ORDER BY request_type, status;

PROMPT ------------------------------------------------------------
PROMPT Audit Log Tail
PROMPT ------------------------------------------------------------
SELECT entity_name, action_name, action_by, action_at, action_notes
FROM (
    SELECT entity_name, action_name, action_by, action_at, action_notes
    FROM mct_audit_logs
    ORDER BY audit_id DESC
)
WHERE ROWNUM <= 10;
