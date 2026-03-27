from typing import Optional

from pydantic import BaseModel


class DashboardTotalCostResponse(BaseModel):
    currency_code: str
    total_cost: float


class DashboardCostByProviderResponse(BaseModel):
    cloud_provider: str
    currency_code: str
    total_cost: float


class DashboardCostTrendResponse(BaseModel):
    usage_date: str
    currency_code: str
    total_cost: float


class DashboardMonthlyTrendResponse(BaseModel):
    month_start: str
    currency_code: str
    total_cost: float


class DashboardResourceSummaryResponse(BaseModel):
    cloud_provider: str
    resource_count: int
    compute_count: int
    storage_count: int
    network_count: int


class DashboardOperationsSummaryResponse(BaseModel):
    total_accounts: int
    active_accounts: int
    accounts_with_errors: int
    stale_accounts: int
    accounts_without_resources: int
    accounts_without_cost_data: int


class DashboardGovernanceSummaryResponse(BaseModel):
    idle_resource_count: int
    public_exposure_count: int
    untagged_resource_count: int
    running_compute_count: int
    stopped_compute_count: int


class DashboardAccountHealthResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    status: str
    region_code: Optional[str]
    last_account_update_at: str
    last_resource_refresh_at: Optional[str]
    last_cost_usage_date: Optional[str]
    resource_count: int
    idle_resource_count: int
    public_exposure_count: int
    freshness_status: str
    latest_discovery_ui_status: Optional[str] = None
    latest_discovery_progress: Optional[int] = None
    last_successful_sync_at: Optional[str] = None
    last_discovery_run_status: Optional[str] = None


class DashboardLinkedAccountResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    latest_discovery_ui_status: Optional[str] = None
    latest_discovery_progress: Optional[int] = None
    last_successful_sync_at: Optional[str] = None


class DashboardServiceCostItemResponse(BaseModel):
    service_label: str
    canonical_service_category: Optional[str]
    currency_code: str
    total_cost: float


class DashboardServiceCostByAccountResponse(BaseModel):
    cloud_account_id: int
    account_name: str
    cloud_provider: str
    services: list[DashboardServiceCostItemResponse]


class DashboardInventoryCategoryCardResponse(BaseModel):
    key: str
    label: str
    count: int
    subtitle: str


class DashboardProviderInventoryResponse(BaseModel):
    cloud_provider: str
    resource_count: int


class DashboardIdleResourceCategoryResponse(BaseModel):
    key: str
    label: str
    count: int
    subtitle: str


class DashboardIdleResourceItemResponse(BaseModel):
    resource_id: int
    resource_name: str
    resource_type: str
    service_name: str
    provider: str
    account_name: str
    region_code: str
    lifecycle_state: str


class DashboardIdleResourceGroupResponse(BaseModel):
    resource_type: str
    count: int
    items: list[DashboardIdleResourceItemResponse]


class DashboardIdleResourcesResponse(BaseModel):
    total_count: int
    by_category: list[DashboardIdleResourceCategoryResponse]
    groups: list[DashboardIdleResourceGroupResponse]


class DashboardPublicExposureCategoryResponse(BaseModel):
    key: str
    label: str
    count: int


class DashboardPublicExposureItemResponse(BaseModel):
    resource_id: int
    resource_name: str
    resource_type: str
    provider: str
    account_name: str
    region_code: str
    lifecycle_state: str
    exposure_reason: str
    severity: str


class DashboardPublicExposureResponse(BaseModel):
    total_count: int
    by_category: list[DashboardPublicExposureCategoryResponse]
    items: list[DashboardPublicExposureItemResponse]


class DashboardInventoryAnalyticsResponse(BaseModel):
    category_cards: list[DashboardInventoryCategoryCardResponse]
    provider_inventory: list[DashboardProviderInventoryResponse]
    idle_resources: DashboardIdleResourcesResponse
    public_exposure: DashboardPublicExposureResponse
    linked_account_count: int


class DashboardBudgetVsActualResponse(BaseModel):
    currency_code: str
    configured_budget: float
    actual_cost: float
    variance_amount: float
    percent_used: Optional[float]
    budget_alert_count: int
    has_budget: bool


class DashboardCostlyAccountResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    currency_code: str
    total_cost: float


class DashboardCostlyServiceResponse(BaseModel):
    service_label: str
    currency_code: str
    total_cost: float
    canonical_service_category: Optional[str]


class DashboardAlertResponse(BaseModel):
    alert_id: int
    cloud_account_id: Optional[int]
    cloud_provider: Optional[str]
    account_name: Optional[str]
    alert_type: str
    severity: str
    alert_message: str
    threshold_value: float
    current_value: float
    status: str
    created_at: Optional[str]


class DashboardRecommendationResponse(BaseModel):
    recommendation_id: int
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    resource_id: Optional[int]
    recommendation_type: str
    recommendation_title: str
    recommendation_details: str
    estimated_monthly_savings: float
    implementation_effort: str
    status: str
    owner_tag: Optional[str] = None
    application_tag: Optional[str] = None
    cost_center_tag: Optional[str] = None
    recommended_action: Optional[str] = None
    action_owner: Optional[str] = None
    created_at: Optional[str]


class DashboardSavingsPipelineResponse(BaseModel):
    open_count: int
    accepted_count: int
    implemented_count: int
    dismissed_count: int
    estimated_monthly_savings: float
    top_recommendations: list[DashboardRecommendationResponse]


class DashboardExecutiveInsightsResponse(BaseModel):
    budget_vs_actual: DashboardBudgetVsActualResponse
    top_costly_accounts: list[DashboardCostlyAccountResponse]
    top_costly_services: list[DashboardCostlyServiceResponse]
    anomaly_alerts: list[DashboardAlertResponse]
    savings_pipeline: DashboardSavingsPipelineResponse


class DashboardOrphanedResourceResponse(BaseModel):
    resource_id: int
    resource_name: str
    resource_type: str
    orphan_type: str
    provider: str
    account_name: str
    region_code: str
    lifecycle_state: str


class DashboardCredentialExpiryResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    expiry_at: str
    days_remaining: int
    credential_reference: Optional[str]


class DashboardFailedDiscoveryResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    freshness_status: str
    last_resource_refresh_at: Optional[str]
    alert_message: str
    severity: str


class DashboardOperationsInsightsResponse(BaseModel):
    orphaned_resources: list[DashboardOrphanedResourceResponse]
    expiring_credentials: list[DashboardCredentialExpiryResponse]
    failed_discoveries: list[DashboardFailedDiscoveryResponse]
    stale_accounts: list[DashboardAccountHealthResponse]


class DashboardGovernanceResourceGapResponse(BaseModel):
    resource_id: int
    resource_name: str
    resource_type: str
    cloud_provider: str
    account_name: str
    region_code: str
    gap_reason: str


class DashboardNoncompliantRegionResponse(BaseModel):
    resource_id: int
    resource_name: str
    resource_type: str
    cloud_provider: str
    account_name: str
    region_code: str
    reason: str


class DashboardIdentityRiskResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    severity: str
    risk_reason: str
    credential_reference: Optional[str]


class DashboardTagCoverageResponse(BaseModel):
    tag_key: str
    label: str
    covered_count: int
    missing_count: int
    coverage_percent: float


class DashboardTagGovernanceInsightsResponse(BaseModel):
    required_tags: list[str]
    total_resources_evaluated: int
    fully_tagged_count: int
    partially_tagged_count: int
    untagged_count: int
    coverage_by_tag: list[DashboardTagCoverageResponse]


class DashboardGovernanceInsightsResponse(BaseModel):
    publicly_exposed_assets: list[DashboardPublicExposureItemResponse]
    untagged_resources: list[DashboardGovernanceResourceGapResponse]
    noncompliant_regions: list[DashboardNoncompliantRegionResponse]
    resources_without_owner_cost_center: list[DashboardGovernanceResourceGapResponse]
    risky_identity_patterns: list[DashboardIdentityRiskResponse]
    tag_governance: DashboardTagGovernanceInsightsResponse


class DashboardIdleScoreFactorResponse(BaseModel):
    factor_key: str
    factor_label: str
    count: int


class DashboardIdleScoredResourceResponse(BaseModel):
    resource_id: int
    cloud_provider: str
    account_name: str
    resource_name: str
    resource_type: str
    region_code: str
    lifecycle_state: str
    idle_score: int
    severity: str
    factors: list[str]
    estimated_monthly_savings: float


class DashboardIdleResourceScoringInsightsResponse(BaseModel):
    high_risk_count: int
    medium_risk_count: int
    total_estimated_monthly_savings: float
    factor_summary: list[DashboardIdleScoreFactorResponse]
    resources: list[DashboardIdleScoredResourceResponse]


class DashboardCostAnomalyResponse(BaseModel):
    anomaly_type: str
    severity: str
    cloud_provider: Optional[str]
    account_name: Optional[str]
    service_name: Optional[str]
    scope_label: str
    currency_code: str
    baseline_amount: float
    current_amount: float
    change_percent: float
    message: str


class DashboardCostAnomalyInsightsResponse(BaseModel):
    total_count: int
    high_severity_count: int
    items: list[DashboardCostAnomalyResponse]


class DashboardRightsizingRecommendationResponse(BaseModel):
    resource_id: int
    cloud_provider: str
    account_name: str
    resource_name: str
    resource_type: str
    current_shape: Optional[str]
    recommended_shape: str
    recommendation_type: str
    confidence: str
    estimated_monthly_savings: float
    rationale: str


class DashboardRightsizingInsightsResponse(BaseModel):
    total_count: int
    estimated_monthly_savings: float
    items: list[DashboardRightsizingRecommendationResponse]


class DashboardCommitmentPlanResponse(BaseModel):
    cloud_provider: str
    account_name: str
    plan_type: str
    service_scope: str
    confidence: str
    current_monthly_cost: float
    recommended_commitment_base: float
    estimated_monthly_savings: float
    recommendation: str


class DashboardCommitmentPlanningInsightsResponse(BaseModel):
    candidate_count: int
    estimated_monthly_savings: float
    items: list[DashboardCommitmentPlanResponse]


class DashboardOptimizationInsightsResponse(BaseModel):
    idle_resource_scoring: DashboardIdleResourceScoringInsightsResponse
    cost_anomalies: DashboardCostAnomalyInsightsResponse
    rightsizing_recommendations: DashboardRightsizingInsightsResponse
    commitment_planning: DashboardCommitmentPlanningInsightsResponse


class DashboardDrilldownAccountResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    region_code: Optional[str]
    status: str
    updated_at: str


class DashboardDrilldownResourceResponse(BaseModel):
    resource_id: int
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    resource_type: str
    resource_name: str
    resource_identifier: str
    region_code: Optional[str]
    service_name: str
    lifecycle_state: str
    public_ip_address: Optional[str]
    private_ip_address: Optional[str]
    subnet_identifier: Optional[str]
    subnet_type: Optional[str]
    network_exposure_level: Optional[str]
    load_balancer_visibility: Optional[str]
    bucket_public_access: Optional[str]
    db_endpoint_exposure: Optional[str]
    owner_tag: Optional[str]
    environment_tag: Optional[str]
    cost_center_tag: Optional[str]
    application_tag: Optional[str]
    business_unit_tag: Optional[str]
    canonical_resource_category: Optional[str]
    canonical_service_category: Optional[str]
    canonical_exposure_category: Optional[str]
    updated_at: Optional[str]


class DashboardDrilldownDailyCostResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    usage_date: str
    currency_code: str
    service_name: str
    canonical_service_category: Optional[str]
    total_cost: float


class DashboardDrilldownMonthlyCostResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    month_start: str
    currency_code: str
    total_cost: float


class DashboardDrilldownServiceCostResponse(BaseModel):
    cloud_account_id: int
    cloud_provider: str
    account_name: str
    service_name: str
    canonical_service_category: Optional[str]
    currency_code: str
    total_cost: float


class DashboardDrilldownResponse(BaseModel):
    accounts: list[DashboardDrilldownAccountResponse]
    resources: list[DashboardDrilldownResourceResponse]
    daily_costs: list[DashboardDrilldownDailyCostResponse]
    monthly_costs: list[DashboardDrilldownMonthlyCostResponse]
    service_costs: list[DashboardDrilldownServiceCostResponse]


class DashboardResponse(BaseModel):
    total_cost: list[DashboardTotalCostResponse]
    cost_by_provider: list[DashboardCostByProviderResponse]
    cost_trend: list[DashboardCostTrendResponse]
    monthly_trend: list[DashboardMonthlyTrendResponse]
    resource_summary: list[DashboardResourceSummaryResponse]
    linked_accounts: list[DashboardLinkedAccountResponse]
    operations_summary: DashboardOperationsSummaryResponse
    governance_summary: DashboardGovernanceSummaryResponse
    account_health: list[DashboardAccountHealthResponse]
    service_cost_by_account: list[DashboardServiceCostByAccountResponse]
    inventory_analytics: DashboardInventoryAnalyticsResponse
    executive_insights: DashboardExecutiveInsightsResponse
    operations_insights: DashboardOperationsInsightsResponse
    governance_insights: DashboardGovernanceInsightsResponse
    optimization_insights: DashboardOptimizationInsightsResponse
    drilldown: DashboardDrilldownResponse
