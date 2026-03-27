# Phase 1: Setup Development Environment

## Tasks Covered

1. Create backend FastAPI project structure
2. Setup Python virtual environment
3. Install required dependencies
4. Setup Angular project with Material UI
5. Setup Oracle DB connection
6. Setup Redis

## Folder Structure

```text
multicloud_bill_tracker/
|-- backend/
|   |-- app/
|   |   |-- api/
|   |   |   `-- v1/
|   |   |       `-- endpoints/
|   |   |-- core/
|   |   |-- db/
|   |   |-- models/
|   |   |-- schemas/
|   |   `-- services/
|   |-- scripts/
|   |   |-- test_oracle_connection.py
|   |   `-- test_redis.py
|   |-- tests/
|   |-- .env
|   |-- .env.example
|   `-- requirements.txt
|-- database/
|   |-- 001_schema.sql
|   |-- 002_packages.sql
|   `-- 003_seed.sql
|-- docs/
|   `-- phase-1-setup.md
|-- frontend/
|   |-- src/
|   |   `-- app/
|   |       |-- core/
|   |       |-- features/
|   |       `-- layout/
|   |-- angular.json
|   |-- package.json
|   `-- proxy.conf.json
|-- logs/
|-- run/
`-- scripts/
    |-- backend.sh
    `-- frontend.sh
```

## Installation Commands

### 1. Backend Virtual Environment and Dependencies

```bash
cd /app/multicloud_bill_tracker/backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Backend Run Command

```bash
cd /app/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/app/multicloud_bill_tracker/backend
uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

### 3. Frontend Dependencies

```bash
cd /app/multicloud_bill_tracker/frontend
npm install
```

### 4. Frontend Run Command

```bash
cd /app/multicloud_bill_tracker/frontend
npm start -- --host 0.0.0.0 --port 4300
```

### 5. Redis

```bash
docker run -d --name mct-redis -p 6379:6379 redis:7-alpine
```

## Sample `main.py` (FastAPI)

File: `backend/app/main.py`

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
```

## Sample Angular App Component

File: `frontend/src/app/app.component.ts`

```typescript
import { Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet],
  template: `
    <section style="padding: 24px;">
      <h1>Multi-Cloud Cost & Resource Tracker</h1>
      <p>Angular app is running on port 4300.</p>
      <router-outlet></router-outlet>
    </section>
  `
})
export class AppComponent {}
```

## `.env` Configuration

File: `backend/.env`

```env
APP_HOST=0.0.0.0
APP_PORT=8001
ORACLE_USER=multicloud_app
ORACLE_PASSWORD=Welcome#123
ORACLE_DSN=localhost:1521/FREEPDB1
ORACLE_POOL_MIN=1
ORACLE_POOL_MAX=5
ORACLE_POOL_INCREMENT=1
JWT_SECRET_KEY=replace-this-in-production
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60
CREDENTIAL_ENCRYPTION_KEY=
CORS_ORIGINS=["http://localhost:4300","http://127.0.0.1:4300"]
CORS_ORIGIN_REGEX=^https?://(localhost|127\.0\.0\.1|10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[0-1])(?:\.\d{1,3}){2})(?::\d+)?$
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=
```

## Validation Steps

### 1. Run FastAPI

```bash
cd /app/multicloud_bill_tracker
./scripts/backend.sh start
curl http://127.0.0.1:8001/api/v1/health
```

Expected result:

- `http://127.0.0.1:8001/docs` opens successfully
- Health endpoint returns JSON with `"status": "ok"`

### 2. Run Angular

```bash
cd /app/multicloud_bill_tracker
./scripts/frontend.sh start
curl -I http://127.0.0.1:4300
```

Expected result:

- `http://127.0.0.1:4300` opens successfully
- Browser loads the Angular app shell

### 3. Test Oracle DB Connection

```bash
cd /app/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/app/multicloud_bill_tracker/backend
python scripts/test_oracle_connection.py
```

Expected result:

```text
DB connection successful
Oracle sysdate: <oracle-date-value>
```

### 4. Redis Ping Test

```bash
cd /app/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/app/multicloud_bill_tracker/backend
python scripts/test_redis.py
```

Expected result:

```text
Redis ping test successful
```

## Expected Output

- API running on port `8001`
- Angular running on port `4300`
- Oracle DB connection successful
- Redis ping successful
