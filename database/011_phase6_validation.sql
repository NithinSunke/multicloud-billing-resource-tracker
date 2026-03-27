PROMPT ============================================================
PROMPT Phase 6 Validation - Cost & Billing Integration
PROMPT ============================================================
PROMPT Run the Phase 6 cost discovery API first, then execute this SQL to verify
PROMPT records in MCT_COST_DATA and monthly aggregation.

PROMPT ===== Validation 1: Cost Rows by Account =====
SELECT
    ca.cloud_provider,
    ca.account_name,
    cd.cost_category,
    COUNT(cd.cost_data_id) AS row_count,
    SUM(cd.cost_amount) AS total_cost
FROM mct_cost_data cd
JOIN mct_cloud_accounts ca
  ON ca.cloud_account_id = cd.cloud_account_id
GROUP BY
    ca.cloud_provider,
    ca.account_name,
    cd.cost_category
ORDER BY
    ca.cloud_provider,
    ca.account_name,
    cd.cost_category;

PROMPT ===== Validation 2: Latest Cost Data =====
SELECT
    cost_data_id,
    cloud_account_id,
    usage_date,
    service_name,
    cost_category,
    currency_code,
    usage_quantity,
    cost_amount
FROM mct_cost_data
ORDER BY usage_date DESC, cost_data_id DESC
FETCH FIRST 25 ROWS ONLY;

PROMPT ===== Validation 3: Monthly Aggregation via PL/SQL Package =====
VARIABLE phase6_monthly_cursor REFCURSOR;
BEGIN
    mct_cost_pkg.aggregate_monthly_cost(
        p_month_start => DATE '2026-03-01',
        p_result      => :phase6_monthly_cursor
    );
END;
/
PRINT phase6_monthly_cursor;
