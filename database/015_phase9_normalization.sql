PROMPT ============================================================
PROMPT Phase 9: Canonical Normalization Layer
PROMPT ============================================================

ALTER TABLE mct_resources ADD (
    canonical_resource_category VARCHAR2(30 CHAR),
    canonical_service_category VARCHAR2(50 CHAR),
    canonical_exposure_category VARCHAR2(20 CHAR),
    canonical_ownership_json CLOB
);

ALTER TABLE mct_resources ADD CONSTRAINT ck_mct_resources_canonical_cat
    CHECK (canonical_resource_category IN ('COMPUTE', 'STORAGE', 'DATABASE', 'KUBERNETES', 'NETWORK', 'OTHER_SERVICES'));

ALTER TABLE mct_resources ADD CONSTRAINT ck_mct_resources_canonical_exposure
    CHECK (canonical_exposure_category IN ('PUBLIC', 'PRIVATE', 'MIXED', 'UNKNOWN'));

CREATE INDEX idx_mct_resources_canonical_cat
    ON mct_resources (canonical_resource_category, canonical_service_category);

ALTER TABLE mct_cost_data ADD (
    canonical_service_category VARCHAR2(30 CHAR),
    canonical_pricing_model VARCHAR2(30 CHAR),
    canonical_unit_family VARCHAR2(30 CHAR),
    canonical_dimension_json CLOB
);

ALTER TABLE mct_cost_data ADD CONSTRAINT ck_mct_cost_data_service_cat
    CHECK (canonical_service_category IN ('COMPUTE', 'STORAGE', 'DATABASE', 'KUBERNETES', 'NETWORK', 'SECURITY', 'OBSERVABILITY', 'ANALYTICS', 'AI_ML', 'OTHER_SERVICES'));

ALTER TABLE mct_cost_data ADD CONSTRAINT ck_mct_cost_data_pricing_model
    CHECK (canonical_pricing_model IN ('CONSUMPTION', 'SPOT', 'RESERVED', 'COMMITTED', 'SUBSCRIPTION', 'UNKNOWN'));

ALTER TABLE mct_cost_data ADD CONSTRAINT ck_mct_cost_data_unit_family
    CHECK (canonical_unit_family IN ('COMPUTE_TIME', 'STORAGE_CAPACITY', 'REQUEST_COUNT', 'NETWORK_TRANSFER', 'LICENSE', 'MONTHLY_SUBSCRIPTION', 'OTHER'));

CREATE INDEX idx_mct_cost_data_canonical_service
    ON mct_cost_data (canonical_service_category, billing_period_start);

CREATE INDEX idx_mct_cost_data_pricing_model
    ON mct_cost_data (canonical_pricing_model, canonical_unit_family);
