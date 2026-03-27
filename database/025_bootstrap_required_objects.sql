SET DEFINE OFF
SET VERIFY OFF
SET FEEDBACK ON
SET SERVEROUTPUT ON SIZE UNLIMITED
SET PAGESIZE 200
SET LINESIZE 220
SET TRIMSPOOL ON

PROMPT ============================================================
PROMPT Multi-Cloud Bill Tracker Full Bootstrap / Missing Object Fix
PROMPT ============================================================
PROMPT This runbook is rerunnable.
PROMPT Existing objects may emit benign ORA-00955 / ORA-01430 style messages.
PROMPT The final validation block will fail only if required objects are still missing or invalid.

PROMPT ------------------------------------------------------------
PROMPT Pre-Validation Snapshot
PROMPT ------------------------------------------------------------
@@024_required_objects_validation.sql

PROMPT ------------------------------------------------------------
PROMPT Applying Schema / Upgrade Scripts
PROMPT ------------------------------------------------------------
WHENEVER SQLERROR CONTINUE

@@001_schema.sql
@@002_packages.sql
@@003_seed.sql
@@004_phase2_schema.sql
@@005_phase2_packages.sql
@@007_phase4_schema.sql
@@013_phase9_resource_metadata.sql
@@015_phase9_normalization.sql
@@016_phase9_cost_pkg.sql
@@018_phase9_analytics_views.sql
@@019_phase10_finops_telemetry.sql
@@020_phase10_discovery_history.sql
@@021_phase11_oracle_ops.sql
@@023_phase12_audit_security.sql

PROMPT ------------------------------------------------------------
PROMPT Compiling Schema
PROMPT ------------------------------------------------------------
BEGIN
    DBMS_UTILITY.COMPILE_SCHEMA(schema => USER, compile_all => FALSE);
END;
/

WHENEVER SQLERROR EXIT FAILURE ROLLBACK

PROMPT ------------------------------------------------------------
PROMPT Post-Validation Snapshot
PROMPT ------------------------------------------------------------
@@024_required_objects_validation.sql

PROMPT ------------------------------------------------------------
PROMPT Final Assertion
PROMPT ------------------------------------------------------------
DECLARE
    v_missing_tables      NUMBER := 0;
    v_missing_objects     NUMBER := 0;
    v_missing_jobs        NUMBER := 0;
    v_missing_indexes     NUMBER := 0;
    v_missing_constraints NUMBER := 0;
    v_missing_columns     NUMBER := 0;
    v_invalid_objects     NUMBER := 0;
    v_bad_audit_notes     NUMBER := 0;
BEGIN
    WITH expected_tables AS (
        SELECT 'MCT_USERS' AS object_name FROM dual UNION ALL
        SELECT 'MCT_AUDIT_LOGS' FROM dual UNION ALL
        SELECT 'MCT_CLOUD_ACCOUNTS' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES' FROM dual UNION ALL
        SELECT 'MCT_COST_DATA' FROM dual UNION ALL
        SELECT 'MCT_ALERTS' FROM dual UNION ALL
        SELECT 'MCT_OPTIMIZATION_RECOMMENDATIONS' FROM dual UNION ALL
        SELECT 'MCT_RESOURCE_UTILIZATION_SNAPSHOTS' FROM dual UNION ALL
        SELECT 'MCT_COST_ANOMALY_EVENTS' FROM dual UNION ALL
        SELECT 'MCT_COMMITMENT_PLANS' FROM dual UNION ALL
        SELECT 'MCT_DISCOVERY_RUNS' FROM dual UNION ALL
        SELECT 'MCT_PROVIDER_API_SNAPSHOTS' FROM dual UNION ALL
        SELECT 'MCT_RESOURCE_TAGS' FROM dual UNION ALL
        SELECT 'MCT_RESOURCE_RELATIONSHIPS' FROM dual UNION ALL
        SELECT 'MCT_INVENTORY_RESOURCE_SNAPSHOTS' FROM dual UNION ALL
        SELECT 'MCT_JOB_REQUESTS' FROM dual UNION ALL
        SELECT 'MCT_COST_DATA_HIST_P' FROM dual UNION ALL
        SELECT 'MCT_INVENTORY_SNAPSHOTS_P' FROM dual
    )
    SELECT COUNT(*)
      INTO v_missing_tables
      FROM expected_tables et
     WHERE NOT EXISTS (
         SELECT 1
           FROM user_tables ut
          WHERE ut.table_name = et.object_name
     );

    WITH expected_objects AS (
        SELECT 'VIEW' AS object_type, 'MCT_V_RESOURCE_UTILIZATION_LATEST' AS object_name FROM dual UNION ALL
        SELECT 'VIEW', 'MCT_V_RESOURCE_ANALYTICS_BASE' FROM dual UNION ALL
        SELECT 'VIEW', 'MCT_V_MONTHLY_SERVICE_COST' FROM dual UNION ALL
        SELECT 'VIEW', 'MCT_V_LATEST_DISCOVERY_RUNS' FROM dual UNION ALL
        SELECT 'VIEW', 'MCT_V_INVENTORY_CHANGES_PREVIOUS_RUN' FROM dual UNION ALL
        SELECT 'VIEW', 'MCT_V_CLOUD_ACCOUNTS_MASKED' FROM dual UNION ALL
        SELECT 'MATERIALIZED VIEW', 'MCT_MV_DASH_PROVIDER_MONTHLY' FROM dual UNION ALL
        SELECT 'MATERIALIZED VIEW', 'MCT_MV_DASH_SERVICE_MONTHLY' FROM dual UNION ALL
        SELECT 'MATERIALIZED VIEW', 'MCT_MV_DASH_ACCOUNT_DAILY' FROM dual UNION ALL
        SELECT 'MATERIALIZED VIEW', 'MCT_MV_DASH_RESOURCE_POSTURE' FROM dual UNION ALL
        SELECT 'MATERIALIZED VIEW', 'MCT_MV_DASH_ACCOUNT_HEALTH' FROM dual UNION ALL
        SELECT 'PACKAGE', 'MCT_AUTH_PKG' FROM dual UNION ALL
        SELECT 'PACKAGE', 'MCT_COST_PKG' FROM dual UNION ALL
        SELECT 'PACKAGE', 'MCT_DASHBOARD_PKG' FROM dual UNION ALL
        SELECT 'PACKAGE', 'MCT_RECOMMENDATION_PKG' FROM dual UNION ALL
        SELECT 'PACKAGE', 'MCT_ANOMALY_PKG' FROM dual UNION ALL
        SELECT 'PACKAGE', 'MCT_MAINTENANCE_PKG' FROM dual
    )
    SELECT COUNT(*)
      INTO v_missing_objects
      FROM expected_objects eo
     WHERE NOT EXISTS (
         SELECT 1
           FROM user_objects uo
          WHERE uo.object_type = eo.object_type
            AND uo.object_name = eo.object_name
     );

    WITH expected_jobs AS (
        SELECT 'MCT_JOB_NIGHTLY_DISCOVERY' AS job_name FROM dual UNION ALL
        SELECT 'MCT_JOB_HOURLY_COST_SYNC' FROM dual UNION ALL
        SELECT 'MCT_JOB_DAILY_ROLLUPS' FROM dual UNION ALL
        SELECT 'MCT_JOB_STALE_ACCOUNT_CHECK' FROM dual
    )
    SELECT COUNT(*)
      INTO v_missing_jobs
      FROM expected_jobs ej
     WHERE NOT EXISTS (
         SELECT 1
           FROM user_scheduler_jobs usj
          WHERE usj.job_name = ej.job_name
     );

    WITH expected_indexes AS (
        SELECT 'IDX_MCT_CLOUD_ACCOUNTS_USER_PROVIDER' AS index_name FROM dual UNION ALL
        SELECT 'IDX_MCT_RESOURCES_EXPOSURE' FROM dual UNION ALL
        SELECT 'IDX_MCT_RESOURCES_OWNER' FROM dual UNION ALL
        SELECT 'IDX_MCT_RESOURCES_PUBLIC_IP' FROM dual UNION ALL
        SELECT 'IDX_MCT_RESOURCES_CANONICAL_CAT' FROM dual UNION ALL
        SELECT 'IDX_MCT_COST_DATA_CANONICAL_SERVICE' FROM dual UNION ALL
        SELECT 'IDX_MCT_COST_DATA_PRICING_MODEL' FROM dual UNION ALL
        SELECT 'IDX_MCT_DISCOVERY_RUNS_ACCOUNT' FROM dual UNION ALL
        SELECT 'IDX_MCT_DISCOVERY_RUNS_STATUS' FROM dual UNION ALL
        SELECT 'IDX_MCT_PROVIDER_API_SNAPSHOTS_RUN' FROM dual UNION ALL
        SELECT 'IDX_MCT_PROVIDER_API_SNAPSHOTS_RESOURCE' FROM dual UNION ALL
        SELECT 'IDX_MCT_RESOURCE_TAGS_KEY' FROM dual UNION ALL
        SELECT 'IDX_MCT_RESOURCE_TAGS_RESOURCE' FROM dual UNION ALL
        SELECT 'IDX_MCT_RESOURCE_REL_SOURCE' FROM dual UNION ALL
        SELECT 'IDX_MCT_RESOURCE_REL_TARGET' FROM dual UNION ALL
        SELECT 'IDX_MCT_INVENTORY_SNAPSHOTS_RUN' FROM dual UNION ALL
        SELECT 'IDX_MCT_INVENTORY_SNAPSHOTS_ACCOUNT' FROM dual UNION ALL
        SELECT 'IDX_MCT_JOB_REQUESTS_STATUS' FROM dual UNION ALL
        SELECT 'IDX_MCT_JOB_REQUESTS_ACCOUNT' FROM dual UNION ALL
        SELECT 'IDX_MCT_AUDIT_LOGS_ENTITY_ACTION' FROM dual UNION ALL
        SELECT 'IDX_MCT_AUDIT_LOGS_ACTOR' FROM dual
    )
    SELECT COUNT(*)
      INTO v_missing_indexes
      FROM expected_indexes ei
     WHERE NOT EXISTS (
         SELECT 1
           FROM user_indexes ui
          WHERE ui.index_name = ei.index_name
     );

    WITH expected_constraints AS (
        SELECT 'CK_MCT_RESOURCES_SUBNET_TYPE' AS constraint_name FROM dual UNION ALL
        SELECT 'CK_MCT_RESOURCES_EXPOSURE' FROM dual UNION ALL
        SELECT 'CK_MCT_RESOURCES_LB_VISIBILITY' FROM dual UNION ALL
        SELECT 'CK_MCT_RESOURCES_BUCKET_PUBLIC' FROM dual UNION ALL
        SELECT 'CK_MCT_RESOURCES_DB_EXPOSURE' FROM dual UNION ALL
        SELECT 'CK_MCT_RESOURCES_CANONICAL_CAT' FROM dual UNION ALL
        SELECT 'CK_MCT_RESOURCES_CANONICAL_EXPOSURE' FROM dual UNION ALL
        SELECT 'CK_MCT_COST_DATA_SERVICE_CAT' FROM dual UNION ALL
        SELECT 'CK_MCT_COST_DATA_PRICING_MODEL' FROM dual UNION ALL
        SELECT 'CK_MCT_COST_DATA_UNIT_FAMILY' FROM dual UNION ALL
        SELECT 'CK_MCT_AUDIT_LOGS_STATUS' FROM dual
    )
    SELECT COUNT(*)
      INTO v_missing_constraints
      FROM expected_constraints ec
     WHERE NOT EXISTS (
         SELECT 1
           FROM user_constraints uc
          WHERE uc.constraint_name = ec.constraint_name
     );

    WITH expected_columns AS (
        SELECT 'MCT_CLOUD_ACCOUNTS' AS table_name, 'CREDENTIALS_ENCRYPTED' AS column_name FROM dual UNION ALL
        SELECT 'MCT_CLOUD_ACCOUNTS', 'CREDENTIALS_ALGORITHM' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'RESOURCE_METADATA_JSON' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'PUBLIC_IP_ADDRESS' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'PRIVATE_IP_ADDRESS' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'SUBNET_IDENTIFIER' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'SUBNET_TYPE' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'NETWORK_EXPOSURE_LEVEL' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'LOAD_BALANCER_VISIBILITY' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'BUCKET_PUBLIC_ACCESS' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'DB_ENDPOINT_EXPOSURE' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'OWNER_TAG' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'ENVIRONMENT_TAG' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'COST_CENTER_TAG' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'APPLICATION_TAG' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'BUSINESS_UNIT_TAG' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'CANONICAL_RESOURCE_CATEGORY' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'CANONICAL_SERVICE_CATEGORY' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'CANONICAL_EXPOSURE_CATEGORY' FROM dual UNION ALL
        SELECT 'MCT_RESOURCES', 'CANONICAL_OWNERSHIP_JSON' FROM dual UNION ALL
        SELECT 'MCT_COST_DATA', 'CANONICAL_SERVICE_CATEGORY' FROM dual UNION ALL
        SELECT 'MCT_COST_DATA', 'CANONICAL_PRICING_MODEL' FROM dual UNION ALL
        SELECT 'MCT_COST_DATA', 'CANONICAL_UNIT_FAMILY' FROM dual UNION ALL
        SELECT 'MCT_COST_DATA', 'CANONICAL_DIMENSION_JSON' FROM dual UNION ALL
        SELECT 'MCT_AUDIT_LOGS', 'ACTION_STATUS' FROM dual UNION ALL
        SELECT 'MCT_AUDIT_LOGS', 'ACTION_CONTEXT_JSON' FROM dual
    )
    SELECT COUNT(*)
      INTO v_missing_columns
      FROM expected_columns ec
     WHERE NOT EXISTS (
         SELECT 1
           FROM user_tab_columns utc
          WHERE utc.table_name = ec.table_name
            AND utc.column_name = ec.column_name
     );

    SELECT COUNT(*)
      INTO v_invalid_objects
      FROM user_objects
     WHERE object_name IN (
         'MCT_AUTH_PKG',
         'MCT_COST_PKG',
         'MCT_DASHBOARD_PKG',
         'MCT_RECOMMENDATION_PKG',
         'MCT_ANOMALY_PKG',
         'MCT_MAINTENANCE_PKG',
         'MCT_V_RESOURCE_UTILIZATION_LATEST',
         'MCT_V_RESOURCE_ANALYTICS_BASE',
         'MCT_V_MONTHLY_SERVICE_COST',
         'MCT_V_LATEST_DISCOVERY_RUNS',
         'MCT_V_INVENTORY_CHANGES_PREVIOUS_RUN',
         'MCT_V_CLOUD_ACCOUNTS_MASKED',
         'MCT_MV_DASH_PROVIDER_MONTHLY',
         'MCT_MV_DASH_SERVICE_MONTHLY',
         'MCT_MV_DASH_ACCOUNT_DAILY',
         'MCT_MV_DASH_RESOURCE_POSTURE',
         'MCT_MV_DASH_ACCOUNT_HEALTH'
     )
       AND status <> 'VALID';

    SELECT COUNT(*)
      INTO v_bad_audit_notes
      FROM user_tab_columns
     WHERE table_name = 'MCT_AUDIT_LOGS'
       AND column_name = 'ACTION_NOTES'
       AND data_type <> 'CLOB';

    IF v_missing_tables > 0
       OR v_missing_objects > 0
       OR v_missing_jobs > 0
       OR v_missing_indexes > 0
       OR v_missing_constraints > 0
       OR v_missing_columns > 0
       OR v_invalid_objects > 0
       OR v_bad_audit_notes > 0 THEN
        RAISE_APPLICATION_ERROR(
            -20001,
            'Bootstrap validation failed. Missing tables=' || v_missing_tables ||
            ', missing objects=' || v_missing_objects ||
            ', missing jobs=' || v_missing_jobs ||
            ', missing indexes=' || v_missing_indexes ||
            ', missing constraints=' || v_missing_constraints ||
            ', missing columns=' || v_missing_columns ||
            ', invalid objects=' || v_invalid_objects ||
            ', bad audit notes datatype=' || v_bad_audit_notes
        );
    END IF;

    DBMS_OUTPUT.PUT_LINE('Bootstrap validation passed. All required objects are present and valid.');
END;
/

PROMPT ============================================================
PROMPT Bootstrap completed successfully.
PROMPT ============================================================
