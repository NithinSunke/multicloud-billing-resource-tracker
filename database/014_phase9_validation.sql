PROMPT ============================================================
PROMPT Phase 9 Validation: Resource Metadata Enrichment
PROMPT ============================================================

SELECT column_name, data_type, data_length
FROM user_tab_columns
WHERE table_name = 'MCT_RESOURCES'
  AND column_name IN (
      'RESOURCE_METADATA_JSON',
      'PUBLIC_IP_ADDRESS',
      'PRIVATE_IP_ADDRESS',
      'SUBNET_IDENTIFIER',
      'SUBNET_TYPE',
      'NETWORK_EXPOSURE_LEVEL',
      'LOAD_BALANCER_VISIBILITY',
      'BUCKET_PUBLIC_ACCESS',
      'DB_ENDPOINT_EXPOSURE',
      'OWNER_TAG',
      'ENVIRONMENT_TAG',
      'COST_CENTER_TAG',
      'APPLICATION_TAG',
      'BUSINESS_UNIT_TAG'
  )
ORDER BY column_name;

SELECT index_name
FROM user_indexes
WHERE table_name = 'MCT_RESOURCES'
  AND index_name IN (
      'IDX_MCT_RESOURCES_EXPOSURE',
      'IDX_MCT_RESOURCES_OWNER',
      'IDX_MCT_RESOURCES_PUBLIC_IP'
  )
ORDER BY index_name;

SELECT
    resource_type,
    COUNT(*) AS resource_count,
    SUM(CASE WHEN public_ip_address IS NOT NULL THEN 1 ELSE 0 END) AS resources_with_public_ip,
    SUM(CASE WHEN network_exposure_level = 'PUBLIC' THEN 1 ELSE 0 END) AS public_network_exposure,
    SUM(CASE WHEN bucket_public_access = 'PUBLIC' THEN 1 ELSE 0 END) AS public_buckets,
    SUM(CASE WHEN owner_tag IS NOT NULL THEN 1 ELSE 0 END) AS owner_tagged
FROM mct_resources
GROUP BY resource_type
ORDER BY resource_count DESC, resource_type;
