PROMPT ============================================================
PROMPT Phase 7 Validation - Dashboard APIs
PROMPT ============================================================
PROMPT Use the dashboard API first, then compare the output with these
PROMPT Oracle aggregations.

PROMPT ===== Validation 1: Total Cost =====
SELECT
    currency_code,
    SUM(cost_amount) AS total_cost
FROM mct_cost_data
WHERE billing_period_start = DATE '2026-03-01'
  AND cost_category = 'MONTHLY'
GROUP BY currency_code
ORDER BY currency_code;

PROMPT ===== Validation 2: Cost by Provider =====
SELECT
    ca.cloud_provider,
    cd.currency_code,
    SUM(cd.cost_amount) AS total_cost
FROM mct_cost_data cd
JOIN mct_cloud_accounts ca
  ON ca.cloud_account_id = cd.cloud_account_id
WHERE cd.billing_period_start = DATE '2026-03-01'
  AND cd.cost_category = 'MONTHLY'
GROUP BY
    ca.cloud_provider,
    cd.currency_code
ORDER BY
    ca.cloud_provider,
    cd.currency_code;

PROMPT ===== Validation 3: Cost Trend =====
SELECT
    TO_CHAR(usage_date, 'YYYY-MM-DD') AS usage_date,
    currency_code,
    SUM(cost_amount) AS total_cost
FROM mct_cost_data
WHERE billing_period_start = DATE '2026-03-01'
  AND cost_category = 'DAILY'
GROUP BY TO_CHAR(usage_date, 'YYYY-MM-DD'), currency_code
ORDER BY usage_date, currency_code;

PROMPT ===== Validation 4: Resource Summary =====
SELECT
    ca.cloud_provider,
    COUNT(r.resource_id) AS resource_count,
    SUM(CASE WHEN r.resource_type = 'Compute Instance' THEN 1 ELSE 0 END) AS compute_count,
    SUM(CASE WHEN r.resource_type IN ('Storage Bucket', 'Storage Account') THEN 1 ELSE 0 END) AS storage_count,
    SUM(CASE WHEN r.resource_type = 'Network' THEN 1 ELSE 0 END) AS network_count
FROM mct_cloud_accounts ca
LEFT JOIN mct_resources r
  ON r.cloud_account_id = ca.cloud_account_id
GROUP BY ca.cloud_provider
ORDER BY ca.cloud_provider;
