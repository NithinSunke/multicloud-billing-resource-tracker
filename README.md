# Multi-Cloud Cost & Resource Tracker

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

