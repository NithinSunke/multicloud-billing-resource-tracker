PROMPT ============================================================
PROMPT Phase 5 Validation - Resource Discovery Engine
PROMPT ============================================================
PROMPT Run the resource discovery API first, then execute this SQL to verify
PROMPT records in MCT_RESOURCES.

PROMPT ===== Validation 1: Resource Count by Provider =====
SELECT
    ca.cloud_provider,
    COUNT(r.resource_id) AS resource_count,
    COUNT(DISTINCT r.resource_type) AS unique_resource_types
FROM mct_cloud_accounts ca
LEFT JOIN mct_resources r
  ON ca.cloud_account_id = r.cloud_account_id
GROUP BY ca.cloud_provider
ORDER BY ca.cloud_provider;

PROMPT ===== Validation 2: Resource Count by Cloud Account =====
SELECT
    ca.cloud_account_id,
    ca.cloud_provider,
    ca.account_name,
    COUNT(r.resource_id) AS resource_count
FROM mct_cloud_accounts ca
LEFT JOIN mct_resources r
  ON ca.cloud_account_id = r.cloud_account_id
GROUP BY
    ca.cloud_account_id,
    ca.cloud_provider,
    ca.account_name
ORDER BY ca.cloud_account_id;

PROMPT ===== Validation 3: Latest Discovered Resources =====
SELECT
    r.resource_id,
    ca.cloud_provider,
    ca.account_name,
    r.resource_type,
    r.resource_name,
    r.resource_identifier,
    r.service_name,
    r.lifecycle_state,
    r.created_at
FROM mct_resources r
JOIN mct_cloud_accounts ca
  ON ca.cloud_account_id = r.cloud_account_id
ORDER BY r.created_at DESC, r.resource_id DESC
FETCH FIRST 20 ROWS ONLY;
