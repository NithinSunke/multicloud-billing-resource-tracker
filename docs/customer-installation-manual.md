# Multi-Cloud Cost & Resource Tracker

## Customer Installation Manual

## 1. Purpose

This guide is the short customer-facing installation manual for standing up the application in a lab or customer environment.

It focuses on:

- prerequisites
- installation steps
- basic validation
- first login
- first cloud account onboarding

For deeper deployment and operations detail, use:

- [platform-install-deploy-support-guide.md](/app/multicloud_bill_tracker/docs/platform-install-deploy-support-guide.md)

## 2. What You Are Installing

The platform includes:

- Angular web UI
- FastAPI backend
- Oracle database schema and PL/SQL objects
- Redis cache

The application provides:

- user login
- cloud account onboarding
- resource discovery
- cost sync
- dashboards for spend and inventory

## 3. Minimum Requirements

### Software

- Linux server or VM
- Python 3.9 or later
- Node.js 18 or later
- npm
- Oracle database access
- Redis 6 or later

### Network

The backend must be able to reach:

- Oracle
- Redis
- required cloud provider APIs

### Default Ports

- frontend: `4300`
- backend: `8001`
- Redis: `6379`

## 4. Files You Will Use

- [README.md](/app/multicloud_bill_tracker/README.md)
- [platform-install-deploy-support-guide.md](/app/multicloud_bill_tracker/docs/platform-install-deploy-support-guide.md)
- [025_bootstrap_required_objects.sql](/app/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql)
- [backend/.env.example](/app/multicloud_bill_tracker/backend/.env.example)

## 5. Installation Steps

## 5.1 Install Backend

```bash
cd /app/multicloud_bill_tracker/backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Edit [backend/.env](/app/multicloud_bill_tracker/backend/.env) and set:

- Oracle connection values
- JWT secret
- credential encryption key
- Redis connection values

## 5.2 Install Frontend

```bash
cd /app/multicloud_bill_tracker/frontend
npm install
```

## 5.3 Start Redis

Example with Docker:

```bash
docker run -d --name mct-redis -p 6379:6379 redis:7-alpine
```

## 5.4 Install Database Objects

Run this as the Oracle application schema owner:

```sql
@/app/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql
```

## 5.5 Start the Backend

```bash
cd /app/multicloud_bill_tracker
./scripts/backend.sh start
```

## 5.6 Start the Frontend

```bash
cd /app/multicloud_bill_tracker
./scripts/frontend.sh start
```

## 6. Validation

## 6.1 Backend Health

```bash
curl http://127.0.0.1:8001/api/v1/health
```

Expected:

```json
{"status":"ok"}
```

## 6.2 Oracle Connectivity

```bash
cd /app/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/app/multicloud_bill_tracker/backend
python scripts/test_oracle_connection.py
```

Expected:

- `DB connection successful`

## 6.3 Redis Connectivity

```bash
cd /app/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/app/multicloud_bill_tracker/backend
python scripts/test_redis.py
```

Expected:

- `Redis ping test successful`

## 6.4 Frontend Access

Open:

- `http://<server-ip>:4300`

## 7. First-Time Use

## 7.1 Register First User

Use the UI login/register page, or call:

```bash
curl -X POST http://127.0.0.1:8001/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@example.com",
    "full_name": "Platform Admin",
    "password": "ChangeMe#123"
  }'
```

## 7.2 Login

Open the web UI and log in with the registered user.

## 7.3 Add a Cloud Account

From the `Cloud Accounts` page, enter:

- provider
- account name
- account identifier
- tenant or subscription info if required
- region
- credentials

## 7.4 Discover Resources

Click:

- `Discover Resources`

## 7.5 Sync Cost Data

Click:

- `Sync Cost Data`

## 7.6 Open Dashboard

Review:

- total spend
- provider spend
- daily trend
- monthly trend
- inventory charts

## 8. Customer Notes

- resource discovery and cost sync depend on valid cloud permissions
- Oracle is required for all core application data
- Redis improves caching but is not the system of record
- run one backend worker in production with the current codebase

## 9. If Something Fails

Check:

- [logs/backend.log](/app/multicloud_bill_tracker/logs/backend.log)
- [logs/frontend.log](/app/multicloud_bill_tracker/logs/frontend.log)

Then validate:

```bash
curl http://127.0.0.1:8001/api/v1/health
curl http://127.0.0.1:8001/api/v1/infrastructure/oracle-test
curl http://127.0.0.1:8001/api/v1/infrastructure/redis-test
```

