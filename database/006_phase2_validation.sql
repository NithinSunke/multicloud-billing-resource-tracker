PROMPT ===== Phase 2 Sample Data Setup =====

INSERT INTO mct_cloud_accounts (
    user_id,
    cloud_provider,
    account_name,
    account_identifier,
    tenant_identifier,
    region_code,
    credentials_ref,
    credentials_encrypted,
    credentials_algorithm,
    status
)
SELECT
    u.user_id,
    'AWS',
    'Production AWS Account',
    'aws-prod-001',
    'tenant-prod-aws',
    'us-east-1',
    'vault://cloud/aws/prod',
    TO_CLOB('encrypted-demo-aws-prod-001'),
    'FERNET',
    'ACTIVE'
FROM mct_users u
WHERE u.email = 'admin@multicloud.local'
  AND NOT EXISTS (
      SELECT 1
      FROM mct_cloud_accounts ca
      WHERE ca.account_identifier = 'aws-prod-001'
  );

INSERT INTO mct_resources (
    cloud_account_id,
    resource_type,
    resource_name,
    resource_identifier,
    region_code,
    service_name,
    lifecycle_state,
    tags_json
)
SELECT
    ca.cloud_account_id,
    'COMPUTE_INSTANCE',
    'finance-app-server-01',
    'i-0abc123multicloud',
    'us-east-1',
    'EC2',
    'RUNNING',
    '{"environment":"prod","owner":"finance"}'
FROM mct_cloud_accounts ca
WHERE ca.account_identifier = 'aws-prod-001'
  AND NOT EXISTS (
      SELECT 1
      FROM mct_resources r
      WHERE r.resource_identifier = 'i-0abc123multicloud'
  );

INSERT INTO mct_alerts (
    user_id,
    cloud_account_id,
    alert_type,
    severity,
    alert_message,
    threshold_value,
    current_value,
    status
)
SELECT
    u.user_id,
    ca.cloud_account_id,
    'MONTHLY_BUDGET',
    'HIGH',
    'Monthly spend exceeded 80 percent of configured budget',
    10000,
    8420,
    'OPEN'
FROM mct_users u
JOIN mct_cloud_accounts ca
  ON ca.user_id = u.user_id
WHERE u.email = 'admin@multicloud.local'
  AND ca.account_identifier = 'aws-prod-001'
  AND NOT EXISTS (
      SELECT 1
      FROM mct_alerts a
      WHERE a.alert_type = 'MONTHLY_BUDGET'
        AND a.cloud_account_id = ca.cloud_account_id
  );

INSERT INTO mct_optimization_recommendations (
    cloud_account_id,
    resource_id,
    recommendation_type,
    recommendation_title,
    recommendation_details,
    estimated_monthly_savings,
    implementation_effort,
    status
)
SELECT
    ca.cloud_account_id,
    r.resource_id,
    'RIGHTSIZE',
    'Downsize EC2 instance family',
    'Current CPU utilization is consistently below 20 percent. Consider moving to a smaller instance class.',
    245.75,
    'LOW',
    'OPEN'
FROM mct_cloud_accounts ca
JOIN mct_resources r
  ON r.cloud_account_id = ca.cloud_account_id
WHERE ca.account_identifier = 'aws-prod-001'
  AND r.resource_identifier = 'i-0abc123multicloud'
  AND NOT EXISTS (
      SELECT 1
      FROM mct_optimization_recommendations mr
      WHERE mr.resource_id = r.resource_id
        AND mr.recommendation_type = 'RIGHTSIZE'
  );

DECLARE
    l_cloud_account_id NUMBER;
    l_resource_id NUMBER;
    l_existing_cost_rows NUMBER;
BEGIN
    SELECT ca.cloud_account_id, r.resource_id
      INTO l_cloud_account_id, l_resource_id
      FROM mct_cloud_accounts ca
      JOIN mct_resources r
        ON r.cloud_account_id = ca.cloud_account_id
     WHERE ca.account_identifier = 'aws-prod-001'
       AND r.resource_identifier = 'i-0abc123multicloud';

    SELECT COUNT(*)
      INTO l_existing_cost_rows
      FROM mct_cost_data cd
     WHERE cd.cloud_account_id = l_cloud_account_id
       AND cd.resource_id = l_resource_id
       AND cd.usage_date = DATE '2026-03-15'
       AND cd.service_name = 'Amazon EC2'
       AND cd.cost_amount = 512.3400;

    IF l_existing_cost_rows = 0 THEN
        mct_cost_pkg.insert_cost_data(
            p_cloud_account_id     => l_cloud_account_id,
            p_resource_id          => l_resource_id,
            p_billing_period_start => DATE '2026-03-01',
            p_billing_period_end   => DATE '2026-03-31',
            p_usage_date           => DATE '2026-03-15',
            p_service_name         => 'Amazon EC2',
            p_cost_category        => 'COMPUTE',
            p_currency_code        => 'USD',
            p_usage_quantity       => 125.5000,
            p_usage_unit           => 'HOURS',
            p_cost_amount          => 512.3400,
            p_raw_payload          => '{"provider":"AWS","service":"EC2","lineItemId":"demo-001"}'
        );
    END IF;

    COMMIT;
END;
/

PROMPT ===== Validation 1: Check Required Tables =====
SELECT table_name
FROM user_tables
WHERE table_name IN (
    'MCT_USERS',
    'MCT_CLOUD_ACCOUNTS',
    'MCT_RESOURCES',
    'MCT_COST_DATA',
    'MCT_ALERTS',
    'MCT_OPTIMIZATION_RECOMMENDATIONS'
)
ORDER BY table_name;

PROMPT ===== Validation 1B: Check Cost Package Object =====
SELECT object_name, object_type, status
FROM user_objects
WHERE object_name = 'MCT_COST_PKG'
ORDER BY object_type;

PROMPT ===== Validation 2: Verify Sample Cost Data =====
SELECT
    cost_data_id,
    cloud_account_id,
    resource_id,
    usage_date,
    service_name,
    cost_amount,
    currency_code
FROM mct_cost_data
ORDER BY cost_data_id;

PROMPT ===== Validation 3: Run Monthly Aggregation =====
VARIABLE rc REFCURSOR;
BEGIN
    mct_cost_pkg.aggregate_monthly_cost(
        p_month_start => DATE '2026-03-01',
        p_result      => :rc
    );
END;
/
PRINT rc

PROMPT ===== Validation 4: Cleanup Procedure Dry Verification =====
BEGIN
    mct_cost_pkg.cleanup_old_data(24);
    ROLLBACK;
END;
/
