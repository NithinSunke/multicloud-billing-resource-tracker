# Phase 9: Productivity, Operations, and Governance Roadmap

## Objective
Upgrade the Multi-Cloud Cost & Resource Tracker from a reporting dashboard into an operational decision platform for cloud engineering, governance, and cost optimization teams.

## Delivered In This Upgrade
- Added a **Phase 9 Operations Center** to the dashboard UI.
- Added backend dashboard metrics for:
  - account health
  - stale account detection
  - accounts without discovered inventory
  - accounts without cost data
  - governance summary
  - idle resource count
  - public exposure count
  - untagged resource count
- Added account-level freshness states:
  - `HEALTHY`
  - `ERROR`
  - `STALE`
  - `NO_DISCOVERY`
  - `COST_PENDING`

## Recommended Phase 9 Workstreams

### 1. Operations Control Plane
Purpose: make discovery and billing refresh reliable and observable.

Recommended additions:
- `MCT_DISCOVERY_RUNS` table
- `MCT_COST_SYNC_RUNS` table
- run status values: `QUEUED`, `RUNNING`, `SUCCESS`, `PARTIAL_SUCCESS`, `FAILED`
- API endpoints to:
  - start discovery asynchronously
  - poll run status
  - list recent runs
  - fetch run logs

Expected outcome:
- no more long blocking frontend requests
- visibility into failures by provider, region, and account

### 2. Resource Metadata Enrichment
Purpose: improve accuracy of idle, exposure, and optimization analysis.

Recommended metadata to persist:
- public/private IP
- subnet / VPC / VCN association
- security group / NSG / security list summary
- load balancer visibility
- bucket public-access flags
- DB public endpoint flags
- owner / application / environment / cost-center tags

Expected outcome:
- replace heuristic governance signals with evidence-based findings

### 3. Governance Engine
Purpose: surface policy and hygiene issues early.

Recommended checks:
- publicly exposed assets
- untagged assets
- resources without owner
- resources outside approved regions
- inactive but billable resources
- long-running stopped compute

Expected outcome:
- actionable compliance and hygiene backlog

### 4. Optimization Engine
Purpose: convert inventory and cost data into savings actions.

Recommended outputs:
- idle cleanup candidates
- rightsizing candidates
- old unattached resources
- high-cost services by account
- account savings estimate
- recommendations with priority and owner fields

Expected outcome:
- measurable savings pipeline instead of passive reporting

### 5. Oracle Performance Layer
Purpose: keep dashboard response times stable as data volume grows.

Recommended Oracle enhancements:
- materialized views for dashboard rollups
- monthly partitioning for `MCT_COST_DATA`
- packaged PL/SQL for:
  - dashboard aggregation
  - recommendation generation
  - data retention
- scheduler jobs for:
  - nightly discovery
  - daily billing sync
  - cleanup

Expected outcome:
- faster dashboard and cleaner operational boundaries

### 6. Frontend Productivity Layer
Purpose: help teams move from insight to action faster.

Recommended UI upgrades:
- saved filters and views
- provider / account / region / owner filters
- export to CSV and Excel
- drill-down from KPI to provider to account to resource
- recommendation review workflow
- run-status and activity timeline panel

Expected outcome:
- less manual investigation and faster remediation

## Suggested Delivery Order
1. Discovery and cost sync run tracking
2. Metadata enrichment for exposure and idle analysis
3. Governance findings APIs
4. Optimization recommendations with savings estimates
5. Materialized dashboard rollups in Oracle
6. Saved views, exports, and workflow UX

## Validation Approach
- API validation:
  - dashboard contract includes operations and governance metrics
  - account health rows return expected freshness states
- DB validation:
  - aggregated counts match raw resource and cost data
- UI validation:
  - Operations Center loads cleanly
  - stale and unhealthy accounts are visible without drill-down
  - governance counters align with inventory findings
