# Multi-Cloud Cost & Resource Tracker

<<<<<<< HEAD
Production-grade platform for multi-cloud cost and resource tracking, analytics, and governance.

## Overview

This repository contains a complete working prototype and deployment for:
- multi-cloud account onboarding (AWS, Azure, GCP, Oracle OCI)
- resource discovery and metadata persistence
- cost ingestion pipelines and normalization across providers
- analytics, dashboards, recommendations, and FinOps telemetry
- governance, RBAC, scheduler, and audit history

Supported:
- backend API server: Python FastAPI
- frontend UI: Angular 17+ (standalone module design)
- data store: Oracle (PL/SQL packages, tables, views, reports)
- orchestration: Docker Compose for local/dev and documented production topology

## Current status (up-to-date)

- All core phases (1..9) are implemented in code and validation scripts
- Backend tests in `backend/tests/` cover API, normalization, recommendation, dashboard
- Scripts in `backend/scripts/` support backfill, health checks, phase validation
- Database schema and validation scripts in `database/` from 001..024
- Deployment and runbooks in `docs/` and `deploy/` (Nginx config, production cutover, DB runbook)

## Repository structure

- `/backend`: FastAPI app + packages
  - `/app/api`: REST endpoints
  - `/app/core`: auth, config, dependency setup
  - `/app/db`: database connection and models
  - `/app/models` & `/app/schemas`: pydantic models and SQLAlchemy models
  - `/app/services`: business logic for cost, accounts, dashboard, recommendations
  - `/scripts`: integration and validation helpers
  - `/tests`: pytest suite
- `/frontend`: Angular app source and Dockerfile
- `/database`: SQL scripts for schema/packages/seed/validation phases
- `/docs`: detailed phase guides + installation/runbooks
- `/deploy`: Nginx and prod pipeline config

## Quick start (dev)

1. clone repo
2. install docker and docker-compose
3. run database and app services:

   ```bash
   docker compose up --build
   ```

4. backend API: `http://localhost:8000`
5. frontend UI: `http://localhost:4200`

## Backend local dev

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
pytest -q
```

## Frontend local dev

```bash
cd frontend
npm install
npm start
```

## Testing

- `pytest -q` from `backend` runs unit/integration tests
- `backend/scripts/*.py` are manual test runners for Oracle, Redis, and discovery

## Docs to read

- `docs/platform-install-deploy-support-guide.md`
- `docs/docker-deployment.md`
- `docs/customer-installation-manual.md`
- `docs/dba-runbook.md`
- `docs/production-cutover-checklist.md`
- phase documentation: `docs/phase-1.md` through `docs/phase-9-roadmap.md`

## Notes

- `database/025_bootstrap_required_objects.sql` is final bootstrap state for production installation
- Service account and secret management is expected via environment variables; check `backend/app/core/config.py`
- Monitoring and alerting config is not included by default; add per cloud provider and Kubernetes style deployment.

=======
Multi-cloud operations application for tracking cloud accounts, discovered resources, cost data, and dashboard insights across AWS, Azure, GCP, and OCI.

## Overview

The application currently provides:

- JWT-based user authentication
- cloud account onboarding and management
- encrypted storage and rotation of provider credentials
- direct resource discovery from AWS, Azure, GCP, and OCI
- direct cost discovery and monthly cost summaries
- dashboard analytics for spend, trends, inventory, account health, and governance signals
- recommendation review workflows
- Oracle-backed operational history and reporting data

## Current UI

- `Login`
- `Charts Dashboard`
- `Operations Workspace`
- `Cloud Accounts`

## Architecture

```mermaid
flowchart LR
    Browser[Browser]
    Angular[Angular Frontend]
    API[FastAPI Backend]
    Oracle[(Oracle Database)]
    Redis[(Redis)]
    AWS[AWS APIs]
    Azure[Azure APIs]
    GCP[GCP APIs]
    OCI[OCI APIs]

    Browser --> Angular
    Angular --> API
    API --> Oracle
    API --> Redis
    API --> AWS
    API --> Azure
    API --> GCP
    API --> OCI
```

For more detail, see [docs/architecture-diagram.md](docs/architecture-diagram.md).

## Technology Stack

- Frontend: Angular standalone application
- Backend: FastAPI
- Database: Oracle
- Cache / infrastructure service: Redis
- Authentication: JWT

## Repository Structure

```text
backend/     FastAPI application, services, schemas, and tests
frontend/    Angular application
database/    Oracle SQL, PL/SQL, validation, and bootstrap scripts
docs/        Installation, deployment, architecture, and runbook docs
scripts/     Local service start and stop helpers
```

## Main API Areas

- `/api/v1/auth`
- `/api/v1/cloud-accounts`
- `/api/v1/resources`
- `/api/v1/cost-data`
- `/api/v1/dashboard`
- `/api/v1/recommendations`
- `/api/v1/infrastructure`
- `/api/v1/health`

## Local Setup

### Prerequisites

- Python 3.9+
- Node.js 18+
- npm
- Oracle database access
- Redis

### 1. Install backend dependencies

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Update `backend/.env` with your Oracle, Redis, JWT, and credential-encryption settings.

### 2. Install frontend dependencies

```bash
cd frontend
npm install
```

### 3. Start Redis

Example using Docker:

```bash
docker run -d --name mct-redis -p 6379:6379 redis:7-alpine
```

### 4. Bootstrap Oracle objects

Run this as the Oracle application schema owner:

```sql
@/path/to/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql
```

### 5. Start the application

From the repository root:

```bash
./scripts/backend.sh start
./scripts/frontend.sh start
```

### 6. Access the application

- Frontend: `http://127.0.0.1:4300`
- Backend API: `http://127.0.0.1:8001`
- Swagger UI: `http://127.0.0.1:8001/docs`

## Service Scripts

Backend:

```bash
./scripts/backend.sh start
./scripts/backend.sh status
./scripts/backend.sh stop
```

Frontend:

```bash
./scripts/frontend.sh start
./scripts/frontend.sh status
./scripts/frontend.sh stop
```

Logs are written to:

- `logs/backend.log`
- `logs/frontend.log`

PID files are stored in:

- `run/backend.pid`
- `run/frontend.pid`

## Validation

Backend health:

```bash
curl http://127.0.0.1:8001/api/v1/health
```

Infrastructure checks:

```bash
curl http://127.0.0.1:8001/api/v1/infrastructure/oracle-test
curl http://127.0.0.1:8001/api/v1/infrastructure/redis-test
```

## Documentation

- [docs/architecture-diagram.md](docs/architecture-diagram.md)
- [docs/platform-install-deploy-support-guide.md](docs/platform-install-deploy-support-guide.md)
- [docs/docker-deployment.md](docs/docker-deployment.md)
- [docs/customer-installation-manual.md](docs/customer-installation-manual.md)
- [docs/dba-runbook.md](docs/dba-runbook.md)
- [docs/production-cutover-checklist.md](docs/production-cutover-checklist.md)
>>>>>>> 121fdbbd (push)
