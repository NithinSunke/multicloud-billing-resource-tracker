import { CommonModule } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import { BaseChartDirective } from 'ng2-charts';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { finalize } from 'rxjs';

import {
  DashboardAccountHealth,
  DashboardCostByProvider,
  DashboardCostTrend,
  DashboardQueryFilters,
  DashboardDrilldownAccount,
  DashboardDrilldownDailyCost,
  DashboardDrilldownMonthlyCost,
  DashboardDrilldownResource,
  DashboardDrilldownServiceCost,
  DashboardGovernanceSummary,
  DashboardIdleResourceItem,
  DashboardInventoryAnalytics,
  DashboardLinkedAccount,
  DashboardMonthlyTrend,
  DashboardOperationsSummary,
  DashboardPublicExposureItem,
  DashboardExecutiveInsights,
  DashboardOperationsInsights,
  DashboardGovernanceInsights,
  DashboardOptimizationInsights,
  DashboardResponse,
  DashboardRecommendation,
  DashboardServiceCostByAccount,
  DashboardService,
  DashboardTotalCost
} from '../../core/dashboard.service';

interface ProviderCostItem {
  provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  amount: string;
}

interface ProviderServiceCostItem {
  serviceName: string;
  amount: string;
}

interface AccountServiceGroup {
  accountKey: string;
  accountName: string;
  provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  services: ProviderServiceCostItem[];
}

type ResourceCategory = 'compute' | 'storage' | 'database' | 'kubernetes' | 'network';

interface ResourceCategoryCard {
  key: ResourceCategory;
  label: string;
  count: number;
  subtitle: string;
}

interface ResourceProviderInventory {
  provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  count: number;
}

interface IdleResourceTypeItem {
  key: ResourceCategory;
  label: string;
  count: number;
  subtitle: string;
}

interface PublicExposureSummaryItem {
  key: ResourceCategory;
  label: string;
  count: number;
}

interface PublicExposureResourceItem {
  resourceId: number;
  resourceName: string;
  resourceType: string;
  provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  accountName: string;
  regionCode: string;
  lifecycleState: string;
  exposureReason: string;
  severity: 'high' | 'medium';
}

interface IdleResourceDetailItem {
  resourceId: number;
  resourceName: string;
  resourceType: string;
  serviceName: string;
  provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI';
  accountName: string;
  regionCode: string;
  lifecycleState: string;
}

interface IdleResourceGroup {
  resourceType: string;
  count: number;
  items: IdleResourceDetailItem[];
}

interface OperationsKpiCard {
  label: string;
  value: number;
  subtitle: string;
}

interface InsightKpiCard {
  id: string;
  label: string;
  value: string;
  subtitle: string;
}

interface ExecutiveAnomalyDetailRow {
  title: string;
  subtitle: string;
  message: string;
  severity: string;
  baselineAmount?: number | null;
  currentAmount?: number | null;
  currencyCode?: string | null;
  changePercent?: number | null;
}

interface PageFilterState {
  provider: string;
  accountId: number | null;
  region: string;
  environment: string;
  owner: string;
  application: string;
}

interface SavedView {
  id: string;
  label: string;
  description: string;
}

interface ActionCard {
  id: string;
  title: string;
  value: number;
  subtitle: string;
}

interface DrilldownBreadcrumb {
  label: string;
  level: 'root' | 'provider' | 'account' | 'resourceType' | 'resource';
}

interface DrilldownProviderItem {
  provider: 'AWS' | 'AZURE' | 'GCP' | 'OCI' | string;
  count: number;
}

interface DrilldownResourceTypeItem {
  resourceType: string;
  count: number;
}

@Component({
  selector: 'app-dashboard-page',
  standalone: true,
  imports: [
    CommonModule,
    BaseChartDirective,
    RouterLink,
    MatButtonModule,
    MatCardModule
  ],
  templateUrl: './dashboard-page.component.html',
  styleUrl: './dashboard-page.component.css'
})
export class DashboardPageComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly dashboardService = inject(DashboardService);

  get isChartsPage(): boolean {
    return this.route.snapshot.data['pageMode'] !== 'workspace';
  }

  get isWorkspacePage(): boolean {
    return !this.isChartsPage;
  }
  private readonly providerOrder: ProviderCostItem['provider'][] = ['AWS', 'AZURE', 'GCP', 'OCI'];
  private readonly savedViewStorageKey = 'mct-dashboard-saved-view';
  private rawDashboard: DashboardResponse | null = null;

  cloudAccounts: DashboardLinkedAccount[] = [];
  allDrilldownAccounts: DashboardDrilldownAccount[] = [];
  allDrilldownResources: DashboardDrilldownResource[] = [];
  allDailyCostRows: DashboardDrilldownDailyCost[] = [];
  allMonthlyCostRows: DashboardDrilldownMonthlyCost[] = [];
  allServiceCostRows: DashboardDrilldownServiceCost[] = [];
  totalCostRows: DashboardTotalCost[] = [];
  providerCostRows: DashboardCostByProvider[] = [];
  dailyTrendRows: DashboardCostTrend[] = [];
  monthlyTrendRows: DashboardMonthlyTrend[] = [];
  serviceCostByAccountRows: DashboardServiceCostByAccount[] = [];
  inventoryAnalytics: DashboardInventoryAnalytics = {
    category_cards: [],
    provider_inventory: [],
    idle_resources: {
      total_count: 0,
      by_category: [],
      groups: []
    },
    public_exposure: {
      total_count: 0,
      by_category: [],
      items: []
    },
    linked_account_count: 0
  };
  operationsSummary: DashboardOperationsSummary = {
    total_accounts: 0,
    active_accounts: 0,
    accounts_with_errors: 0,
    stale_accounts: 0,
    accounts_without_resources: 0,
    accounts_without_cost_data: 0
  };
  governanceSummary: DashboardGovernanceSummary = {
    idle_resource_count: 0,
    public_exposure_count: 0,
    untagged_resource_count: 0,
    running_compute_count: 0,
    stopped_compute_count: 0
  };
  executiveInsights: DashboardExecutiveInsights = {
    budget_vs_actual: {
      currency_code: 'USD',
      configured_budget: 0,
      actual_cost: 0,
      variance_amount: 0,
      percent_used: null,
      budget_alert_count: 0,
      has_budget: false
    },
    top_costly_accounts: [],
    top_costly_services: [],
    anomaly_alerts: [],
    savings_pipeline: {
      open_count: 0,
      accepted_count: 0,
      implemented_count: 0,
      dismissed_count: 0,
      estimated_monthly_savings: 0,
      top_recommendations: []
    }
  };
  operationsInsights: DashboardOperationsInsights = {
    orphaned_resources: [],
    expiring_credentials: [],
    failed_discoveries: [],
    stale_accounts: []
  };
  governanceInsights: DashboardGovernanceInsights = {
    publicly_exposed_assets: [],
    untagged_resources: [],
    noncompliant_regions: [],
    resources_without_owner_cost_center: [],
    risky_identity_patterns: [],
    tag_governance: {
      required_tags: [],
      total_resources_evaluated: 0,
      fully_tagged_count: 0,
      partially_tagged_count: 0,
      untagged_count: 0,
      coverage_by_tag: []
    }
  };
  optimizationInsights: DashboardOptimizationInsights = {
    idle_resource_scoring: {
      high_risk_count: 0,
      medium_risk_count: 0,
      total_estimated_monthly_savings: 0,
      factor_summary: [],
      resources: []
    },
    cost_anomalies: {
      total_count: 0,
      high_severity_count: 0,
      items: []
    },
    rightsizing_recommendations: {
      total_count: 0,
      estimated_monthly_savings: 0,
      items: []
    },
    commitment_planning: {
      candidate_count: 0,
      estimated_monthly_savings: 0,
      items: []
    }
  };
  accountHealthRows: DashboardAccountHealth[] = [];
  dashboardErrorMessage = '';
  trendErrorMessage = '';
  inventoryErrorMessage = '';
  selectedCloudAccountId: number | null = null;
  selectedInventoryCloudAccountId: number | null = null;
  isLoadingOverview = false;
  isLoadingTrends = false;
  isLoadingInventory = false;
  recommendationActionId: number | null = null;
  currentSavedViewId = 'all';
  productMessage = '';
  selectedActionCardId: string | null = null;
  selectedExecutiveDetailId: string | null = null;
  pageFilters: PageFilterState = {
    provider: 'ALL',
    accountId: null,
    region: 'ALL',
    environment: 'ALL',
    owner: 'ALL',
    application: 'ALL'
  };
  selectedProviderDrilldown: string | null = null;
  selectedAccountDrilldown: number | null = null;
  selectedResourceTypeDrilldown: string | null = null;
  selectedResourceDrilldown: number | null = null;
  readonly savedViews: SavedView[] = [
    { id: 'all', label: 'All Assets', description: 'Full multi-cloud dashboard view' },
    { id: 'production-only', label: 'Production only', description: 'Resources tagged as production' },
    { id: 'publicly-exposed', label: 'Publicly exposed', description: 'Public-facing assets only' },
    { id: 'idle-oci', label: 'Idle OCI resources', description: 'OCI idle cleanup candidates' }
  ];
  readonly lineChartType = 'line' as const;
  readonly barChartType = 'bar' as const;
  dailyTrendChartData: ChartData<'line'> = {
    labels: [],
    datasets: []
  };
  monthlyTrendChartData: ChartData<'bar'> = {
    labels: [],
    datasets: []
  };
  resourceCategoryChartData: ChartData<'doughnut'> = {
    labels: [],
    datasets: []
  };
  idleResourceChartData: ChartData<'bar'> = {
    labels: [],
    datasets: []
  };
  publicExposureChartData: ChartData<'bar'> = {
    labels: [],
    datasets: []
  };
  resourceProviderChartData: ChartData<'bar'> = {
    labels: [],
    datasets: []
  };
  readonly dailyTrendChartOptions: ChartOptions<'line'> = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        display: false
      }
    },
    scales: {
      x: {
        grid: {
          display: false
        }
      },
      y: {
        beginAtZero: true,
        grid: {
          color: 'rgba(148, 163, 184, 0.18)'
        }
      }
    }
  };
  readonly monthlyTrendChartOptions: ChartOptions<'bar'> = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        display: false
      }
    },
    scales: {
      x: {
        grid: {
          display: false
        }
      },
      y: {
        beginAtZero: true,
        grid: {
          color: 'rgba(148, 163, 184, 0.18)'
        }
      }
    }
  };
  readonly doughnutChartType = 'doughnut' as const;
  readonly resourceCategoryChartOptions: ChartOptions<'doughnut'> = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        position: 'bottom'
      }
    }
  };
  readonly resourceProviderChartOptions: ChartOptions<'bar'> = {
    responsive: true,
    maintainAspectRatio: false,
    indexAxis: 'y',
    plugins: {
      legend: {
        display: false
      }
    },
    scales: {
      x: {
        beginAtZero: true,
        grid: {
          color: 'rgba(148, 163, 184, 0.18)'
        }
      },
      y: {
        grid: {
          display: false
        }
      }
    }
  };
  readonly idleResourceChartOptions: ChartOptions<'bar'> = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        display: false
      }
    },
    scales: {
      x: {
        beginAtZero: true,
        grid: {
          color: 'rgba(148, 163, 184, 0.18)'
        }
      },
      y: {
        grid: {
          display: false
        }
      }
    }
  };
  readonly publicExposureChartOptions: ChartOptions<'bar'> = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        display: false
      }
    },
    scales: {
      x: {
        beginAtZero: true,
        grid: {
          color: 'rgba(148, 163, 184, 0.18)'
        }
      },
      y: {
        grid: {
          display: false
        }
      }
    }
  };

  constructor() {
    this.currentSavedViewId = this.readSavedView();
    this.applySavedView(this.currentSavedViewId, false, false);
    this.loadDashboard();
  }

  get selectedMonthStart(): string {
    const now = new Date();
    return `${now.getFullYear()}-${`${now.getMonth() + 1}`.padStart(2, '0')}-01`;
  }

  get providerFilterOptions(): string[] {
    return this.providerOrder.filter((provider) =>
      this.allDrilldownAccounts.some((account) => account.cloud_provider === provider)
    );
  }

  get accountFilterOptions(): DashboardDrilldownAccount[] {
    return this.allDrilldownAccounts.filter((account) =>
      this.pageFilters.provider === 'ALL' || account.cloud_provider === this.pageFilters.provider
    );
  }

  get regionFilterOptions(): string[] {
    return this.uniqueResourceValues('region_code');
  }

  get environmentFilterOptions(): string[] {
    return this.uniqueResourceValues('environment_tag');
  }

  get ownerFilterOptions(): string[] {
    return this.uniqueResourceValues('owner_tag');
  }

  get applicationFilterOptions(): string[] {
    return this.uniqueResourceValues('application_tag');
  }

  get filteredResources(): DashboardDrilldownResource[] {
    return this.allDrilldownResources;
  }

  get filteredAccountIds(): number[] {
    return Array.from(new Set(this.filteredResources.map((resource) => resource.cloud_account_id)));
  }

  get filteredDrilldownAccounts(): DashboardDrilldownAccount[] {
    const allowedIds = new Set(this.filteredAccountIds);
    return this.allDrilldownAccounts.filter((account) => allowedIds.has(account.cloud_account_id));
  }

  get actionCards(): ActionCard[] {
    const stoppedCompute = this.filteredResources.filter((resource) =>
      this.isComputeResource(resource) && this.isStoppedResource(resource)
    ).length;
    const exposedResources = this.filteredResources.filter((resource) => this.isPublicResource(resource)).length;
    const idleOciResources = this.filteredResources.filter((resource) =>
      this.isIdleResource(resource) &&
      resource.cloud_provider === 'OCI'
    ).length;
    const untaggedResources = this.filteredResources.filter((resource) => this.isUntaggedResource(resource)).length;

    return [
      {
        id: 'stopped-compute',
        title: 'Stopped compute instances',
        value: stoppedCompute,
        subtitle: 'Quick cleanup candidate list'
      },
      {
        id: 'publicly-exposed',
        title: 'Internet-reachable resources',
        value: exposedResources,
        subtitle: 'Exposure review items requiring validation'
      },
      {
        id: 'idle-oci',
        title: 'Idle OCI resources',
        value: idleOciResources,
        subtitle: 'OCI-specific idle inventory slice'
      },
      {
        id: 'untagged',
        title: 'Resources missing tags',
        value: untaggedResources,
        subtitle: 'Owner, environment, or app metadata missing'
      }
    ];
  }

  get drilldownBreadcrumbs(): DrilldownBreadcrumb[] {
    const crumbs: DrilldownBreadcrumb[] = [{ label: 'All Resources', level: 'root' }];
    if (this.selectedProviderDrilldown) {
      crumbs.push({ label: this.selectedProviderDrilldown, level: 'provider' });
    }
    if (this.selectedAccountDrilldown !== null) {
      crumbs.push({ label: this.getAccountLabel(this.selectedAccountDrilldown), level: 'account' });
    }
    if (this.selectedResourceTypeDrilldown) {
      crumbs.push({ label: this.selectedResourceTypeDrilldown, level: 'resourceType' });
    }
    if (this.selectedResource) {
      crumbs.push({ label: this.selectedResource.resource_name, level: 'resource' });
    }
    return crumbs;
  }

  get drilldownProviders(): DrilldownProviderItem[] {
    const counts = new Map<string, number>();
    for (const resource of this.filteredResources) {
      counts.set(resource.cloud_provider, (counts.get(resource.cloud_provider) ?? 0) + 1);
    }
    return Array.from(counts.entries())
      .map(([provider, count]) => ({ provider, count }))
      .sort((left, right) => {
        const leftIndex = this.providerOrder.indexOf(left.provider as ProviderCostItem['provider']);
        const rightIndex = this.providerOrder.indexOf(right.provider as ProviderCostItem['provider']);
        return (leftIndex === -1 ? 99 : leftIndex) - (rightIndex === -1 ? 99 : rightIndex);
      });
  }

  get drilldownResources(): DashboardDrilldownResource[] {
    let items = [...this.filteredResources];
    if (this.selectedProviderDrilldown) {
      items = items.filter((resource) => resource.cloud_provider === this.selectedProviderDrilldown);
    }
    if (this.selectedAccountDrilldown !== null) {
      items = items.filter((resource) => resource.cloud_account_id === this.selectedAccountDrilldown);
    }
    if (this.selectedResourceTypeDrilldown !== null) {
      items = items.filter((resource) => resource.resource_type === this.selectedResourceTypeDrilldown);
    }
    return items;
  }

  get drilldownAccounts(): DashboardDrilldownAccount[] {
    let items = [...this.filteredDrilldownAccounts];
    if (this.selectedProviderDrilldown) {
      items = items.filter((account) => account.cloud_provider === this.selectedProviderDrilldown);
    }
    return items;
  }

  get drilldownResourceTypes(): DrilldownResourceTypeItem[] {
    const counts = new Map<string, number>();
    for (const resource of this.drilldownResourcesBeforeTypeFilter) {
      counts.set(resource.resource_type, (counts.get(resource.resource_type) ?? 0) + 1);
    }
    return Array.from(counts.entries())
      .map(([resourceType, count]) => ({ resourceType, count }))
      .sort((left, right) => right.count - left.count || left.resourceType.localeCompare(right.resourceType));
  }

  private get drilldownResourcesBeforeTypeFilter(): DashboardDrilldownResource[] {
    let items = [...this.filteredResources];
    if (this.selectedProviderDrilldown) {
      items = items.filter((resource) => resource.cloud_provider === this.selectedProviderDrilldown);
    }
    if (this.selectedAccountDrilldown !== null) {
      items = items.filter((resource) => resource.cloud_account_id === this.selectedAccountDrilldown);
    }
    return items;
  }

  get selectedResource(): DashboardDrilldownResource | null {
    if (this.selectedResourceDrilldown === null) {
      return null;
    }
    return this.filteredResources.find((resource) => resource.resource_id === this.selectedResourceDrilldown) ?? null;
  }

  get visibleActionResourceRows(): DashboardDrilldownResource[] {
    return this.drilldownResources;
  }

  get selectedActionCardTitle(): string {
    return this.actionCards.find((card) => card.id === this.selectedActionCardId)?.title ?? 'Action Results';
  }

  get selectedActionCardResources(): DashboardDrilldownResource[] {
    if (!this.selectedActionCardId) {
      return [];
    }
    return this.getActionCardResources(this.selectedActionCardId);
  }

  get visibleSelectedActionCardResources(): DashboardDrilldownResource[] {
    return this.selectedActionCardResources;
  }

  get totalCostDisplay(): string {
    if (this.totalCostRows.length === 0) {
      return '$0.00';
    }

    return this.totalCostRows
      .map((row) => this.formatCurrency(row.total_cost, row.currency_code))
      .join(' • ');
  }

  get providerCosts(): ProviderCostItem[] {
    return this.providerOrder.map((provider) => {
      const matchingRows = this.providerCostRows.filter((row) => row.cloud_provider === provider);
      const amount = matchingRows.length > 0
        ? matchingRows.map((row) => this.formatCurrency(row.total_cost, row.currency_code)).join(' • ')
        : '$0.00';

      return {
        provider,
        amount
      };
    });
  }

  get activeProviderCount(): number {
    return this.providerCostRows.length;
  }

  get operationsKpiCards(): OperationsKpiCard[] {
    return [
      {
        label: 'Linked Accounts',
        value: this.operationsSummary.total_accounts,
        subtitle: `${this.operationsSummary.active_accounts} active`
      },
      {
        label: 'Stale Accounts',
        value: this.operationsSummary.stale_accounts,
        subtitle: 'No recent sync or account update'
      },
      {
        label: 'Missing Inventory',
        value: this.operationsSummary.accounts_without_resources,
        subtitle: 'Accounts with no discovered resources'
      },
      {
        label: 'Cost Gaps',
        value: this.operationsSummary.accounts_without_cost_data,
        subtitle: 'Accounts without recent cost data'
      }
    ];
  }

  get governanceKpiCards(): OperationsKpiCard[] {
    return [
      {
        label: 'Idle Resources',
        value: this.governanceSummary.idle_resource_count,
        subtitle: 'Candidates for cleanup or scheduling'
      },
      {
        label: 'Exposure Review',
        value: this.governanceSummary.public_exposure_count,
        subtitle: 'Internet-reachable resources needing validation'
      },
      {
        label: 'Untagged Resources',
        value: this.governanceSummary.untagged_resource_count,
        subtitle: 'Needs owner, app, or cost-center tags'
      },
      {
        label: 'Stopped Compute',
        value: this.governanceSummary.stopped_compute_count,
        subtitle: `${this.governanceSummary.running_compute_count} running compute instances`
      }
    ];
  }

  get executiveKpiCards(): InsightKpiCard[] {
    const budget = this.executiveInsights.budget_vs_actual;
    const pipeline = this.executiveInsights.savings_pipeline;
    return [
      {
        id: 'budget-vs-actual',
        label: 'Budget vs Actual',
        value: budget.has_budget
          ? `${budget.percent_used?.toFixed(1) ?? '0.0'}%`
          : 'Not set',
        subtitle: budget.has_budget
          ? `${this.formatCurrency(budget.actual_cost, budget.currency_code)} of ${this.formatCurrency(budget.configured_budget, budget.currency_code)}`
          : 'No budget alerts configured yet'
      },
      {
        id: 'anomaly-alerts',
        label: 'Anomaly Alerts',
        value: `${this.executiveInsights.anomaly_alerts.length}`,
        subtitle: 'Latest alert events requiring review'
      },
      {
        id: 'savings-pipeline',
        label: 'Savings Pipeline',
        value: this.formatCurrency(pipeline.estimated_monthly_savings, this.primaryCurrencyCode),
        subtitle: `${pipeline.open_count} open and ${pipeline.accepted_count} accepted opportunities`
      }
    ];
  }

  get operationsInsightCards(): InsightKpiCard[] {
    return [
      {
        id: 'orphaned-assets',
        label: 'Orphaned Assets',
        value: `${this.operationsInsights.orphaned_resources.length}`,
        subtitle: 'Potential disks, IPs, or load balancers without active use'
      },
      {
        id: 'failed-discoveries',
        label: 'Failed Discoveries',
        value: `${this.operationsInsights.failed_discoveries.length}`,
        subtitle: 'Accounts currently failing inventory discovery'
      }
    ];
  }

  get primaryCurrencyCode(): string {
    return this.totalCostRows[0]?.currency_code ?? 'USD';
  }

  get executiveAnomalyDetailRows(): ExecutiveAnomalyDetailRow[] {
    if (this.optimizationInsights.cost_anomalies.items.length > 0) {
      return this.optimizationInsights.cost_anomalies.items.map((item) => ({
        title: item.service_name || item.account_name || item.anomaly_type,
        subtitle: `${item.cloud_provider || 'Multi-cloud'} · ${item.scope_label}`,
        message: item.message,
        severity: item.severity,
        baselineAmount: item.baseline_amount,
        currentAmount: item.current_amount,
        currencyCode: item.currency_code,
        changePercent: item.change_percent,
      }));
    }
    return this.executiveInsights.anomaly_alerts.map((item) => ({
      title: item.alert_type,
      subtitle: `${item.account_name || 'Global'} · ${item.cloud_provider || 'N/A'}`,
      message: item.alert_message,
      severity: item.severity,
      baselineAmount: item.threshold_value,
      currentAmount: item.current_value,
      currencyCode: this.primaryCurrencyCode,
      changePercent: null,
    }));
  }

  get selectedTrendAccountLabel(): string {
    return this.getAccountLabel(this.selectedCloudAccountId);
  }

  get latestDailyTrendDate(): string | null {
    if (this.dailyTrendRows.length === 0) {
      return null;
    }
    return this.dailyTrendRows
      .map((row) => row.usage_date)
      .sort((left, right) => right.localeCompare(left))[0] ?? null;
  }

  get dailyTrendFreshnessLabel(): string {
    const latestDate = this.latestDailyTrendDate;
    if (!latestDate) {
      return 'No daily cost data available';
    }

    const latest = this.parseIsoDate(latestDate);
    const today = new Date();
    const todayAtMidnight = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    const diffMs = todayAtMidnight.getTime() - latest.getTime();
    const diffDays = Math.max(0, Math.round(diffMs / 86400000));

    if (diffDays <= 1) {
      return `Latest available daily cost: ${this.formatLongDateLabel(latestDate)}`;
    }

    return `Latest available daily cost: ${this.formatLongDateLabel(latestDate)} (${diffDays} days behind)`;
  }

  get selectedInventoryAccountLabel(): string {
    return this.getAccountLabel(this.selectedInventoryCloudAccountId);
  }

  get resourceCategoryCards(): ResourceCategoryCard[] {
    return this.inventoryAnalytics.category_cards as ResourceCategoryCard[];
  }

  get resourceProviderInventory(): ResourceProviderInventory[] {
    return this.inventoryAnalytics.provider_inventory.map((item) => ({
      provider: item.cloud_provider,
      count: item.resource_count
    }));
  }

  get idleResourceTypeItems(): IdleResourceTypeItem[] {
    return this.inventoryAnalytics.idle_resources.by_category as IdleResourceTypeItem[];
  }

  get totalIdleResourceCount(): number {
    return this.inventoryAnalytics.idle_resources.total_count;
  }

  get hasIdleResourceData(): boolean {
    return this.totalIdleResourceCount > 0;
  }

  get idleResourceDetails(): IdleResourceDetailItem[] {
    return this.inventoryAnalytics.idle_resources.groups.flatMap((group) =>
      group.items.map((item) => this.mapIdleResourceItem(item))
    );
  }

  get idleResourceGroups(): IdleResourceGroup[] {
    return this.inventoryAnalytics.idle_resources.groups.map((group) => ({
      resourceType: group.resource_type,
      count: group.count,
      items: group.items.map((item) => this.mapIdleResourceItem(item))
    }));
  }

  get publiclyExposedResources(): PublicExposureResourceItem[] {
    return this.inventoryAnalytics.public_exposure.items.map((item) => this.mapPublicExposureItem(item));
  }

  get publicExposureSummaryItems(): PublicExposureSummaryItem[] {
    return this.inventoryAnalytics.public_exposure.by_category as PublicExposureSummaryItem[];
  }

  get totalPublicExposureCount(): number {
    return this.inventoryAnalytics.public_exposure.total_count;
  }

  get hasPublicExposureData(): boolean {
    return this.totalPublicExposureCount > 0;
  }

  get hasDailyTrendData(): boolean {
    return this.dailyTrendChartData.datasets.length > 0 && this.dailyTrendChartData.labels !== undefined && this.dailyTrendChartData.labels.length > 0;
  }

  get hasMonthlyTrendData(): boolean {
    return this.monthlyTrendChartData.datasets.length > 0 && this.monthlyTrendChartData.labels !== undefined && this.monthlyTrendChartData.labels.length > 0;
  }

  onTrendAccountChange(event: Event): void {
    const target = event.target as HTMLSelectElement;
    this.pageFilters.accountId = target.value === 'all' ? null : Number(target.value);
    this.loadOverview();
  }

  onInventoryAccountChange(event: Event): void {
    const target = event.target as HTMLSelectElement;
    this.pageFilters.accountId = target.value === 'all' ? null : Number(target.value);
    this.loadOverview();
  }

  onProviderFilterChange(event: Event): void {
    const target = event.target as HTMLSelectElement;
    this.pageFilters.provider = target.value || 'ALL';
    if (
      this.pageFilters.accountId !== null &&
      !this.accountFilterOptions.some((account) => account.cloud_account_id === this.pageFilters.accountId)
    ) {
      this.pageFilters.accountId = null;
    }
    this.loadOverview();
  }

  onAccountFilterChange(event: Event): void {
    const target = event.target as HTMLSelectElement;
    this.pageFilters.accountId = target.value === 'all' ? null : Number(target.value);
    this.loadOverview();
  }

  onRegionFilterChange(event: Event): void {
    this.pageFilters.region = (event.target as HTMLSelectElement).value || 'ALL';
    this.loadOverview();
  }

  onEnvironmentFilterChange(event: Event): void {
    this.pageFilters.environment = (event.target as HTMLSelectElement).value || 'ALL';
    this.loadOverview();
  }

  onOwnerFilterChange(event: Event): void {
    this.pageFilters.owner = (event.target as HTMLSelectElement).value || 'ALL';
    this.loadOverview();
  }

  onApplicationFilterChange(event: Event): void {
    this.pageFilters.application = (event.target as HTMLSelectElement).value || 'ALL';
    this.loadOverview();
  }

  applySavedView(viewId: string, persist: boolean = true, reload: boolean = true): void {
    this.currentSavedViewId = viewId;
    this.pageFilters = {
      provider: 'ALL',
      accountId: null,
      region: 'ALL',
      environment: 'ALL',
      owner: 'ALL',
      application: 'ALL'
    };

    if (viewId === 'production-only') {
      this.pageFilters.environment = 'production';
    } else if (viewId === 'idle-oci') {
      this.pageFilters.provider = 'OCI';
    }

    if (persist) {
      this.writeSavedView(viewId);
    }
    if (reload) {
      this.loadOverview();
    }
  }

  clearAllFilters(): void {
    this.applySavedView('all');
  }

  drillToProvider(provider: string): void {
    this.selectedProviderDrilldown = provider;
    this.selectedAccountDrilldown = null;
    this.selectedResourceTypeDrilldown = null;
    this.selectedResourceDrilldown = null;
  }

  drillToAccount(cloudAccountId: number): void {
    const account = this.allDrilldownAccounts.find((item) => item.cloud_account_id === cloudAccountId);
    this.selectedProviderDrilldown = account?.cloud_provider ?? this.selectedProviderDrilldown;
    this.selectedAccountDrilldown = cloudAccountId;
    this.selectedResourceTypeDrilldown = null;
    this.selectedResourceDrilldown = null;
  }

  drillToResourceType(resourceType: string): void {
    this.selectedResourceTypeDrilldown = resourceType;
    this.selectedResourceDrilldown = null;
  }

  drillToResource(resourceId: number): void {
    const resource = this.filteredResources.find((item) => item.resource_id === resourceId);
    if (!resource) {
      return;
    }
    this.selectedProviderDrilldown = resource.cloud_provider;
    this.selectedAccountDrilldown = resource.cloud_account_id;
    this.selectedResourceTypeDrilldown = resource.resource_type;
    this.selectedResourceDrilldown = resourceId;
  }

  resetDrilldown(level: DrilldownBreadcrumb['level']): void {
    if (level === 'root') {
      this.selectedProviderDrilldown = null;
      this.selectedAccountDrilldown = null;
      this.selectedResourceTypeDrilldown = null;
      this.selectedResourceDrilldown = null;
      return;
    }
    if (level === 'provider') {
      this.selectedAccountDrilldown = null;
      this.selectedResourceTypeDrilldown = null;
      this.selectedResourceDrilldown = null;
      return;
    }
    if (level === 'account') {
      this.selectedResourceTypeDrilldown = null;
      this.selectedResourceDrilldown = null;
      return;
    }
    if (level === 'resourceType') {
      this.selectedResourceDrilldown = null;
    }
  }

  viewActionCard(cardId: string): void {
    const matchingResources = this.getActionCardResources(cardId);
    this.selectedActionCardId = cardId;
    if (matchingResources.length > 0) {
      this.scrollToActionResults();
      this.productMessage = `Showing ${matchingResources.length} ${cardId.replace(/-/g, ' ')} resources below.`;
      return;
    }
    this.scrollToActionResults();
    this.productMessage = `No ${cardId.replace(/-/g, ' ')} resources are available in the current dashboard data.`;
  }

  clearActionResults(): void {
    this.selectedActionCardId = null;
  }

  openExecutiveDetail(card: InsightKpiCard): void {
    if (card.id !== 'anomaly-alerts') {
      return;
    }
    this.selectedExecutiveDetailId = card.id;
  }

  closeExecutiveDetail(): void {
    this.selectedExecutiveDetailId = null;
  }

  isExecutiveDetailCard(card: InsightKpiCard): boolean {
    return card.id === 'anomaly-alerts';
  }

  trackByProvider(_index: number, item: ProviderCostItem): string {
    return item.provider;
  }

  trackByCloudAccount(
    _index: number,
    account: DashboardLinkedAccount | DashboardDrilldownAccount
  ): number {
    return account.cloud_account_id;
  }

  trackByDrilldownProvider(_index: number, item: DrilldownProviderItem): string {
    return item.provider;
  }

  trackByDrilldownResourceType(_index: number, item: DrilldownResourceTypeItem): string {
    return item.resourceType;
  }

  get accountServiceGroups(): AccountServiceGroup[] {
    return this.serviceCostByAccountRows.map((group) => ({
      accountKey: `${group.cloud_account_id}`,
      accountName: group.account_name,
      provider: group.cloud_provider,
      services: group.services.map((item) => ({
        serviceName: item.service_label,
        amount: this.formatCurrency(item.total_cost, item.currency_code)
      }))
    }));
  }

  trackByAccountServiceGroup(_index: number, group: AccountServiceGroup): string {
    return group.accountKey;
  }

  trackByProviderService(_index: number, item: ProviderServiceCostItem): string {
    return item.serviceName;
  }

  trackByOperationsKpi(_index: number, item: OperationsKpiCard): string {
    return item.label;
  }

  trackByInsightKpi(_index: number, item: InsightKpiCard): string {
    return item.label;
  }

  trackByAccountHealth(_index: number, item: DashboardAccountHealth): number {
    return item.cloud_account_id;
  }

  trackByPublicExposureResource(_index: number, item: PublicExposureResourceItem): number {
    return item.resourceId;
  }

  trackByIdleResource(_index: number, item: IdleResourceDetailItem): number {
    return item.resourceId;
  }

  trackByIdleResourceGroup(_index: number, item: IdleResourceGroup): string {
    return item.resourceType;
  }

  trackByRecommendation(_index: number, item: DashboardRecommendation): number {
    return item.recommendation_id;
  }

  approveRecommendation(recommendation: DashboardRecommendation): void {
    this.runRecommendationAction(recommendation.recommendation_id, 'approve');
  }

  dismissRecommendation(recommendation: DashboardRecommendation): void {
    this.runRecommendationAction(recommendation.recommendation_id, 'dismiss');
  }

  isRecommendationActionLoading(recommendationId: number): boolean {
    return this.recommendationActionId === recommendationId;
  }

  get visibleSavingsPipelineRecommendations(): DashboardRecommendation[] {
    return this.executiveInsights.savings_pipeline.top_recommendations;
  }

  exportCurrentViewAsCsv(): void {
    const rows = this.filteredResources.map((resource) => ({
      provider: resource.cloud_provider,
      account: resource.account_name,
      region: resource.region_code ?? '',
      resource_name: resource.resource_name,
      resource_type: resource.resource_type,
      service_name: resource.service_name,
      lifecycle_state: resource.lifecycle_state,
      owner: resource.owner_tag ?? '',
      environment: resource.environment_tag ?? '',
      application: resource.application_tag ?? '',
      exposure: resource.network_exposure_level ?? resource.canonical_exposure_category ?? '',
    }));
    this.downloadCsv('dashboard-current-view.csv', rows);
  }

  exportCurrentViewAsExcel(): void {
    const html = this.buildHtmlTableDocument(this.filteredResources);
    this.downloadBlob('dashboard-current-view.xls', html, 'application/vnd.ms-excel');
  }

  exportCurrentViewAsPdf(): void {
    const popup = window.open('', '_blank', 'width=1100,height=800');
    if (!popup) {
      this.productMessage = 'Pop-up blocked. Allow pop-ups to export PDF summary.';
      return;
    }

    popup.document.write(this.buildPrintableSummaryDocument());
    popup.document.close();
    popup.focus();
    popup.print();
  }

  exportActionCard(cardId: string): void {
    const rows = this.getActionCardResources(cardId);
    this.downloadCsv(`${cardId}.csv`, rows.map((resource) => ({
      provider: resource.cloud_provider,
      account: resource.account_name,
      region: resource.region_code ?? '',
      resource_name: resource.resource_name,
      resource_type: resource.resource_type,
      lifecycle_state: resource.lifecycle_state,
    })));
  }

  createRecommendationTicket(cardId: string): void {
    const resources = this.getActionCardResources(cardId).slice(0, 25);
    const title = this.actionCards.find((item) => item.id === cardId)?.title ?? 'Resource review';
    const lines = [
      `# ${title}`,
      '',
      `Generated: ${new Date().toISOString()}`,
      `Filtered resources: ${resources.length}`,
      '',
      '## Suggested Action',
      `Review ${title.toLowerCase()} and raise cleanup or governance recommendations.`,
      '',
      '## Resource Sample',
      ...resources.map((resource) =>
        `- ${resource.cloud_provider} | ${resource.account_name} | ${resource.resource_name} | ${resource.resource_type} | ${resource.region_code ?? 'Unknown'}`
      )
    ];
    this.downloadBlob(`${cardId}-ticket.md`, lines.join('\n'), 'text/markdown;charset=utf-8');
    this.productMessage = 'Recommendation ticket draft exported.';
  }

  private loadDashboard(): void {
    this.loadOverview();
  }

  private loadOverview(): void {
    this.isLoadingOverview = true;
    this.isLoadingTrends = true;
    this.isLoadingInventory = true;
    this.dashboardErrorMessage = '';

    this.dashboardService.getDashboard(this.selectedMonthStart, this.buildDashboardQueryFilters()).pipe(
      finalize(() => {
        this.isLoadingOverview = false;
        this.isLoadingTrends = false;
        this.isLoadingInventory = false;
      })
    ).subscribe({
      next: (dashboard) => {
        this.applyDashboardResponse(dashboard);
      },
      error: (error: HttpErrorResponse) => {
        this.resetDashboardState();
        this.dashboardErrorMessage = this.resolveErrorMessage(
          error,
          'Unable to load dashboard cost data right now.'
        );
      }
    });
  }

  private buildDashboardQueryFilters(): DashboardQueryFilters {
    return {
      cloudAccountId: this.pageFilters.accountId,
      provider: this.pageFilters.provider,
      region: this.pageFilters.region,
      environment: this.pageFilters.environment,
      owner: this.pageFilters.owner,
      application: this.pageFilters.application,
      savedView: this.currentSavedViewId
    };
  }

  private applyDashboardResponse(dashboard: DashboardResponse): void {
    this.rawDashboard = dashboard;
    this.allDrilldownAccounts = dashboard.drilldown.accounts;
    this.allDrilldownResources = dashboard.drilldown.resources;
    this.allDailyCostRows = dashboard.drilldown.daily_costs;
    this.allMonthlyCostRows = dashboard.drilldown.monthly_costs;
    this.allServiceCostRows = dashboard.drilldown.service_costs;
    this.cloudAccounts = dashboard.linked_accounts;
    this.totalCostRows = dashboard.total_cost;
    this.providerCostRows = dashboard.cost_by_provider;
    this.dailyTrendRows = dashboard.cost_trend;
    this.monthlyTrendRows = dashboard.monthly_trend;
    this.serviceCostByAccountRows = dashboard.service_cost_by_account;
    this.operationsSummary = dashboard.operations_summary;
    this.governanceSummary = dashboard.governance_summary;
    this.executiveInsights = dashboard.executive_insights;
    this.operationsInsights = dashboard.operations_insights;
    this.governanceInsights = dashboard.governance_insights;
    this.optimizationInsights = dashboard.optimization_insights;
    this.accountHealthRows = dashboard.account_health;
    this.inventoryAnalytics = dashboard.inventory_analytics;
    this.selectedCloudAccountId = this.pageFilters.accountId;
    this.selectedInventoryCloudAccountId = this.pageFilters.accountId;
    this.trendErrorMessage = '';
    this.inventoryErrorMessage = '';
    this.ensureValidDrilldown(this.filteredResources);
    this.buildTrendCharts();
    this.buildResourceCharts();
  }

  private resetDashboardState(): void {
    this.rawDashboard = null;
    this.allDrilldownAccounts = [];
    this.allDrilldownResources = [];
    this.allDailyCostRows = [];
    this.allMonthlyCostRows = [];
    this.allServiceCostRows = [];
    this.cloudAccounts = [];
    this.totalCostRows = [];
    this.providerCostRows = [];
    this.operationsSummary = {
      total_accounts: 0,
      active_accounts: 0,
      accounts_with_errors: 0,
      stale_accounts: 0,
      accounts_without_resources: 0,
      accounts_without_cost_data: 0
    };
    this.governanceSummary = {
      idle_resource_count: 0,
      public_exposure_count: 0,
      untagged_resource_count: 0,
      running_compute_count: 0,
      stopped_compute_count: 0
    };
    this.executiveInsights = {
      budget_vs_actual: {
        currency_code: 'USD',
        configured_budget: 0,
        actual_cost: 0,
        variance_amount: 0,
        percent_used: null,
        budget_alert_count: 0,
        has_budget: false
      },
      top_costly_accounts: [],
      top_costly_services: [],
      anomaly_alerts: [],
      savings_pipeline: {
        open_count: 0,
        accepted_count: 0,
        implemented_count: 0,
        dismissed_count: 0,
        estimated_monthly_savings: 0,
        top_recommendations: []
      }
    };
    this.operationsInsights = {
      orphaned_resources: [],
      expiring_credentials: [],
      failed_discoveries: [],
      stale_accounts: []
    };
    this.governanceInsights = {
      publicly_exposed_assets: [],
      untagged_resources: [],
      noncompliant_regions: [],
      resources_without_owner_cost_center: [],
      risky_identity_patterns: [],
      tag_governance: {
        required_tags: [],
        total_resources_evaluated: 0,
        fully_tagged_count: 0,
        partially_tagged_count: 0,
        untagged_count: 0,
        coverage_by_tag: []
      }
    };
    this.optimizationInsights = {
      idle_resource_scoring: {
        high_risk_count: 0,
        medium_risk_count: 0,
        total_estimated_monthly_savings: 0,
        factor_summary: [],
        resources: []
      },
      cost_anomalies: {
        total_count: 0,
        high_severity_count: 0,
        items: []
      },
      rightsizing_recommendations: {
        total_count: 0,
        estimated_monthly_savings: 0,
        items: []
      },
      commitment_planning: {
        candidate_count: 0,
        estimated_monthly_savings: 0,
        items: []
      }
    };
    this.accountHealthRows = [];
    this.serviceCostByAccountRows = [];
    this.inventoryAnalytics = {
      category_cards: [],
      provider_inventory: [],
      idle_resources: { total_count: 0, by_category: [], groups: [] },
      public_exposure: { total_count: 0, by_category: [], items: [] },
      linked_account_count: 0
    };
    this.buildResourceCharts();
  }

  private buildTrendCharts(): void {
    const dailyTotals = new Map<string, number>();

    for (const row of this.dailyTrendRows) {
      const existingTotal = dailyTotals.get(row.usage_date) ?? 0;
      dailyTotals.set(row.usage_date, existingTotal + row.total_cost);
    }

    const orderedDailyPoints = this.buildDailyTrendPoints(dailyTotals);

    this.dailyTrendChartData = {
      labels: orderedDailyPoints.map((point) => this.formatDateLabel(point.usageDate)),
      datasets: [
        {
          data: orderedDailyPoints.map((point) => point.totalCost),
          label: 'Daily Spend',
          borderColor: '#0f766e',
          backgroundColor: 'rgba(20, 184, 166, 0.16)',
          fill: true,
          tension: 0.3,
          pointRadius: 4,
          pointHoverRadius: 6,
          spanGaps: false
        }
      ]
    };

    const monthlyTotals = new Map<string, number>();
    for (const row of this.monthlyTrendRows) {
      const existingTotal = monthlyTotals.get(row.month_start) ?? 0;
      monthlyTotals.set(row.month_start, existingTotal + row.total_cost);
    }
    const orderedMonthlyPoints = this.buildMonthlyTrendPoints(monthlyTotals);

    this.monthlyTrendChartData = {
      labels: orderedMonthlyPoints.map((point) => this.formatMonthLabel(point.monthStart)),
      datasets: [
        {
          data: orderedMonthlyPoints.map((point) => point.totalCost),
          label: 'Monthly Spend',
          backgroundColor: ['#2563eb', '#0ea5e9', '#14b8a6', '#22c55e', '#f59e0b', '#f97316'],
          borderRadius: 12,
          borderSkipped: false
        }
      ]
    };
  }

  private buildDailyTrendPoints(dailyTotals: Map<string, number>): Array<{ usageDate: string; totalCost: number | null }> {
    const monthStart = this.parseIsoDate(this.selectedMonthStart);
    const today = new Date();
    const rangeEnd = today.getFullYear() === monthStart.getFullYear() && today.getMonth() === monthStart.getMonth()
      ? today
      : new Date(monthStart.getFullYear(), monthStart.getMonth() + 1, 0);

    const points: Array<{ usageDate: string; totalCost: number | null }> = [];
    for (let day = 1; day <= rangeEnd.getDate(); day += 1) {
      const current = new Date(monthStart.getFullYear(), monthStart.getMonth(), day);
      const usageDate = this.toIsoDate(current);
      points.push({
        usageDate,
        totalCost: dailyTotals.has(usageDate) ? dailyTotals.get(usageDate) ?? null : null
      });
    }
    return points;
  }

  private buildMonthlyTrendPoints(monthlyTotals: Map<string, number>): Array<{ monthStart: string; totalCost: number | null }> {
    const selectedMonth = this.parseIsoDate(this.selectedMonthStart);
    const points: Array<{ monthStart: string; totalCost: number | null }> = [];

    for (let offset = 5; offset >= 0; offset -= 1) {
      const monthDate = new Date(selectedMonth.getFullYear(), selectedMonth.getMonth() - offset, 1);
      const monthStart = this.toIsoDate(monthDate);
      points.push({
        monthStart,
        totalCost: monthlyTotals.has(monthStart) ? monthlyTotals.get(monthStart) ?? null : null
      });
    }

    return points;
  }

  private buildResourceCharts(): void {
    const counts = this.resourceCategoryCards;
    const idleCounts = this.idleResourceTypeItems;
    const publicExposureCounts = this.publicExposureSummaryItems;

    this.resourceCategoryChartData = {
      labels: ['Compute', 'Storage', 'Databases', 'Kubernetes', 'Network'],
      datasets: [
        {
          data: counts.map((item) => item.count),
          backgroundColor: ['#2563eb', '#0ea5e9', '#14b8a6', '#8b5cf6', '#f97316'],
          borderColor: '#ffffff',
          borderWidth: 3
        }
      ]
    };

    this.idleResourceChartData = {
      labels: ['Compute', 'Storage', 'Databases', 'Kubernetes', 'Network'],
      datasets: [
        {
          data: idleCounts.map((item) => item.count),
          label: 'Idle Resources',
          backgroundColor: ['#dc2626', '#f97316', '#f59e0b', '#d946ef', '#6366f1'],
          borderRadius: 10,
          borderSkipped: false
        }
      ]
    };

    this.publicExposureChartData = {
      labels: ['Compute', 'Storage', 'Databases', 'Kubernetes', 'Network'],
      datasets: [
        {
          data: [
            ...publicExposureCounts.map((item) => item.count)
          ],
          label: 'Potential Public Exposure',
          backgroundColor: ['#be123c', '#ea580c', '#ca8a04', '#9333ea', '#2563eb'],
          borderRadius: 10,
          borderSkipped: false
        }
      ]
    };

    const providerInventory = this.resourceProviderInventory;
    this.resourceProviderChartData = {
      labels: providerInventory.map((item) => item.provider),
      datasets: [
        {
          data: providerInventory.map((item) => item.count),
          backgroundColor: ['#2563eb', '#0ea5e9', '#14b8a6', '#8b5cf6'],
          borderRadius: 10,
          borderSkipped: false
        }
      ]
    };
  }

  private uniqueResourceValues(
    field: 'region_code' | 'environment_tag' | 'owner_tag' | 'application_tag'
  ): string[] {
    const values = new Set<string>();
    for (const resource of this.filterResources(this.allDrilldownResources, field)) {
      const value = resource[field];
      if (typeof value === 'string' && value.trim()) {
        values.add(value.trim());
      }
    }
    return Array.from(values).sort((left, right) => left.localeCompare(right));
  }

  private filterResources(
    resources: DashboardDrilldownResource[],
    excludeField?: 'region_code' | 'environment_tag' | 'owner_tag' | 'application_tag'
  ): DashboardDrilldownResource[] {
    return resources.filter((resource) => {
      if (this.pageFilters.provider !== 'ALL' && resource.cloud_provider !== this.pageFilters.provider) {
        return false;
      }
      if (this.pageFilters.accountId !== null && resource.cloud_account_id !== this.pageFilters.accountId) {
        return false;
      }
      if (excludeField !== 'region_code' && this.pageFilters.region !== 'ALL' && (resource.region_code ?? '') !== this.pageFilters.region) {
        return false;
      }
      if (
        excludeField !== 'environment_tag' &&
        this.pageFilters.environment !== 'ALL' &&
        (resource.environment_tag ?? '').toLowerCase() !== this.pageFilters.environment.toLowerCase()
      ) {
        return false;
      }
      if (
        excludeField !== 'owner_tag' &&
        this.pageFilters.owner !== 'ALL' &&
        (resource.owner_tag ?? '').toLowerCase() !== this.pageFilters.owner.toLowerCase()
      ) {
        return false;
      }
      if (
        excludeField !== 'application_tag' &&
        this.pageFilters.application !== 'ALL' &&
        (resource.application_tag ?? '').toLowerCase() !== this.pageFilters.application.toLowerCase()
      ) {
        return false;
      }
      if (this.currentSavedViewId === 'publicly-exposed' && !this.isPublicResource(resource)) {
        return false;
      }
      if (this.currentSavedViewId === 'idle-oci' && !(resource.cloud_provider === 'OCI' && this.isIdleResource(resource))) {
        return false;
      }
      return true;
    });
  }

  private aggregateCurrencyTotals<T extends { currency_code: string; total_cost: number }>(
    rows: T[],
    field: 'total_cost'
  ): DashboardTotalCost[] {
    const totals = new Map<string, number>();
    for (const row of rows) {
      totals.set(row.currency_code, (totals.get(row.currency_code) ?? 0) + row[field]);
    }
    return Array.from(totals.entries()).map(([currency_code, total_cost]) => ({ currency_code, total_cost }));
  }

  private aggregateProviderCurrencyTotals<T extends { cloud_provider: string; currency_code: string; total_cost: number }>(
    rows: T[],
    field: 'total_cost'
  ): DashboardCostByProvider[] {
    const totals = new Map<string, number>();
    for (const row of rows) {
      const key = `${row.cloud_provider}|${row.currency_code}`;
      totals.set(key, (totals.get(key) ?? 0) + row[field]);
    }
    return Array.from(totals.entries()).map(([key, total_cost]) => {
      const [cloud_provider, currency_code] = key.split('|');
      return { cloud_provider, currency_code, total_cost };
    });
  }

  private aggregateDailyTrendRows(rows: DashboardDrilldownDailyCost[]): DashboardCostTrend[] {
    const totals = new Map<string, number>();
    const currency = rows[0]?.currency_code ?? this.primaryCurrencyCode;
    for (const row of rows) {
      totals.set(row.usage_date, (totals.get(row.usage_date) ?? 0) + row.total_cost);
    }
    return Array.from(totals.entries())
      .sort((left, right) => left[0].localeCompare(right[0]))
      .map(([usage_date, total_cost]) => ({ usage_date, currency_code: currency, total_cost }));
  }

  private aggregateMonthlyTrendRows(rows: DashboardDrilldownMonthlyCost[]): DashboardMonthlyTrend[] {
    const totals = new Map<string, number>();
    const currency = rows[0]?.currency_code ?? this.primaryCurrencyCode;
    for (const row of rows) {
      totals.set(row.month_start, (totals.get(row.month_start) ?? 0) + row.total_cost);
    }
    return Array.from(totals.entries())
      .sort((left, right) => left[0].localeCompare(right[0]))
      .map(([month_start, total_cost]) => ({ month_start, currency_code: currency, total_cost }));
  }

  private buildServiceCostByAccountRows(
    accounts: DashboardDrilldownAccount[],
    serviceRows: DashboardDrilldownServiceCost[]
  ): DashboardServiceCostByAccount[] {
    return accounts.map((account) => ({
      cloud_account_id: account.cloud_account_id,
      account_name: account.account_name,
      cloud_provider: account.cloud_provider as 'AWS' | 'AZURE' | 'GCP' | 'OCI',
      services: serviceRows
        .filter((row) => row.cloud_account_id === account.cloud_account_id)
        .sort((left, right) => right.total_cost - left.total_cost)
        .slice(0, 4)
        .map((row) => ({
          service_label: row.service_name,
          canonical_service_category: row.canonical_service_category,
          currency_code: row.currency_code,
          total_cost: row.total_cost
        }))
    }));
  }

  private buildFilteredAccountHealthRows(
    accounts: DashboardDrilldownAccount[],
    resources: DashboardDrilldownResource[],
    dailyRows: DashboardDrilldownDailyCost[]
  ): DashboardAccountHealth[] {
    return accounts.map((account) => {
      const accountResources = resources.filter((resource) => resource.cloud_account_id === account.cloud_account_id);
      const lastResourceRefresh = accountResources
        .map((resource) => resource.updated_at)
        .filter((value): value is string => Boolean(value))
        .sort();
      const lastCostUsage = dailyRows
        .filter((row) => row.cloud_account_id === account.cloud_account_id)
        .map((row) => row.usage_date)
        .sort();

      return {
        cloud_account_id: account.cloud_account_id,
        cloud_provider: account.cloud_provider as 'AWS' | 'AZURE' | 'GCP' | 'OCI',
        account_name: account.account_name,
        status: account.status as 'ACTIVE' | 'INACTIVE' | 'ERROR',
        region_code: account.region_code,
        last_account_update_at: account.updated_at,
        last_resource_refresh_at: lastResourceRefresh[lastResourceRefresh.length - 1] ?? null,
        last_cost_usage_date: lastCostUsage[lastCostUsage.length - 1] ?? null,
        resource_count: accountResources.length,
        idle_resource_count: accountResources.filter((resource) => this.isIdleResource(resource)).length,
        public_exposure_count: accountResources.filter((resource) => this.isPublicResource(resource)).length,
        freshness_status: account.status === 'ERROR'
          ? 'ERROR'
          : accountResources.length === 0
            ? 'NO_DISCOVERY'
            : 'HEALTHY',
        latest_discovery_ui_status: null,
        latest_discovery_progress: null,
        last_successful_sync_at: null,
        last_discovery_run_status: null
      };
    });
  }

  private buildInventoryAnalyticsFromResources(
    accounts: DashboardDrilldownAccount[],
    resources: DashboardDrilldownResource[]
  ): DashboardInventoryAnalytics {
    const categoryOrder: ResourceCategory[] = ['compute', 'storage', 'database', 'kubernetes', 'network'];
    const categoryLabels: Record<ResourceCategory, { label: string; subtitle: string }> = {
      compute: { label: 'Compute Instances', subtitle: 'VMs, EC2, Compute Engine' },
      storage: { label: 'Storage', subtitle: 'S3, Blob, Buckets' },
      database: { label: 'Databases', subtitle: 'RDS, Cloud SQL, OCI DB, SQL' },
      kubernetes: { label: 'Kubernetes', subtitle: 'EKS, AKS, GKE, OKE clusters' },
      network: { label: 'Network', subtitle: 'VPC, VCN, LB, subnets' }
    };

    const categoryCounts = new Map<ResourceCategory, number>(categoryOrder.map((key) => [key, 0]));
    const idleCounts = new Map<ResourceCategory, number>(categoryOrder.map((key) => [key, 0]));
    const exposureCounts = new Map<ResourceCategory, number>(categoryOrder.map((key) => [key, 0]));
    const providerCounts = new Map<string, number>();
    const idleGroups = new Map<string, DashboardIdleResourceItem[]>();
    const exposureItems: DashboardPublicExposureItem[] = [];

    for (const resource of resources) {
      providerCounts.set(resource.cloud_provider, (providerCounts.get(resource.cloud_provider) ?? 0) + 1);
      const category = this.classifyResource(resource);
      if (category) {
        categoryCounts.set(category, (categoryCounts.get(category) ?? 0) + 1);
      }
      if (this.isIdleResource(resource)) {
        if (category) {
          idleCounts.set(category, (idleCounts.get(category) ?? 0) + 1);
        }
        const entry: DashboardIdleResourceItem = {
          resource_id: resource.resource_id,
          resource_name: resource.resource_name,
          resource_type: resource.resource_type,
          service_name: resource.service_name,
          provider: resource.cloud_provider as 'AWS' | 'AZURE' | 'GCP' | 'OCI',
          account_name: resource.account_name,
          region_code: resource.region_code ?? 'Unknown',
          lifecycle_state: resource.lifecycle_state
        };
        const current = idleGroups.get(resource.resource_type) ?? [];
        current.push(entry);
        idleGroups.set(resource.resource_type, current);
      }
      if (this.isPublicResource(resource)) {
        if (category) {
          exposureCounts.set(category, (exposureCounts.get(category) ?? 0) + 1);
        }
        exposureItems.push({
          resource_id: resource.resource_id,
          resource_name: resource.resource_name,
          resource_type: resource.resource_type,
          provider: resource.cloud_provider as 'AWS' | 'AZURE' | 'GCP' | 'OCI',
          account_name: resource.account_name,
          region_code: resource.region_code ?? 'Unknown',
          lifecycle_state: resource.lifecycle_state,
          exposure_reason: resource.network_exposure_level ?? resource.canonical_exposure_category ?? 'Public exposure',
          severity: 'high'
        });
      }
    }

    return {
      category_cards: categoryOrder.map((key) => ({
        key,
        label: categoryLabels[key].label,
        count: categoryCounts.get(key) ?? 0,
        subtitle: categoryLabels[key].subtitle
      })),
      provider_inventory: this.providerOrder.map((cloud_provider) => ({
        cloud_provider,
        resource_count: providerCounts.get(cloud_provider) ?? 0
      })) as DashboardInventoryAnalytics['provider_inventory'],
      idle_resources: {
        total_count: Array.from(idleCounts.values()).reduce((sum, value) => sum + value, 0),
        by_category: categoryOrder.map((key) => ({
          key,
          label: categoryLabels[key].label.replace(' Instances', ''),
          count: idleCounts.get(key) ?? 0,
          subtitle: categoryLabels[key].subtitle
        })),
        groups: Array.from(idleGroups.entries()).map(([resource_type, items]) => ({
          resource_type,
          count: items.length,
          items
        }))
      },
      public_exposure: {
        total_count: exposureItems.length,
        by_category: categoryOrder.map((key) => ({
          key,
          label: categoryLabels[key].label.replace(' Instances', ''),
          count: exposureCounts.get(key) ?? 0
        })),
        items: exposureItems
      },
      linked_account_count: accounts.length
    };
  }

  private buildOperationsSummaryFromResources(
    accounts: DashboardDrilldownAccount[],
    resources: DashboardDrilldownResource[],
    dailyRows: DashboardDrilldownDailyCost[]
  ): DashboardOperationsSummary {
    const resourceIds = new Set(resources.map((resource) => resource.cloud_account_id));
    const costIds = new Set(dailyRows.map((row) => row.cloud_account_id));
    return {
      total_accounts: accounts.length,
      active_accounts: accounts.filter((account) => account.status === 'ACTIVE').length,
      accounts_with_errors: accounts.filter((account) => account.status === 'ERROR').length,
      stale_accounts: accounts.filter((account) => !resourceIds.has(account.cloud_account_id)).length,
      accounts_without_resources: accounts.filter((account) => !resourceIds.has(account.cloud_account_id)).length,
      accounts_without_cost_data: accounts.filter((account) => !costIds.has(account.cloud_account_id)).length
    };
  }

  private buildGovernanceSummaryFromResources(resources: DashboardDrilldownResource[]): DashboardGovernanceSummary {
    const computeResources = resources.filter((resource) => this.isComputeResource(resource));
    return {
      idle_resource_count: resources.filter((resource) => this.isIdleResource(resource)).length,
      public_exposure_count: resources.filter((resource) => this.isPublicResource(resource)).length,
      untagged_resource_count: resources.filter((resource) => this.isUntaggedResource(resource)).length,
      running_compute_count: computeResources.filter((resource) => resource.lifecycle_state.toUpperCase() === 'RUNNING').length,
      stopped_compute_count: computeResources.filter((resource) => this.isStoppedResource(resource)).length
    };
  }

  private buildFilteredExecutiveInsights(
    currentMonthRows: DashboardDrilldownMonthlyCost[],
    serviceRows: DashboardDrilldownServiceCost[],
    filteredAccountIds: Set<number>
  ): DashboardExecutiveInsights {
    const base = this.rawDashboard?.executive_insights;
    if (!base) {
      return this.executiveInsights;
    }

    const topAccounts = this.aggregateProviderAccountTotals(currentMonthRows);
    const topServices = this.aggregateTopServices(serviceRows);

    return {
      budget_vs_actual: {
        ...base.budget_vs_actual,
        actual_cost: this.totalCostRows.reduce((sum, row) => sum + row.total_cost, 0),
      },
      top_costly_accounts: topAccounts,
      top_costly_services: topServices,
      anomaly_alerts: base.anomaly_alerts.filter((item) =>
        item.cloud_account_id === null || filteredAccountIds.has(item.cloud_account_id)
      ),
      savings_pipeline: {
        ...base.savings_pipeline,
        top_recommendations: base.savings_pipeline.top_recommendations.filter((item) =>
          filteredAccountIds.has(item.cloud_account_id)
        ),
        open_count: base.savings_pipeline.top_recommendations.filter((item) => filteredAccountIds.has(item.cloud_account_id) && item.status === 'OPEN').length,
        accepted_count: base.savings_pipeline.top_recommendations.filter((item) => filteredAccountIds.has(item.cloud_account_id) && item.status === 'ACCEPTED').length,
        implemented_count: base.savings_pipeline.top_recommendations.filter((item) => filteredAccountIds.has(item.cloud_account_id) && item.status === 'IMPLEMENTED').length,
        dismissed_count: base.savings_pipeline.top_recommendations.filter((item) => filteredAccountIds.has(item.cloud_account_id) && item.status === 'DISMISSED').length,
        estimated_monthly_savings: base.savings_pipeline.top_recommendations
          .filter((item) => filteredAccountIds.has(item.cloud_account_id) && item.status === 'OPEN')
          .reduce((sum, item) => sum + item.estimated_monthly_savings, 0)
      }
    };
  }

  private buildFilteredOperationsInsights(filteredAccountIds: Set<number>): DashboardOperationsInsights {
    const base = this.rawDashboard?.operations_insights;
    if (!base) {
      return this.operationsInsights;
    }
    return {
      orphaned_resources: base.orphaned_resources.filter((item) => this.filteredResources.some((resource) => resource.resource_id === item.resource_id)),
      expiring_credentials: base.expiring_credentials.filter((item) => filteredAccountIds.has(item.cloud_account_id)),
      failed_discoveries: base.failed_discoveries.filter((item) => filteredAccountIds.has(item.cloud_account_id)),
      stale_accounts: this.accountHealthRows.filter((item) => filteredAccountIds.has(item.cloud_account_id))
    };
  }

  private buildFilteredGovernanceInsights(
    resources: DashboardDrilldownResource[],
    filteredAccountIds: Set<number>
  ): DashboardGovernanceInsights {
    const base = this.rawDashboard?.governance_insights;
    if (!base) {
      return this.governanceInsights;
    }
    const resourceIds = new Set(resources.map((resource) => resource.resource_id));
    return {
      publicly_exposed_assets: base.publicly_exposed_assets.filter((item) => resourceIds.has(item.resource_id)),
      untagged_resources: base.untagged_resources.filter((item) => resourceIds.has(item.resource_id)),
      noncompliant_regions: base.noncompliant_regions.filter((item) => resourceIds.has(item.resource_id)),
      resources_without_owner_cost_center: base.resources_without_owner_cost_center.filter((item) => resourceIds.has(item.resource_id)),
      risky_identity_patterns: base.risky_identity_patterns.filter((item) => filteredAccountIds.has(item.cloud_account_id)),
      tag_governance: base.tag_governance
    };
  }

  private buildFilteredOptimizationInsights(
    resources: DashboardDrilldownResource[],
    filteredAccountIds: Set<number>
  ): DashboardOptimizationInsights {
    const base = this.rawDashboard?.optimization_insights;
    if (!base) {
      return this.optimizationInsights;
    }
    const resourceIds = new Set(resources.map((resource) => resource.resource_id));
    return {
      idle_resource_scoring: {
        ...base.idle_resource_scoring,
        resources: base.idle_resource_scoring.resources.filter((item) => resourceIds.has(item.resource_id)),
        high_risk_count: base.idle_resource_scoring.resources.filter((item) => resourceIds.has(item.resource_id) && item.severity.toUpperCase() === 'HIGH').length,
        medium_risk_count: base.idle_resource_scoring.resources.filter((item) => resourceIds.has(item.resource_id) && item.severity.toUpperCase() !== 'HIGH').length,
        total_estimated_monthly_savings: base.idle_resource_scoring.resources
          .filter((item) => resourceIds.has(item.resource_id))
          .reduce((sum, item) => sum + item.estimated_monthly_savings, 0)
      },
      cost_anomalies: {
        ...base.cost_anomalies,
        items: base.cost_anomalies.items.filter((item) => {
          if (!item.account_name) {
            return true;
          }
          return this.filteredDrilldownAccounts.some((account) => account.account_name === item.account_name);
        }),
        total_count: base.cost_anomalies.items.filter((item) => {
          if (!item.account_name) {
            return true;
          }
          return this.filteredDrilldownAccounts.some((account) => account.account_name === item.account_name);
        }).length,
        high_severity_count: base.cost_anomalies.items.filter((item) =>
          item.severity.toUpperCase() === 'HIGH' && (
            !item.account_name ||
            this.filteredDrilldownAccounts.some((account) => account.account_name === item.account_name)
          )
        ).length
      },
      rightsizing_recommendations: {
        ...base.rightsizing_recommendations,
        items: base.rightsizing_recommendations.items.filter((item) => resourceIds.has(item.resource_id)),
        total_count: base.rightsizing_recommendations.items.filter((item) => resourceIds.has(item.resource_id)).length,
        estimated_monthly_savings: base.rightsizing_recommendations.items
          .filter((item) => resourceIds.has(item.resource_id))
          .reduce((sum, item) => sum + item.estimated_monthly_savings, 0)
      },
      commitment_planning: {
        ...base.commitment_planning,
        items: base.commitment_planning.items.filter((item) =>
          this.filteredDrilldownAccounts.some((account) => account.account_name === item.account_name)
        ),
        candidate_count: base.commitment_planning.items.filter((item) =>
          this.filteredDrilldownAccounts.some((account) => account.account_name === item.account_name)
        ).length,
        estimated_monthly_savings: base.commitment_planning.items
          .filter((item) => this.filteredDrilldownAccounts.some((account) => account.account_name === item.account_name))
          .reduce((sum, item) => sum + item.estimated_monthly_savings, 0)
      }
    };
  }

  private aggregateProviderAccountTotals(rows: DashboardDrilldownMonthlyCost[]): DashboardExecutiveInsights['top_costly_accounts'] {
    const latestRows = rows.filter((row) => row.month_start === this.selectedMonthStart);
    return latestRows
      .sort((left, right) => right.total_cost - left.total_cost)
      .slice(0, 10)
      .map((row) => ({
        cloud_account_id: row.cloud_account_id,
        cloud_provider: row.cloud_provider,
        account_name: row.account_name,
        currency_code: row.currency_code,
        total_cost: row.total_cost
      }));
  }

  private aggregateTopServices(rows: DashboardDrilldownServiceCost[]): DashboardExecutiveInsights['top_costly_services'] {
    const totals = new Map<string, { currency_code: string; total_cost: number; canonical_service_category: string | null }>();
    for (const row of rows) {
      const existing = totals.get(row.service_name);
      if (existing) {
        existing.total_cost += row.total_cost;
      } else {
        totals.set(row.service_name, {
          currency_code: row.currency_code,
          total_cost: row.total_cost,
          canonical_service_category: row.canonical_service_category
        });
      }
    }
    return Array.from(totals.entries())
      .map(([service_label, value]) => ({ service_label, ...value }))
      .sort((left, right) => right.total_cost - left.total_cost)
      .slice(0, 10);
  }

  private ensureValidDrilldown(filteredResources: DashboardDrilldownResource[]): void {
    if (this.selectedProviderDrilldown && !filteredResources.some((resource) => resource.cloud_provider === this.selectedProviderDrilldown)) {
      this.selectedProviderDrilldown = null;
    }
    if (this.selectedAccountDrilldown !== null && !filteredResources.some((resource) => resource.cloud_account_id === this.selectedAccountDrilldown)) {
      this.selectedAccountDrilldown = null;
    }
    const resourcesBeforeTypeFilter = filteredResources.filter((resource) => {
      if (this.selectedProviderDrilldown && resource.cloud_provider !== this.selectedProviderDrilldown) {
        return false;
      }
      if (this.selectedAccountDrilldown !== null && resource.cloud_account_id !== this.selectedAccountDrilldown) {
        return false;
      }
      return true;
    });
    if (
      this.selectedResourceTypeDrilldown !== null &&
      !resourcesBeforeTypeFilter.some((resource) => resource.resource_type === this.selectedResourceTypeDrilldown)
    ) {
      this.selectedResourceTypeDrilldown = null;
    }
    const resourcesAfterTypeFilter = resourcesBeforeTypeFilter.filter((resource) =>
      this.selectedResourceTypeDrilldown ? resource.resource_type === this.selectedResourceTypeDrilldown : true
    );
    if (
      this.selectedResourceDrilldown !== null &&
      !resourcesAfterTypeFilter.some((resource) => resource.resource_id === this.selectedResourceDrilldown)
    ) {
      this.selectedResourceDrilldown = null;
    }
  }

  private getActionCardResources(cardId: string): DashboardDrilldownResource[] {
    if (cardId === 'stopped-compute') {
      return this.filteredResources.filter((resource) => this.isComputeResource(resource) && this.isStoppedResource(resource));
    }
    if (cardId === 'publicly-exposed') {
      return this.filteredResources.filter((resource) => this.isPublicResource(resource));
    }
    if (cardId === 'idle-oci') {
      return this.filteredResources.filter((resource) =>
        this.isIdleResource(resource) && resource.cloud_provider === 'OCI'
      );
    }
    if (cardId === 'untagged') {
      return this.filteredResources.filter((resource) => this.isUntaggedResource(resource));
    }
    return this.filteredResources;
  }

  private isComputeResource(resource: DashboardDrilldownResource): boolean {
    return this.classifyResource(resource) === 'compute';
  }

  private isStoppedResource(resource: DashboardDrilldownResource): boolean {
    return ['STOPPED', 'DEALLOCATED', 'TERMINATED', 'STOPPING', 'SHUTDOWN'].includes(resource.lifecycle_state.toUpperCase());
  }

  private isIdleResource(resource: DashboardDrilldownResource): boolean {
    const lifecycleState = resource.lifecycle_state.toUpperCase();
    const category = this.classifyResource(resource);
    const metadata = this.loadResourceMetadata(resource);

    if (category === 'compute') {
      return ['STOPPED', 'DEALLOCATED', 'STOPPING', 'SHUTDOWN', 'INACTIVE'].includes(lifecycleState);
    }

    if (category === 'database') {
      return ['STOPPED', 'DEALLOCATED', 'STOPPING', 'SHUTDOWN', 'INACTIVE'].includes(lifecycleState);
    }

    if (category === 'storage') {
      return this.isUnattachedStorageResource(resource, metadata)
        || ['STOPPED', 'INACTIVE', 'DETACHED', 'UNATTACHED'].includes(lifecycleState);
    }

    if (category === 'network') {
      return this.isUnusedLoadBalancer(resource, metadata)
        || this.isUnattachedPublicIpResource(resource, metadata)
        || ['STOPPED', 'INACTIVE'].includes(lifecycleState);
    }

    if (category === 'kubernetes') {
      const nodeCount = this.extractNumericMetric(metadata, ['node_count', 'worker_count', 'agent_pool_count']);
      if (nodeCount === 0) {
        return true;
      }
      return ['STOPPED', 'INACTIVE'].includes(lifecycleState);
    }

    return ['STOPPED', 'DEALLOCATED', 'STOPPING', 'SHUTDOWN', 'INACTIVE', 'UNATTACHED', 'DETACHED']
      .includes(lifecycleState);
  }

  private loadResourceMetadata(resource: DashboardDrilldownResource): Record<string, unknown> {
    if (!resource.resource_metadata_json) {
      return {};
    }
    if (typeof resource.resource_metadata_json === 'object') {
      return resource.resource_metadata_json as Record<string, unknown>;
    }
    try {
      const parsed = JSON.parse(resource.resource_metadata_json);
      return parsed && typeof parsed === 'object' ? parsed as Record<string, unknown> : {};
    } catch {
      return {};
    }
  }

  private extractNumericMetric(metadata: unknown, aliases: string[]): number | null {
    const flattened = this.flattenMetadata(metadata);
    for (const [path, value] of flattened) {
      const normalizedPath = path.toLowerCase();
      if (!aliases.some((alias) => normalizedPath.includes(alias))) {
        continue;
      }
      const numericValue = this.coerceFloat(value);
      if (numericValue !== null) {
        return numericValue;
      }
    }
    return null;
  }

  private flattenMetadata(value: unknown, prefix = ''): Array<[string, unknown]> {
    if (Array.isArray(value)) {
      return value.flatMap((child, index) => this.flattenMetadata(child, `${prefix}[${index}]`));
    }
    if (value && typeof value === 'object') {
      return Object.entries(value).flatMap(([key, child]) =>
        this.flattenMetadata(child, prefix ? `${prefix}.${key}` : key)
      );
    }
    return [[prefix, value]];
  }

  private coerceFloat(value: unknown): number | null {
    if (value === null || value === undefined || typeof value === 'boolean') {
      return null;
    }
    if (typeof value === 'number') {
      return Number.isFinite(value) ? value : null;
    }
    const text = String(value).trim().replace('%', '').replaceAll(',', '');
    if (!text) {
      return null;
    }
    const parsed = Number(text);
    return Number.isFinite(parsed) ? parsed : null;
  }

  private isUnattachedStorageResource(
    resource: DashboardDrilldownResource,
    metadata: Record<string, unknown>
  ): boolean {
    if (this.classifyResource(resource) !== 'storage') {
      return false;
    }
    const haystack = [
      resource.resource_type,
      resource.service_name,
      resource.resource_name,
      resource.resource_identifier,
      JSON.stringify(metadata)
    ].join(' ').toLowerCase();
    const attachmentState = String(
      metadata['attachment_state'] ?? metadata['attached_state'] ?? ''
    ).trim().toLowerCase();
    const lifecycleState = resource.lifecycle_state.toUpperCase();

    return attachmentState === 'unattached'
      || attachmentState === 'detached'
      || attachmentState === 'available'
      || lifecycleState === 'UNATTACHED'
      || lifecycleState === 'DETACHED'
      || ((haystack.includes('disk') || haystack.includes('volume') || haystack.includes('block storage') || haystack.includes('ebs'))
        && ['INACTIVE', 'DETACHED'].includes(lifecycleState));
  }

  private isUnusedLoadBalancer(
    resource: DashboardDrilldownResource,
    metadata: Record<string, unknown>
  ): boolean {
    const haystack = [resource.resource_type, resource.service_name, resource.resource_name].join(' ').toLowerCase();
    if (!(haystack.includes('load balancer') || haystack.includes('loadbalancer') || haystack.includes('application gateway') || haystack.includes(' lb'))) {
      return false;
    }
    const backendTargetCount = this.extractNumericMetric(metadata, ['backend_count', 'backend_target_count', 'target_count']);
    const listenerCount = this.extractNumericMetric(metadata, ['listener_count', 'listeners']);
    const lifecycleState = resource.lifecycle_state.toUpperCase();
    if (backendTargetCount === 0 || listenerCount === 0) {
      return true;
    }
    return ['INACTIVE', 'STOPPED'].includes(lifecycleState);
  }

  private isUnattachedPublicIpResource(
    resource: DashboardDrilldownResource,
    metadata: Record<string, unknown>
  ): boolean {
    const haystack = [
      resource.resource_type,
      resource.service_name,
      resource.resource_name,
      resource.resource_identifier,
      JSON.stringify(metadata)
    ].join(' ').toLowerCase();
    if (!(haystack.includes('public ip') || haystack.includes('elastic ip') || haystack.includes('reserved ip') || haystack.includes('floating ip'))) {
      return false;
    }
    if (this.isServiceAttachedPublicIp(haystack)) {
      return false;
    }
    const associationState = String(
      metadata['association_state'] ?? metadata['attachment_state'] ?? metadata['attached_state'] ?? ''
    ).trim().toLowerCase();
    const lifecycleState = resource.lifecycle_state.toUpperCase();
    return ['unattached', 'detached', 'disassociated', 'available'].includes(associationState)
      || ['UNATTACHED', 'DETACHED', 'INACTIVE'].includes(lifecycleState)
      || !resource.private_ip_address;
  }

  private isServiceAttachedPublicIp(haystack: string): boolean {
    return [
      'ip for nat gateway',
      'ip for internet gateway',
      'ip for load balancer',
      'ip for bastion',
      'ip for api gateway',
      'ip for service gateway',
      'ip for drg'
    ].some((marker) => haystack.includes(marker));
  }

  private isPublicResource(resource: DashboardDrilldownResource): boolean {
    const markers = [
      resource.public_ip_address,
      resource.network_exposure_level,
      resource.load_balancer_visibility,
      resource.bucket_public_access,
      resource.db_endpoint_exposure,
      resource.canonical_exposure_category
    ]
      .filter((value): value is string => Boolean(value))
      .join(' ')
      .toUpperCase();
    return markers.includes('PUBLIC') || markers.includes('INTERNET') || markers.includes('EXTERNAL');
  }

  private isUntaggedResource(resource: DashboardDrilldownResource): boolean {
    return !resource.owner_tag || !resource.environment_tag || !resource.application_tag;
  }

  private classifyResource(resource: DashboardDrilldownResource): ResourceCategory | null {
    const hints = `${resource.canonical_resource_category ?? ''} ${resource.resource_type} ${resource.service_name}`.toLowerCase();
    if (hints.includes('compute') || hints.includes('instance') || hints.includes('vm') || hints.includes('ec2')) {
      return 'compute';
    }
    if (hints.includes('bucket') || hints.includes('storage') || hints.includes('disk') || hints.includes('volume') || hints.includes('blob')) {
      return 'storage';
    }
    if (hints.includes('database') || hints.includes('db') || hints.includes('mysql') || hints.includes('postgres') || hints.includes('sql')) {
      return 'database';
    }
    if (hints.includes('kubernetes') || hints.includes('cluster') || hints.includes('eks') || hints.includes('aks') || hints.includes('gke') || hints.includes('oke')) {
      return 'kubernetes';
    }
    if (
      hints.includes('network') ||
      hints.includes('vpc') ||
      hints.includes('vcn') ||
      hints.includes('load balancer') ||
      hints.includes('subnet') ||
      hints.includes('bastion') ||
      hints.includes('public ip') ||
      hints.includes('api gateway') ||
      hints.includes('internet gateway') ||
      hints.includes('nat gateway')
    ) {
      return 'network';
    }
    return null;
  }

  private downloadCsv(filename: string, rows: Array<Record<string, string | number>>): void {
    if (rows.length === 0) {
      this.productMessage = 'No rows available to export.';
      return;
    }
    const headers = Object.keys(rows[0]);
    const lines = [
      headers.join(','),
      ...rows.map((row) => headers.map((header) => `"${String(row[header] ?? '').replace(/"/g, '""')}"`).join(','))
    ];
    this.downloadBlob(filename, lines.join('\n'), 'text/csv;charset=utf-8');
  }

  private downloadBlob(filename: string, content: string, type: string): void {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  private buildHtmlTableDocument(resources: DashboardDrilldownResource[]): string {
    const rows = resources.map((resource) => `
      <tr>
        <td>${this.escapeHtml(resource.cloud_provider)}</td>
        <td>${this.escapeHtml(resource.account_name)}</td>
        <td>${this.escapeHtml(resource.region_code ?? '')}</td>
        <td>${this.escapeHtml(resource.resource_name)}</td>
        <td>${this.escapeHtml(resource.resource_type)}</td>
        <td>${this.escapeHtml(resource.lifecycle_state)}</td>
        <td>${this.escapeHtml(resource.owner_tag ?? '')}</td>
        <td>${this.escapeHtml(resource.environment_tag ?? '')}</td>
        <td>${this.escapeHtml(resource.application_tag ?? '')}</td>
      </tr>
    `).join('');
    return `
      <html><body>
        <table border="1">
          <tr><th>Provider</th><th>Account</th><th>Region</th><th>Resource</th><th>Type</th><th>Lifecycle</th><th>Owner</th><th>Environment</th><th>Application</th></tr>
          ${rows}
        </table>
      </body></html>
    `;
  }

  private buildPrintableSummaryDocument(): string {
    return `
      <html>
        <head><title>Dashboard Summary</title></head>
        <body>
          <h1>Dashboard Summary</h1>
          <p>Total cost: ${this.totalCostDisplay}</p>
          <p>Filtered accounts: ${this.filteredDrilldownAccounts.length}</p>
          <p>Filtered resources: ${this.filteredResources.length}</p>
          <p>Public exposure: ${this.governanceSummary.public_exposure_count}</p>
          <p>Idle resources: ${this.governanceSummary.idle_resource_count}</p>
          <p>Saved view: ${this.savedViews.find((item) => item.id === this.currentSavedViewId)?.label ?? 'All Assets'}</p>
        </body>
      </html>
    `;
  }

  private readSavedView(): string {
    return globalThis.localStorage?.getItem(this.savedViewStorageKey) ?? 'all';
  }

  private writeSavedView(viewId: string): void {
    globalThis.localStorage?.setItem(this.savedViewStorageKey, viewId);
  }

  private escapeHtml(value: string): string {
    return value
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  private scrollToActionResults(): void {
    globalThis.setTimeout(() => {
      const actionResultsSection = globalThis.document?.getElementById('dashboard-action-results');
      actionResultsSection?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 0);
  }

  private runRecommendationAction(recommendationId: number, action: 'approve' | 'dismiss'): void {
    this.recommendationActionId = recommendationId;
    this.dashboardErrorMessage = '';

    const request$ = action === 'approve'
      ? this.dashboardService.approveRecommendation(recommendationId)
      : this.dashboardService.dismissRecommendation(recommendationId);

    request$.pipe(
      finalize(() => {
        this.recommendationActionId = null;
      })
    ).subscribe({
      next: () => {
        this.loadOverview();
      },
      error: (error: HttpErrorResponse) => {
        this.dashboardErrorMessage = this.resolveErrorMessage(
          error,
          'Unable to update recommendation status right now.'
        );
      }
    });
  }

  formatCurrency(value: number, currencyCode: string): string {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currencyCode,
      maximumFractionDigits: 2,
    }).format(value);
  }

  getFreshnessLabel(status: string): string {
    switch (status) {
      case 'HEALTHY':
        return 'Healthy';
      case 'ERROR':
        return 'Error';
      case 'STALE':
        return 'Stale';
      case 'NO_DISCOVERY':
        return 'No discovery';
      case 'COST_PENDING':
        return 'Cost pending';
      default:
        return status;
    }
  }

  getFreshnessClass(status: string): string {
    switch (status) {
      case 'HEALTHY':
        return 'health-good';
      case 'ERROR':
        return 'health-bad';
      case 'STALE':
      case 'NO_DISCOVERY':
      case 'COST_PENDING':
        return 'health-warn';
      default:
        return 'health-neutral';
    }
  }

  formatTimestamp(value: string | null): string {
    if (!value) {
      return 'Not available';
    }

    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) {
      return value;
    }

    return parsed.toLocaleString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit'
    });
  }

  private resolveErrorMessage(error: HttpErrorResponse, fallback: string): string {
    if (typeof error.error?.detail === 'string' && error.error.detail.trim()) {
      return error.error.detail;
    }

    if (typeof error.message === 'string' && error.message.trim()) {
      return error.message;
    }

    return fallback;
  }

  private parseCurrency(value: string): number {
    return Number(value.replace(/[^0-9.-]+/g, '')) || 0;
  }

  private getAccountLabel(cloudAccountId: number | null): string {
    if (cloudAccountId === null) {
      return 'All Accounts';
    }

    const selectedAccount = this.cloudAccounts.find((account) => account.cloud_account_id === cloudAccountId);
    if (!selectedAccount) {
      return 'Selected Account';
    }

    return `${selectedAccount.account_name} (${selectedAccount.cloud_provider})`;
  }

  private formatMonthLabel(monthStart: string): string {
    const parsed = this.parseIsoDate(monthStart);
    return parsed.toLocaleDateString('en-US', { month: 'short', year: '2-digit' });
  }

  private formatDateLabel(value: string): string {
    const parsed = this.parseIsoDate(value);
    return parsed.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  }

  private formatLongDateLabel(value: string): string {
    const parsed = this.parseIsoDate(value);
    return parsed.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  }

  private parseIsoDate(value: string): Date {
    return new Date(`${value}T00:00:00`);
  }

  private toIsoDate(value: Date): string {
    const year = value.getFullYear();
    const month = `${value.getMonth() + 1}`.padStart(2, '0');
    const day = `${value.getDate()}`.padStart(2, '0');
    return `${year}-${month}-${day}`;
  }

  getSeverityClass(value: string): string {
    return value.toUpperCase() === 'HIGH' || value.toUpperCase() === 'CRITICAL'
      ? 'severity-high'
      : 'severity-medium';
  }

  private mapIdleResourceItem(item: DashboardIdleResourceItem): IdleResourceDetailItem {
    return {
      resourceId: item.resource_id,
      resourceName: item.resource_name,
      resourceType: item.resource_type,
      serviceName: item.service_name,
      provider: item.provider,
      accountName: item.account_name,
      regionCode: item.region_code,
      lifecycleState: item.lifecycle_state,
    };
  }

  private mapPublicExposureItem(item: DashboardPublicExposureItem): PublicExposureResourceItem {
    return {
      resourceId: item.resource_id,
      resourceName: item.resource_name,
      resourceType: item.resource_type,
      provider: item.provider,
      accountName: item.account_name,
      regionCode: item.region_code,
      lifecycleState: item.lifecycle_state,
      exposureReason: item.exposure_reason,
      severity: item.severity === 'high' ? 'high' : 'medium',
    };
  }
}
