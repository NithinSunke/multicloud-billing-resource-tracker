PROMPT ============================================================
PROMPT Phase 9 Validation: Canonical Normalization Layer
PROMPT ============================================================

SELECT column_name
FROM user_tab_columns
WHERE table_name = 'MCT_RESOURCES'
  AND column_name IN (
      'CANONICAL_RESOURCE_CATEGORY',
      'CANONICAL_SERVICE_CATEGORY',
      'CANONICAL_EXPOSURE_CATEGORY',
      'CANONICAL_OWNERSHIP_JSON'
  )
ORDER BY column_name;

SELECT column_name
FROM user_tab_columns
WHERE table_name = 'MCT_COST_DATA'
  AND column_name IN (
      'CANONICAL_SERVICE_CATEGORY',
      'CANONICAL_PRICING_MODEL',
      'CANONICAL_UNIT_FAMILY',
      'CANONICAL_DIMENSION_JSON'
  )
ORDER BY column_name;

SELECT canonical_resource_category, canonical_service_category, canonical_exposure_category, COUNT(*)
FROM mct_resources
GROUP BY canonical_resource_category, canonical_service_category, canonical_exposure_category
ORDER BY 4 DESC, 1, 2, 3;

SELECT canonical_service_category, canonical_pricing_model, canonical_unit_family, COUNT(*)
FROM mct_cost_data
GROUP BY canonical_service_category, canonical_pricing_model, canonical_unit_family
ORDER BY 4 DESC, 1, 2, 3;
