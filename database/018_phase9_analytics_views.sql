PROMPT ============================================================
PROMPT Phase 9: Analytics Views
PROMPT ============================================================

CREATE OR REPLACE VIEW mct_v_resource_analytics_base AS
SELECT
    r.resource_id,
    r.cloud_account_id,
    ca.user_id,
    ca.cloud_provider,
    ca.account_name,
    r.resource_type,
    r.resource_name,
    r.resource_identifier,
    r.region_code,
    r.service_name,
    r.lifecycle_state,
    r.canonical_resource_category,
    r.canonical_service_category,
    r.canonical_exposure_category,
    r.public_ip_address,
    r.private_ip_address,
    r.subnet_identifier,
    r.subnet_type,
    r.network_exposure_level,
    r.load_balancer_visibility,
    r.bucket_public_access,
    r.db_endpoint_exposure,
    r.owner_tag,
    r.environment_tag,
    r.cost_center_tag,
    r.application_tag,
    r.business_unit_tag,
    CASE
        WHEN UPPER(NVL(r.lifecycle_state, 'UNKNOWN')) IN ('STOPPED', 'STOPPING', 'TERMINATED', 'DEALLOCATED', 'SHUTDOWN', 'INACTIVE')
            THEN 'Y'
        ELSE 'N'
    END AS idle_flag,
    CASE
        WHEN r.canonical_exposure_category = 'PUBLIC'
          OR r.public_ip_address IS NOT NULL
          OR r.network_exposure_level = 'PUBLIC'
          OR r.load_balancer_visibility = 'PUBLIC'
          OR r.bucket_public_access = 'PUBLIC'
          OR r.db_endpoint_exposure = 'PUBLIC'
            THEN 'Y'
        ELSE 'N'
    END AS public_exposure_flag,
    CASE
        WHEN r.owner_tag IS NULL
         AND r.environment_tag IS NULL
         AND r.cost_center_tag IS NULL
         AND r.application_tag IS NULL
         AND r.business_unit_tag IS NULL
            THEN 'Y'
        ELSE 'N'
    END AS ownership_gap_flag,
    r.updated_at
FROM mct_resources r
JOIN mct_cloud_accounts ca
  ON ca.cloud_account_id = r.cloud_account_id;

CREATE OR REPLACE VIEW mct_v_monthly_service_cost AS
SELECT
    cd.cloud_account_id,
    ca.user_id,
    ca.cloud_provider,
    ca.account_name,
    cd.billing_period_start,
    cd.currency_code,
    NVL(cd.canonical_service_category, 'OTHER_SERVICES') AS canonical_service_category,
    cd.service_name,
    SUM(cd.cost_amount) AS total_cost,
    SUM(cd.usage_quantity) AS total_usage_quantity
FROM mct_cost_data cd
JOIN mct_cloud_accounts ca
  ON ca.cloud_account_id = cd.cloud_account_id
WHERE cd.cost_category = 'SERVICE'
GROUP BY
    cd.cloud_account_id,
    ca.user_id,
    ca.cloud_provider,
    ca.account_name,
    cd.billing_period_start,
    cd.currency_code,
    NVL(cd.canonical_service_category, 'OTHER_SERVICES'),
    cd.service_name;
