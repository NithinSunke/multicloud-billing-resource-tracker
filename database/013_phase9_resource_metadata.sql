PROMPT ============================================================
PROMPT Phase 9: Resource Metadata Enrichment Upgrade
PROMPT ============================================================

ALTER TABLE mct_resources ADD (
    resource_metadata_json CLOB,
    public_ip_address VARCHAR2(64 CHAR),
    private_ip_address VARCHAR2(64 CHAR),
    subnet_identifier VARCHAR2(200 CHAR),
    subnet_type VARCHAR2(30 CHAR),
    network_exposure_level VARCHAR2(20 CHAR),
    load_balancer_visibility VARCHAR2(20 CHAR),
    bucket_public_access VARCHAR2(20 CHAR),
    db_endpoint_exposure VARCHAR2(20 CHAR),
    owner_tag VARCHAR2(150 CHAR),
    environment_tag VARCHAR2(100 CHAR),
    cost_center_tag VARCHAR2(100 CHAR),
    application_tag VARCHAR2(150 CHAR),
    business_unit_tag VARCHAR2(150 CHAR)
);

ALTER TABLE mct_resources ADD CONSTRAINT ck_mct_resources_subnet_type
    CHECK (subnet_type IN ('PUBLIC', 'PRIVATE', 'UNKNOWN'));

ALTER TABLE mct_resources ADD CONSTRAINT ck_mct_resources_exposure
    CHECK (network_exposure_level IN ('PUBLIC', 'PRIVATE', 'MIXED', 'UNKNOWN'));

ALTER TABLE mct_resources ADD CONSTRAINT ck_mct_resources_lb_visibility
    CHECK (load_balancer_visibility IN ('PUBLIC', 'PRIVATE', 'UNKNOWN'));

ALTER TABLE mct_resources ADD CONSTRAINT ck_mct_resources_bucket_public
    CHECK (bucket_public_access IN ('PUBLIC', 'PRIVATE', 'UNKNOWN'));

ALTER TABLE mct_resources ADD CONSTRAINT ck_mct_resources_db_exposure
    CHECK (db_endpoint_exposure IN ('PUBLIC', 'PRIVATE', 'UNKNOWN'));

CREATE INDEX idx_mct_resources_exposure
    ON mct_resources (network_exposure_level, resource_type);

CREATE INDEX idx_mct_resources_owner
    ON mct_resources (owner_tag, environment_tag, application_tag);

CREATE INDEX idx_mct_resources_public_ip
    ON mct_resources (public_ip_address);
