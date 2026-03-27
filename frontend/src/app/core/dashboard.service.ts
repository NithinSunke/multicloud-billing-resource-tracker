import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, throwError, timeout } from 'rxjs';

import { apiConfig } from './api.config';

export interface DashboardTotalCost {
  currency_code: string;
  total_cost: number;
}

export interface DashboardCostByProvider {
  cloud_provider: string;
  currency_code: string;
  total_cost: number;
}

export interface DashboardCostTrend {
  usage_date: string;
  currency_code: string;
  total_cost: number;
}

export interface DashboardMonthlyTrend {
  month_start: string;
  currency_code: string;
  total_cost: number;
}

export interface DashboardResourceSummary {
  cloud_provider: string;
  resource_count: number;
  compute_count: number;
  storage_count: number;
  network_count: number;
}

export interface DashboardOperationsSummary {
  total_accounts: number;
  active_accounts: number;
  accounts_with_errors: number;
  stale_accounts: number;
  accounts_without_resources: number;
  accounts_without_cost_data: number;
}

export interface DashboardGovernanceSummary {
  idle_resource_count: number;
  public_exposure_count: number;
  untagged_resource_count: number;
  running_compute_count: number;
  stopped_compute_count: number;
}

export interface DashboardAccountHealth {
  cloud_account_id: number;
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  account_name: string;
  status: 'ACTIVE' | 'INACTIVE' | 'ERROR';
  region_code: string | null;
  last_account_update_at: string;
  last_resource_refresh_at: string | null;
  last_cost_usage_date: string | null;
  resource_count: number;
  idle_resource_count: number;
  public_exposure_count: number;
  freshness_status: 'HEALTHY' | 'ERROR' | 'STALE' | 'NO_DISCOVERY' | 'COST_PENDING' | string;
  latest_discovery_ui_status: string | null;
  latest_discovery_progress: number | null;
  last_successful_sync_at: string | null;
  last_discovery_run_status: string | null;
}

export interface DashboardLinkedAccount {
  cloud_account_id: number;
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  account_name: string;
  latest_discovery_ui_status: string | null;
  latest_discovery_progress: number | null;
  last_successful_sync_at: string | null;
}

export interface DashboardServiceCostItem {
  service_label: string;
  canonical_service_category: string | null;
  currency_code: string;
  total_cost: number;
}

export interface DashboardServiceCostByAccount {
  cloud_account_id: number;
  account_name: string;
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  services: DashboardServiceCostItem[];
}

export interface DashboardInventoryCategoryCard {
  key: string;
  label: string;
  count: number;
  subtitle: string;
}

export interface DashboardProviderInventory {
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  resource_count: number;
}

export interface DashboardIdleResourceCategory {
  key: string;
  label: string;
  count: number;
  subtitle: string;
}

export interface DashboardIdleResourceItem {
  resource_id: number;
  resource_name: string;
  resource_type: string;
  service_name: string;
  provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  account_name: string;
  region_code: string;
  lifecycle_state: string;
}

export interface DashboardIdleResourceGroup {
  resource_type: string;
  count: number;
  items: DashboardIdleResourceItem[];
}

export interface DashboardIdleResources {
  total_count: number;
  by_category: DashboardIdleResourceCategory[];
  groups: DashboardIdleResourceGroup[];
}

export interface DashboardPublicExposureCategory {
  key: string;
  label: string;
  count: number;
}

export interface DashboardPublicExposureItem {
  resource_id: number;
  resource_name: string;
  resource_type: string;
  provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  account_name: string;
  region_code: string;
  lifecycle_state: string;
  exposure_reason: string;
  severity: 'high' | 'medium' | string;
}

export interface DashboardPublicExposure {
  total_count: number;
  by_category: DashboardPublicExposureCategory[];
  items: DashboardPublicExposureItem[];
}

export interface DashboardInventoryAnalytics {
  category_cards: DashboardInventoryCategoryCard[];
  provider_inventory: DashboardProviderInventory[];
  idle_resources: DashboardIdleResources;
  public_exposure: DashboardPublicExposure;
  linked_account_count: number;
}

export interface DashboardBudgetVsActual {
  currency_code: string;
  configured_budget: number;
  actual_cost: number;
  variance_amount: number;
  percent_used: number | null;
  budget_alert_count: number;
  has_budget: boolean;
}

export interface DashboardCostlyAccount {
  cloud_account_id: number;
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI' | string;
  account_name: string;
  currency_code: string;
  total_cost: number;
}

export interface DashboardCostlyService {
  service_label: string;
  currency_code: string;
  total_cost: number;
  canonical_service_category: string | null;
}

export interface DashboardAlert {
  alert_id: number;
  cloud_account_id: number | null;
  cloud_provider: string | null;
  account_name: string | null;
  alert_type: string;
  severity: string;
  alert_message: string;
  threshold_value: number;
  current_value: number;
  status: string;
  created_at: string | null;
}

export interface DashboardRecommendation {
  recommendation_id: number;
  cloud_account_id: number;
  cloud_provider: string;
  account_name: string;
  resource_id: number | null;
  recommendation_type: string;
  recommendation_title: string;
  recommendation_details: string;
  estimated_monthly_savings: number;
  implementation_effort: string;
  status: string;
  owner_tag: string | null;
  application_tag: string | null;
  cost_center_tag: string | null;
  recommended_action: string | null;
  action_owner: string | null;
  created_at: string | null;
}

export interface DashboardSavingsPipeline {
  open_count: number;
  accepted_count: number;
  implemented_count: number;
  dismissed_count: number;
  estimated_monthly_savings: number;
  top_recommendations: DashboardRecommendation[];
}

export interface DashboardExecutiveInsights {
  budget_vs_actual: DashboardBudgetVsActual;
  top_costly_accounts: DashboardCostlyAccount[];
  top_costly_services: DashboardCostlyService[];
  anomaly_alerts: DashboardAlert[];
  savings_pipeline: DashboardSavingsPipeline;
}

export interface DashboardOrphanedResource {
  resource_id: number;
  resource_name: string;
  resource_type: string;
  orphan_type: string;
  provider: string;
  account_name: string;
  region_code: string;
  lifecycle_state: string;
}

export interface DashboardCredentialExpiry {
  cloud_account_id: number;
  cloud_provider: string;
  account_name: string;
  expiry_at: string;
  days_remaining: number;
  credential_reference: string | null;
}

export interface DashboardFailedDiscovery {
  cloud_account_id: number;
  cloud_provider: string;
  account_name: string;
  freshness_status: string;
  last_resource_refresh_at: string | null;
  alert_message: string;
  severity: string;
}

export interface DashboardOperationsInsights {
  orphaned_resources: DashboardOrphanedResource[];
  expiring_credentials: DashboardCredentialExpiry[];
  failed_discoveries: DashboardFailedDiscovery[];
  stale_accounts: DashboardAccountHealth[];
}

export interface DashboardGovernanceResourceGap {
  resource_id: number;
  resource_name: string;
  resource_type: string;
  cloud_provider: string;
  account_name: string;
  region_code: string;
  gap_reason: string;
}

export interface DashboardNoncompliantRegion {
  resource_id: number;
  resource_name: string;
  resource_type: string;
  cloud_provider: string;
  account_name: string;
  region_code: string;
  reason: string;
}

export interface DashboardIdentityRisk {
  cloud_account_id: number;
  cloud_provider: string;
  account_name: string;
  severity: string;
  risk_reason: string;
  credential_reference: string | null;
}

export interface DashboardGovernanceInsights {
  publicly_exposed_assets: DashboardPublicExposureItem[];
  untagged_resources: DashboardGovernanceResourceGap[];
  noncompliant_regions: DashboardNoncompliantRegion[];
  resources_without_owner_cost_center: DashboardGovernanceResourceGap[];
  risky_identity_patterns: DashboardIdentityRisk[];
  tag_governance: {
    required_tags: string[];
    total_resources_evaluated: number;
    fully_tagged_count: number;
    partially_tagged_count: number;
    untagged_count: number;
    coverage_by_tag: Array<{
      tag_key: string;
      label: string;
      covered_count: number;
      missing_count: number;
      coverage_percent: number;
    }>;
  };
}

export interface DashboardIdleScoreFactor {
  factor_key: string;
  factor_label: string;
  count: number;
}

export interface DashboardIdleScoredResource {
  resource_id: number;
  cloud_provider: string;
  account_name: string;
  resource_name: string;
  resource_type: string;
  region_code: string;
  lifecycle_state: string;
  idle_score: number;
  severity: string;
  factors: string[];
  estimated_monthly_savings: number;
}

export interface DashboardIdleResourceScoringInsights {
  high_risk_count: number;
  medium_risk_count: number;
  total_estimated_monthly_savings: number;
  factor_summary: DashboardIdleScoreFactor[];
  resources: DashboardIdleScoredResource[];
}

export interface DashboardCostAnomaly {
  anomaly_type: string;
  severity: string;
  cloud_provider: string | null;
  account_name: string | null;
  service_name: string | null;
  scope_label: string;
  currency_code: string;
  baseline_amount: number;
  current_amount: number;
  change_percent: number;
  message: string;
}

export interface DashboardCostAnomalyInsights {
  total_count: number;
  high_severity_count: number;
  items: DashboardCostAnomaly[];
}

export interface DashboardRightsizingRecommendation {
  resource_id: number;
  cloud_provider: string;
  account_name: string;
  resource_name: string;
  resource_type: string;
  current_shape: string | null;
  recommended_shape: string;
  recommendation_type: string;
  confidence: string;
  estimated_monthly_savings: number;
  rationale: string;
}

export interface DashboardRightsizingInsights {
  total_count: number;
  estimated_monthly_savings: number;
  items: DashboardRightsizingRecommendation[];
}

export interface DashboardCommitmentPlan {
  cloud_provider: string;
  account_name: string;
  plan_type: string;
  service_scope: string;
  confidence: string;
  current_monthly_cost: number;
  recommended_commitment_base: number;
  estimated_monthly_savings: number;
  recommendation: string;
}

export interface DashboardCommitmentPlanningInsights {
  candidate_count: number;
  estimated_monthly_savings: number;
  items: DashboardCommitmentPlan[];
}

export interface DashboardOptimizationInsights {
  idle_resource_scoring: DashboardIdleResourceScoringInsights;
  cost_anomalies: DashboardCostAnomalyInsights;
  rightsizing_recommendations: DashboardRightsizingInsights;
  commitment_planning: DashboardCommitmentPlanningInsights;
}

export interface DashboardDrilldownAccount {
  cloud_account_id: number;
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI' | string;
  account_name: string;
  region_code: string | null;
  status: string;
  updated_at: string;
}

export interface DashboardDrilldownResource {
  resource_id: number;
  cloud_account_id: number;
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI' | string;
  account_name: string;
  resource_type: string;
  resource_name: string;
  resource_identifier: string;
  region_code: string | null;
  service_name: string;
  lifecycle_state: string;
  resource_metadata_json?: string | null;
  public_ip_address: string | null;
  private_ip_address: string | null;
  subnet_identifier: string | null;
  subnet_type: string | null;
  network_exposure_level: string | null;
  load_balancer_visibility: string | null;
  bucket_public_access: string | null;
  db_endpoint_exposure: string | null;
  owner_tag: string | null;
  environment_tag: string | null;
  cost_center_tag: string | null;
  application_tag: string | null;
  business_unit_tag: string | null;
  canonical_resource_category: string | null;
  canonical_service_category: string | null;
  canonical_exposure_category: string | null;
  updated_at: string | null;
}

export interface DashboardDrilldownDailyCost {
  cloud_account_id: number;
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI' | string;
  account_name: string;
  usage_date: string;
  currency_code: string;
  service_name: string;
  canonical_service_category: string | null;
  total_cost: number;
}

export interface DashboardDrilldownMonthlyCost {
  cloud_account_id: number;
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI' | string;
  account_name: string;
  month_start: string;
  currency_code: string;
  total_cost: number;
}

export interface DashboardDrilldownServiceCost {
  cloud_account_id: number;
  cloud_provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI' | string;
  account_name: string;
  service_name: string;
  canonical_service_category: string | null;
  currency_code: string;
  total_cost: number;
}

export interface DashboardDrilldown {
  accounts: DashboardDrilldownAccount[];
  resources: DashboardDrilldownResource[];
  daily_costs: DashboardDrilldownDailyCost[];
  monthly_costs: DashboardDrilldownMonthlyCost[];
  service_costs: DashboardDrilldownServiceCost[];
}

export interface DashboardResponse {
  total_cost: DashboardTotalCost[];
  cost_by_provider: DashboardCostByProvider[];
  cost_trend: DashboardCostTrend[];
  monthly_trend: DashboardMonthlyTrend[];
  resource_summary: DashboardResourceSummary[];
  linked_accounts: DashboardLinkedAccount[];
  operations_summary: DashboardOperationsSummary;
  governance_summary: DashboardGovernanceSummary;
  account_health: DashboardAccountHealth[];
  service_cost_by_account: DashboardServiceCostByAccount[];
  inventory_analytics: DashboardInventoryAnalytics;
  executive_insights: DashboardExecutiveInsights;
  operations_insights: DashboardOperationsInsights;
  governance_insights: DashboardGovernanceInsights;
  optimization_insights: DashboardOptimizationInsights;
  drilldown: DashboardDrilldown;
}

export interface RecommendationActionResponse {
  recommendation_id: number;
  cloud_account_id: number;
  status: string;
  recommendation_title: string;
  recommended_action: string | null;
  action_owner: string | null;
  reviewed_at: string;
  message: string;
}

export interface DashboardQueryFilters {
  cloudAccountId?: number | null;
  provider?: string | null;
  region?: string | null;
  environment?: string | null;
  owner?: string | null;
  application?: string | null;
  savedView?: string | null;
}

@Injectable({ providedIn: 'root' })
export class DashboardService {
  private readonly http = inject(HttpClient);

  getDashboard(monthStart: string, filters?: DashboardQueryFilters): Observable<DashboardResponse> {
    const params = new URLSearchParams({ month_start: monthStart });
    if (filters?.cloudAccountId !== undefined && filters.cloudAccountId !== null) {
      params.set('cloud_account_id', filters.cloudAccountId.toString());
    }
    if (filters?.provider && filters.provider !== 'ALL') {
      params.set('provider', filters.provider);
    }
    if (filters?.region && filters.region !== 'ALL') {
      params.set('region', filters.region);
    }
    if (filters?.environment && filters.environment !== 'ALL') {
      params.set('environment', filters.environment);
    }
    if (filters?.owner && filters.owner !== 'ALL') {
      params.set('owner', filters.owner);
    }
    if (filters?.application && filters.application !== 'ALL') {
      params.set('application', filters.application);
    }
    if (filters?.savedView && filters.savedView !== 'all') {
      params.set('saved_view', filters.savedView);
    }

    const directUrl = `${apiConfig.directBaseUrl}/dashboard?${params.toString()}`;
    const proxyUrl = `${apiConfig.baseUrl}/dashboard?${params.toString()}`;

    return this.http.get<DashboardResponse>(directUrl).pipe(
      timeout(15000),
      catchError((error: unknown) => {
        if (!this.shouldRetryAgainstProxy(error)) {
          return throwError(() => error);
        }
        return this.http.get<DashboardResponse>(proxyUrl).pipe(
          timeout(15000)
        );
      })
    );
  }

  approveRecommendation(recommendationId: number): Observable<RecommendationActionResponse> {
    return this.http.post<RecommendationActionResponse>(
      `${apiConfig.baseUrl}/recommendations/${recommendationId}/approve`,
      {}
    );
  }

  dismissRecommendation(recommendationId: number): Observable<RecommendationActionResponse> {
    return this.http.post<RecommendationActionResponse>(
      `${apiConfig.baseUrl}/recommendations/${recommendationId}/dismiss`,
      {}
    );
  }

  private shouldRetryAgainstProxy(error: unknown): boolean {
    if (typeof error === 'object' && error !== null && 'name' in error && error.name === 'TimeoutError') {
      return true;
    }

    const httpError = error as HttpErrorResponse;
    return httpError.status === 0 || httpError.status === 404 || httpError.status === 502 || httpError.status === 504;
  }
}
