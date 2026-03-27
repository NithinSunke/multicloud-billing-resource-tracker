# Docker Deployment Guide

## What Can Be Containerized

Yes, this application can be Dockerized.

Recommended containerization scope:

- Angular frontend
- FastAPI backend
- Redis

Recommended external dependency:

- Oracle database

Oracle is best kept external for this application because:

- the current app is already designed to connect to a remote Oracle schema
- Oracle container licensing and operational setup are separate concerns
- production Oracle is typically managed outside the app stack

## Files Added

- [docker-compose.yml](/app/multicloud_bill_tracker/docker-compose.yml)
- [backend/Dockerfile](/app/multicloud_bill_tracker/backend/Dockerfile)
- [frontend/Dockerfile](/app/multicloud_bill_tracker/frontend/Dockerfile)
- [default.conf](/app/multicloud_bill_tracker/frontend/nginx/default.conf)
- [.env.docker.example](/app/multicloud_bill_tracker/.env.docker.example)
- [.dockerignore](/app/multicloud_bill_tracker/.dockerignore)

## Important Runtime Note

The backend currently manages discovery jobs partly with process-local task state.

For Docker production deployment, keep:

- one backend container instance
- one Uvicorn process in that container

Do not horizontally scale backend containers for discovery orchestration until the background job execution model is externalized.

## Prerequisites

- Docker
- Docker Compose plugin
- reachable external Oracle database

## Setup

Copy the Docker env template:

```bash
cd /app/multicloud_bill_tracker
cp .env.docker.example .env.docker
```

Edit `.env.docker` and set:

- `ORACLE_USER`
- `ORACLE_PASSWORD`
- `ORACLE_DSN`
- `JWT_SECRET_KEY`
- `CREDENTIAL_ENCRYPTION_KEY`

## Build and Run

```bash
cd /app/multicloud_bill_tracker
docker compose up -d --build
```

## Access

- Frontend: `http://localhost:4300`
- Backend: `http://localhost:8001`
- API docs: `http://localhost:8001/docs`

## Validation

```bash
curl http://localhost:8001/api/v1/health
curl http://localhost:8001/api/v1/infrastructure/oracle-test
curl http://localhost:8001/api/v1/infrastructure/redis-test
```

## Stop

```bash
docker compose down
```

## Stop and Remove Volumes

```bash
docker compose down -v
```

## Notes

- frontend container serves built Angular assets through `nginx`
- frontend proxies `/api/*` requests to the backend container
- backend container exposes `8001`
- Redis is included in the Compose stack
- Oracle is not containerized in this stack

