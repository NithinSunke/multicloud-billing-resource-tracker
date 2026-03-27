# Multi-Cloud Cost & Resource Tracker

## Installation, Production Deployment, Architecture, Operations, and Support Guide

## 1. Purpose

This guide documents how to install, validate, deploy, operate, and support the current Multi-Cloud Cost & Resource Tracker codebase in this repository.

It is based on the implementation that exists today in:

- `/backend`
- `/frontend`
- `/database`
- `/scripts`

This guide is intended for:

- platform engineers
- DevOps / SRE teams
- Oracle DBAs
- cloud operations teams
- application support teams

## 2. Platform Summary

The application is a multi-cloud operations and FinOps platform with these major functions:

- user registration and JWT login
- cloud account onboarding with encrypted credential storage
- resource discovery across AWS, Azure, GCP, and OCI
- cost ingestion and normalization
- dashboard analytics for spend, trends, inventory, idle resources, and exposure
- Oracle-backed operational history, recommendations, anomaly, and audit data

### Technology Stack

- Frontend: Angular 17 standalone application with Angular Material and Chart.js
- Backend: Python FastAPI async API
- Database: Oracle with PL/SQL packages, views, materialized views, scheduler jobs, and partitioned history objects
- Cache: Redis, currently used primarily for exchange-rate caching
- Auth: JWT with bcrypt password hashing

### Default Runtime Ports

- Frontend dev server: `4300`
- Backend API: `8001`
- Redis: `6379`
- Oracle listener: commonly `1521`

## 3. Current Architecture

### Logical Architecture

```text
Browser
  -> Angular UI
     -> /api/v1/*
        -> FastAPI backend
           -> Oracle database
           -> Redis cache
           -> Cloud provider APIs
              - AWS
              - Azure
              - GCP
              - OCI
```

### Current Backend Modules

- `app/api/v1/endpoints/auth.py`
- `app/api/v1/endpoints/cloud_accounts.py`
- `app/api/v1/endpoints/resources.py`
- `app/api/v1/endpoints/costs.py`
- `app/api/v1/endpoints/dashboard.py`
- `app/api/v1/endpoints/recommendations.py`
- `app/api/v1/endpoints/infrastructure.py`
- `app/api/v1/endpoints/health.py`

### Current Major Services

- `AuthService`: registration, login, current user lookup
- `CloudAccountService`: account CRUD, credential encryption, key rotation
- `ResourceService`: cloud discovery, normalization, Oracle persistence
- `CostService`: cost collection and Oracle persistence
- `DashboardService`: aggregation and display-oriented response building
- `AnalyticsService`: idle, public exposure, savings, anomaly, and operations analytics
- `JobService`: discovery job queue/status persistence and progress tracking
- `RecommendationService`: recommendation generation and synchronization
- `ExchangeRateService`: currency conversion using fallback rates, Redis cache, and HTTP provider lookup

### Oracle Role in the Platform

Oracle is the system of record for:

- users
- audit logs
- cloud accounts
- resources
- cost data
- alerts
- optimization recommendations
- discovery runs
- job requests
- resource tags and relationships
- inventory snapshots
- telemetry and anomaly events
- dashboard materialized views and scheduler jobs

### Redis Role in the Platform

Redis is not the primary data store.

It is currently used for:

- exchange-rate cache entries used by dashboard currency normalization

If Redis is unavailable, the application can still function for most features, but exchange-rate caching is lost and currency conversion may fall back to static values or produce warnings.

## 4. Important Implementation Notes

These points matter during production design and support:

### 4.1 Backend startup behavior

At FastAPI startup, the app calls `JobService().recover_orphaned_jobs()` and marks previously running discovery jobs as cancelled after a backend restart.

### 4.2 Discovery job execution model

Discovery execution currently uses:

- Oracle `MCT_JOB_REQUESTS` persistence for status
- in-process Python task tracking in `active_discovery_tasks`
- in-process memory fallback in `JobService` if job tables are unavailable

Because active discovery execution and cancellation still rely partly on process-local state, the safest production topology today is:

- one Uvicorn worker per backend deployment unit

Do not scale this backend with multiple Uvicorn workers on the same instance unless you first externalize background job execution and cancellation semantics. Otherwise you can see:

- duplicate discovery workers
- unreliable cancel behavior
- inconsistent in-memory job state across workers

### 4.3 Frontend API behavior

The frontend normally calls:

- `'/api/v1'`

In some auth flows it can retry directly against:

- `http(s)://<browser-host>:8001/api/v1`

This means production should ideally have:

- a correct reverse proxy for `/api`
- stable backend reachability

If you keep backend port `8001` private behind a reverse proxy, the application still works as long as the reverse proxy path is healthy.

### 4.4 Credential encryption

Cloud provider credentials are encrypted by the backend using a Fernet key derived from:

- `CREDENTIAL_ENCRYPTION_KEY`, or if blank
- `JWT_SECRET_KEY`

In production you should always set a dedicated `CREDENTIAL_ENCRYPTION_KEY`.

### 4.5 Seed user warning

The database seed scripts mention a seed admin user, but the seed password hash is only a placeholder and must not be relied on for production.

Recommended approach:

- create the first admin user through the registration API after deployment
- or replace the seed hash with a bcrypt hash generated from the backend security utility before go-live

## 5. Installation Requirements

## 5.1 Infrastructure Requirements

Minimum recommended environment for a non-production lab:

- 2 vCPU
- 8 GB RAM
- 20 GB free disk
- network access to Oracle, Redis, and required cloud APIs

Recommended production baseline:

- separate application host or VM
- Oracle database on dedicated infrastructure
- Redis on dedicated or managed service
- reverse proxy or ingress layer
- TLS termination
- monitoring and log retention

## 5.2 Software Requirements

### Backend Host

- Linux server recommended
- Python `3.9+`
- `pip`
- virtual environment support: `python3 -m venv`

### Frontend Build Host

- Node.js `18+`
- npm

Recommended:

- Node.js 20 LTS

### Database

- Oracle database schema with permission to create and compile required objects

Recommended Oracle capabilities for the schema owner:

- `CREATE SESSION`
- `CREATE TABLE`
- `CREATE VIEW`
- `CREATE MATERIALIZED VIEW`
- `CREATE PROCEDURE`
- `CREATE JOB`
- `CREATE SEQUENCE`
- `CREATE TRIGGER`
- `CREATE TYPE` if your DBA standards require it for future growth
- quota on the application tablespace
- access to `DBMS_SCHEDULER`
- access to `DBMS_UTILITY`

### Cache

- Redis `6+`

### Network / Egress

The backend may need egress access to:

- AWS APIs
- Azure management APIs
- GCP APIs
- OCI APIs
- optional exchange-rate provider URL from `EXCHANGE_RATE_API_URL`

## 5.3 Python Dependencies

From `backend/requirements.txt`, the app currently depends on:

- FastAPI
- Uvicorn
- python-jose
- passlib and bcrypt
- pydantic and pydantic-settings
- oracledb
- redis
- httpx
- boto3
- azure-identity
- azure-mgmt-compute
- azure-mgmt-storage
- azure-mgmt-network
- google-cloud-compute
- google-cloud-storage
- oci
- SQLAlchemy

## 5.4 Frontend Dependencies

From `frontend/package.json`, the app currently depends on:

- Angular 17
- Angular Material
- Angular CDK
- Chart.js
- ng2-charts
- RxJS
- TypeScript

## 6. Pre-Installation Checklist

Complete these checks before installation.

### 6.1 Repository and Host Checks

```bash
cd /app/multicloud_bill_tracker
pwd
python3 --version
node --version
npm --version
```

Expected:

- Python is available
- Node/npm are available
- you are in the repository root

### 6.2 Backend Virtual Environment Readiness

```bash
cd /app/multicloud_bill_tracker/backend
python3 -m venv .venv
source .venv/bin/activate
python --version
pip --version
```

### 6.3 Oracle Reachability

Set the backend `.env` first, then run:

```bash
cd /app/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/app/multicloud_bill_tracker/backend
python scripts/test_oracle_connection.py
```

Expected:

- `DB connection successful`

### 6.4 Redis Reachability

```bash
cd /app/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/app/multicloud_bill_tracker/backend
python scripts/test_redis.py
```

Expected:

- `Redis ping test successful`

### 6.5 Oracle Object Validation

Run this in SQL*Plus as the application schema owner:

```sql
@/app/multicloud_bill_tracker/database/024_required_objects_validation.sql
```

If objects are missing, run:

```sql
@/app/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql
```

### 6.6 Cloud Credential Readiness

Before onboarding any cloud account, confirm you have the required access:

- AWS: access key and secret key, plus correct billing/discovery permissions
- Azure: subscription id, tenant id, app registration client id, client secret, and RBAC permissions
- GCP: project id and service account key material
- OCI: tenancy OCID, user OCID, fingerprint, and private key

### 6.7 Production Security Readiness

Before production deployment, prepare:

- a strong `JWT_SECRET_KEY`
- a strong dedicated `CREDENTIAL_ENCRYPTION_KEY`
- backup location for secrets
- TLS certificates
- Oracle backup plan
- log retention plan

## 7. Environment Configuration

Use `backend/.env.example` as the starting point.

### Recommended Production Variables

```env
APP_HOST=0.0.0.0
APP_PORT=8001

ORACLE_USER=<app_schema>
ORACLE_PASSWORD=<strong_password>
ORACLE_DSN=<host>:1521/<service_name>
ORACLE_POOL_MIN=1
ORACLE_POOL_MAX=10
ORACLE_POOL_INCREMENT=1

JWT_SECRET_KEY=<long-random-secret>
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60

CREDENTIAL_ENCRYPTION_KEY=<dedicated-long-random-secret>
CREDENTIAL_ENCRYPTION_KEY_ID=v1
CREDENTIAL_ENCRYPTION_PREVIOUS_KEYS={}

CORS_ORIGINS=["https://your-frontend.example.com"]
CORS_ORIGIN_REGEX=

REDIS_HOST=<redis-host>
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=<redis-password>

RESOURCE_DISCOVERY_TIMEOUT_SECONDS=300
OCI_REGION_DISCOVERY_TIMEOUT_SECONDS=600
COST_DISCOVERY_TIMEOUT_SECONDS=60

DASHBOARD_DISPLAY_CURRENCY_CODE=USD
CURRENCY_RATES_TO_USD={"USD":1.0,"EUR":1.08,"GBP":1.27}
EXCHANGE_RATE_API_URL=https://api.frankfurter.app/latest
EXCHANGE_RATE_CACHE_TTL_SECONDS=21600
EXCHANGE_RATE_TIMEOUT_SECONDS=2

CREDENTIAL_EXPIRY_WARNING_DAYS=30
COMPLIANCE_ALLOWED_REGIONS={"AWS":["us-east-1"],"OCI":["eu-frankfurt-1"]}
```

### Environment Variable Notes

- `CREDENTIAL_ENCRYPTION_KEY` should be set explicitly in production
- `CORS_ORIGIN_REGEX` should usually be blank or tightly controlled in production
- `COMPLIANCE_ALLOWED_REGIONS` is optional JSON used by governance logic
- `CURRENCY_RATES_TO_USD` provides fallback conversion values if live rate lookup or Redis is unavailable

## 8. Oracle Database Installation

## 8.1 Recommended New-Environment Path

For a clean or partially provisioned schema, use the rerunnable bootstrap script:

```sql
@/app/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql
```

This script:

- validates current objects
- applies schema and upgrade SQL
- compiles schema objects
- validates critical tables, packages, views, materialized views, indexes, constraints, columns, and scheduler jobs

## 8.2 Manual Oracle Script Order

If you need explicit manual execution, use the order documented in `database/README.md`:

1. `001_schema.sql`
2. `002_packages.sql`
3. `003_seed.sql`
4. `004_phase2_schema.sql`
5. `005_phase2_packages.sql`
6. `007_phase4_schema.sql`
7. `013_phase9_resource_metadata.sql`
8. `015_phase9_normalization.sql`
9. `016_phase9_cost_pkg.sql`
10. `018_phase9_analytics_views.sql`
11. `019_phase10_finops_telemetry.sql`
12. `020_phase10_discovery_history.sql`
13. `021_phase11_oracle_ops.sql`
14. `023_phase12_audit_security.sql`

## 8.3 Post-Install Oracle Validation

Run:

```sql
@/app/multicloud_bill_tracker/database/024_required_objects_validation.sql
```

Confirm:

- all required tables are present
- critical packages are `VALID`
- scheduler jobs exist
- materialized views exist
- no blocking compile errors remain

## 9. Local / Lab Installation

## 9.1 Backend Installation

```bash
cd /app/multicloud_bill_tracker/backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` with real values.

## 9.2 Frontend Installation

```bash
cd /app/multicloud_bill_tracker/frontend
npm install
```

## 9.3 Redis Startup

Example local container:

```bash
docker run -d --name mct-redis -p 6379:6379 redis:7-alpine
```

## 9.4 Backend Startup

```bash
cd /app/multicloud_bill_tracker
./scripts/backend.sh start
```

Or directly:

```bash
cd /app/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/app/multicloud_bill_tracker/backend
uvicorn app.main:app --host 0.0.0.0 --port 8001
```

## 9.5 Frontend Startup

```bash
cd /app/multicloud_bill_tracker
./scripts/frontend.sh start
```

Or directly:

```bash
cd /app/multicloud_bill_tracker/frontend
npm start -- --host 0.0.0.0 --port 4300
```

## 9.6 Local Validation

### API health

```bash
curl http://127.0.0.1:8001/api/v1/health
```

### FastAPI docs

Open:

- `http://127.0.0.1:8001/docs`

### Frontend

Open:

- `http://127.0.0.1:4300`

### Infrastructure probes

```bash
curl http://127.0.0.1:8001/api/v1/infrastructure/oracle-test
curl http://127.0.0.1:8001/api/v1/infrastructure/redis-test
```

## 10. Production Deployment Model

## 10.1 Recommended Topology

```text
Internet / Corporate Users
  -> NGINX / reverse proxy / ingress
     -> Angular static files
     -> /api/* proxied to FastAPI backend on 8001
        -> Oracle
        -> Redis
        -> Cloud APIs
```

## 10.2 Recommended Production Characteristics

- frontend served as static built files
- backend managed by `systemd`
- backend bound to internal interface or localhost
- reverse proxy terminates TLS
- Oracle and Redis reachable over controlled internal network
- application secrets stored outside source control
- backend runs as a dedicated service user

## 10.3 Current Production Constraint

Because discovery worker execution is still process-local, run:

- one backend worker per deployed backend instance

Recommended current command:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Not recommended right now:

- multiple Uvicorn workers
- multiple stateless backend replicas handling the same job queue without redesign

## 11. Production Deployment Steps

## 11.1 Prepare Service User and Directories

Example:

```bash
sudo useradd --system --create-home --shell /bin/bash mctapp
sudo mkdir -p /opt/multicloud_bill_tracker
sudo chown -R mctapp:mctapp /opt/multicloud_bill_tracker
```

Deploy repository contents under:

- `/opt/multicloud_bill_tracker`

## 11.2 Backend Build and Runtime Preparation

```bash
cd /opt/multicloud_bill_tracker/backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Update `backend/.env` with production values.

## 11.3 Frontend Production Build

```bash
cd /opt/multicloud_bill_tracker/frontend
npm install
npm run build
```

Build output:

- `frontend/dist/multicloud-bill-tracker-ui`

## 11.4 Backend Systemd Unit Example

Create `/etc/systemd/system/mct-backend.service`:

```ini
[Unit]
Description=Multi-Cloud Cost & Resource Tracker Backend
After=network.target

[Service]
Type=simple
User=mctapp
Group=mctapp
WorkingDirectory=/opt/multicloud_bill_tracker/backend
Environment=PYTHONPATH=/opt/multicloud_bill_tracker/backend
ExecStart=/opt/multicloud_bill_tracker/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable it:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now mct-backend
sudo systemctl status mct-backend
```

## 11.5 NGINX Example

Example `/etc/nginx/conf.d/mct.conf`:

```nginx
server {
    listen 443 ssl http2;
    server_name multicloud.example.com;

    ssl_certificate     /etc/pki/tls/certs/mct.crt;
    ssl_certificate_key /etc/pki/tls/private/mct.key;

    root /opt/multicloud_bill_tracker/frontend/dist/multicloud-bill-tracker-ui/browser;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8001/api/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## 11.6 Redis in Production

Recommended:

- managed Redis or dedicated Redis service
- authentication enabled
- firewall restricted to backend hosts

## 11.7 Oracle in Production

Recommended:

- dedicated app schema
- regular backups
- monitoring on tablespace, invalid objects, scheduler jobs, materialized view refresh status

## 12. Application Startup and Smoke Validation

After deployment:

### Backend health

```bash
curl https://multicloud.example.com/api/v1/health
```

### Oracle probe

```bash
curl https://multicloud.example.com/api/v1/infrastructure/oracle-test
```

### Redis probe

```bash
curl https://multicloud.example.com/api/v1/infrastructure/redis-test
```

### UI

Open:

- `https://multicloud.example.com`

### Login flow

1. register first user
2. login
3. load dashboard
4. open cloud accounts page
5. add a provider account
6. run discovery
7. run cost sync
8. confirm dashboard values populate

## 13. Core API Inventory

### Health and infrastructure

- `GET /api/v1/health`
- `GET /api/v1/infrastructure/oracle-test`
- `GET /api/v1/infrastructure/redis-test`

### Authentication

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`

### Cloud accounts

- `POST /api/v1/cloud-accounts`
- `GET /api/v1/cloud-accounts`
- `PUT /api/v1/cloud-accounts/{cloud_account_id}`
- `DELETE /api/v1/cloud-accounts/{cloud_account_id}`
- `POST /api/v1/cloud-accounts/rotate-encryption`

### Resource discovery and job control

- `POST /api/v1/cloud-accounts/{cloud_account_id}/discover`
- `POST /api/v1/job-requests/{job_request_id}/cancel`
- `GET /api/v1/job-requests/{job_request_id}`
- `GET /api/v1/resources`

### Cost ingestion

- `POST /api/v1/cloud-accounts/{cloud_account_id}/cost/discover`
- `GET /api/v1/cost-data`
- `GET /api/v1/cost-data/monthly-summary`

### Dashboard and recommendations

- `GET /api/v1/dashboard`
- `GET /api/v1/recommendations`
- `POST /api/v1/recommendations/{recommendation_id}/approve`
- `POST /api/v1/recommendations/{recommendation_id}/dismiss`

## 14. How the Application Works

## 14.1 Authentication Workflow

1. user registers or logs in through the Angular app
2. backend validates credentials against Oracle user data
3. backend returns JWT
4. frontend stores token in `localStorage`
5. authenticated requests send `Authorization: Bearer <token>`

## 14.2 Cloud Account Onboarding Workflow

1. user submits provider details in the Accounts page
2. backend encrypts credentials using the configured encryption key
3. encrypted payload is stored in `MCT_CLOUD_ACCOUNTS`
4. audit log records account creation/update/delete

## 14.3 Resource Discovery Workflow

1. user triggers discovery from the Accounts page
2. backend creates a discovery job request
3. background task fetches resources from the provider SDK
4. resources are normalized and stored in `MCT_RESOURCES`
5. tags, snapshots, and relationships are persisted
6. discovery status is exposed through job status endpoints
7. dashboard reads the refreshed resource inventory

## 14.4 Cost Sync Workflow

1. user triggers cost sync or scheduler job runs it
2. backend fetches provider billing data
3. rows are normalized into daily, service, and monthly categories
4. cost records are stored in `MCT_COST_DATA`
5. dashboard aggregates spend trends and provider totals

## 14.5 Dashboard Workflow

1. frontend calls `GET /api/v1/dashboard?month_start=YYYY-MM-01`
2. backend loads account, resource, cost, recommendation, and alert data
3. backend normalizes monetary values to display currency
4. analytics layer builds insights
5. frontend renders:
   - spend overview
   - trend charts
   - provider cost
   - inventory analytics
   - operations workspace content

## 15. Production Operations

## 15.1 Routine Daily Checks

- `GET /api/v1/health`
- backend service status
- Oracle connectivity
- Redis connectivity
- invalid Oracle objects
- scheduler job state
- discovery failures
- stale account count
- latest cost usage date per account

## 15.2 Log Locations

Repository helper scripts write to:

- `logs/backend.log`
- `logs/frontend.log`

If using `systemd` and NGINX in production, also check:

- `journalctl -u mct-backend`
- NGINX access and error logs

## 15.3 Database Operational Checks

Run:

```sql
@/app/multicloud_bill_tracker/database/024_required_objects_validation.sql
```

Check:

- invalid packages or views
- missing scheduler jobs
- missing materialized views
- missing critical columns/indexes/constraints

## 15.4 Key Rotation

For credential encryption rotation:

1. set new `CREDENTIAL_ENCRYPTION_KEY`
2. set new `CREDENTIAL_ENCRYPTION_KEY_ID`
3. move the previous key into `CREDENTIAL_ENCRYPTION_PREVIOUS_KEYS`
4. restart backend
5. call:
   - `POST /api/v1/cloud-accounts/rotate-encryption`

This rotates stored encrypted credentials to the new key id.

## 15.5 Backup Recommendations

Back up:

- Oracle schema and data
- backend `.env`
- JWT secret and credential encryption keys
- deployment manifests or systemd/nginx configuration

Redis cache backup is optional because it only stores recreatable cached data.

## 16. Support Runbook

## 16.1 Standard Triage Order

When the app is reported as unhealthy, check in this order:

1. backend process is running
2. `/api/v1/health`
3. Oracle connectivity
4. Redis connectivity
5. Oracle object validation
6. backend logs
7. frontend build or browser console issues
8. cloud provider credential validity

## 16.2 Common Issues and First Actions

### Login fails with 500 or 503

Check:

- Oracle connectivity
- auth-related tables/packages
- backend logs

Useful checks:

- `python backend/scripts/test_oracle_connection.py`
- `GET /api/v1/health`

### Dashboard shows zeros or stale values

Check:

- `MCT_COST_DATA` has current month rows
- latest `usage_date` for `DAILY` cost rows
- latest successful cost sync per account
- run `Sync Cost Data` from Accounts page or call cost discovery API

### Resource discovery fails

Check:

- job request status endpoint
- provider credentials
- provider API permissions
- backend logs
- Oracle constraints and object validity

### Redis test fails

Impact:

- exchange-rate caching is unavailable

Likely user-facing result:

- dashboard may fall back to configured currency conversion values

### Frontend loads but API calls fail

Check:

- NGINX `/api/` proxy
- backend service on `8001`
- CORS configuration
- browser developer tools

## 16.3 Useful Validation Commands

### Backend

```bash
cd /app/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/app/multicloud_bill_tracker/backend
python scripts/test_oracle_connection.py
python scripts/test_redis.py
python scripts/test_dashboard_api.py
```

### Frontend build

```bash
cd /app/multicloud_bill_tracker/frontend
npm run build
```

### Service scripts

```bash
cd /app/multicloud_bill_tracker
./scripts/backend.sh status
./scripts/frontend.sh status
```

## 17. Security Guidance

- never commit real `.env` files to source control
- use a dedicated `CREDENTIAL_ENCRYPTION_KEY`
- use a strong `JWT_SECRET_KEY`
- restrict Oracle schema privileges to the minimum needed
- restrict Redis network access
- terminate TLS at the reverse proxy
- keep cloud credentials scoped to least privilege
- rotate provider credentials on a schedule
- review audit logs regularly

## 18. Implementation Boundaries and Recommendations

The current codebase is deployable, but these are important operating boundaries:

- run a single backend worker today for safe discovery behavior
- treat Redis as an optimization layer, not a source of truth
- treat Oracle as the source of truth for platform state
- use the bootstrap SQL for consistent schema creation
- use static frontend build artifacts in production, not `ng serve`

Recommended future production hardening:

- move background jobs to an external worker or queue
- add multi-instance-safe job locking
- externalize secrets into a vault or secret manager
- add reverse-proxy health checks and monitoring dashboards
- add database migration/version tracking

## 19. Go-Live Checklist

- Oracle schema bootstrap completed
- required objects validated
- Redis reachable
- backend `.env` configured with production secrets
- backend running under `systemd`
- frontend built and served through NGINX
- TLS enabled
- first admin user created
- one test account onboarded
- one discovery run completed
- one cost sync completed
- dashboard populated
- backup plan documented
- support ownership assigned

