SET DEFINE ON
SET ECHO ON
SET FEEDBACK ON
SET VERIFY OFF
SET SERVEROUTPUT ON
SET PAGESIZE 200
SET LINESIZE 220
SET LONG 100000
SET LONGCHUNKSIZE 100000
SET TAB OFF

COLUMN run_ts NEW_VALUE run_ts NOPRINT
SELECT TO_CHAR(SYSTIMESTAMP, 'YYYYMMDD_HH24MISS') AS run_ts FROM dual;

SPOOL /tmp/mct_phase2_runbook_&&run_ts..log

PROMPT ============================================================
PROMPT Phase 2 SQL*Plus Runbook: Oracle Schema Execution + Validation
PROMPT ============================================================
PROMPT
PROMPT Notes:
PROMPT - This runbook targets the existing MCT_* object model.
PROMPT - ORA-00955 messages mean an object already exists. Those are acceptable
PROMPT   when validating against an existing schema.
PROMPT - Package scripts are rerunnable. Seed and validation SQL are idempotent.
PROMPT

SELECT USER AS connected_user FROM dual;
SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') AS current_schema FROM dual;

PROMPT
PROMPT ===== Step 1: Phase 1 Base Schema =====
@/app/multicloud_bill_tracker/database/001_schema.sql

PROMPT
PROMPT ===== Step 2: Phase 1 Auth Package =====
@/app/multicloud_bill_tracker/database/002_packages.sql

PROMPT
PROMPT ===== Step 3: Seed Admin User =====
@/app/multicloud_bill_tracker/database/003_seed.sql

PROMPT
PROMPT ===== Step 4: Phase 2 Business Tables + Indexes =====
@/app/multicloud_bill_tracker/database/004_phase2_schema.sql

PROMPT
PROMPT ===== Step 5: Phase 2 Cost Package =====
@/app/multicloud_bill_tracker/database/005_phase2_packages.sql

PROMPT
PROMPT ===== Step 6: Phase 2 Validation Data + Queries =====
@/app/multicloud_bill_tracker/database/006_phase2_validation.sql

PROMPT
PROMPT ===== Step 7: Invalid Object Check =====
SELECT object_name, object_type, status
FROM user_objects
WHERE status <> 'VALID'
ORDER BY object_type, object_name;

PROMPT
PROMPT ===== Step 8: Quick Row Count Summary =====
SELECT 'MCT_USERS' AS table_name, COUNT(*) AS row_count FROM mct_users
UNION ALL
SELECT 'MCT_CLOUD_ACCOUNTS', COUNT(*) FROM mct_cloud_accounts
UNION ALL
SELECT 'MCT_RESOURCES', COUNT(*) FROM mct_resources
UNION ALL
SELECT 'MCT_COST_DATA', COUNT(*) FROM mct_cost_data
UNION ALL
SELECT 'MCT_ALERTS', COUNT(*) FROM mct_alerts
UNION ALL
SELECT 'MCT_OPTIMIZATION_RECOMMENDATIONS', COUNT(*) FROM mct_optimization_recommendations
ORDER BY table_name;

PROMPT
PROMPT ===== Runbook Complete =====
PROMPT Review the spool file for the full execution log:
PROMPT /tmp/mct_phase2_runbook_&&run_ts..log

SPOOL OFF
