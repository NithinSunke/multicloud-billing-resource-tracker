# Multi-Cloud Cost & Resource Tracker

## Production Cutover Checklist

## 1. Purpose

This checklist provides exact command-by-command production cutover order for the current application.

It assumes:

- Linux host
- Oracle schema already provisioned or available
- Redis available
- NGINX used as reverse proxy
- backend deployed as a single worker

Replace values like `<host>`, `<schema>`, and `<secret>` before running.

## 2. Pre-Cutover Inputs

Confirm you have:

- application server hostname
- Oracle schema owner and password
- Oracle DSN
- Redis host and password
- TLS certificate and key
- final frontend DNS name
- backend service account

## 3. Cutover Command Sequence

## 3.1 Log in to the application host

```bash
ssh <app-host>
sudo -i
```

## 3.2 Create service user and directories

```bash
useradd --system --create-home --shell /bin/bash mctapp || true
mkdir -p /opt/multicloud_bill_tracker
mkdir -p /opt/multicloud_bill_tracker/logs
mkdir -p /opt/multicloud_bill_tracker/run
chown -R mctapp:mctapp /opt/multicloud_bill_tracker
```

## 3.3 Copy application code

Example:

```bash
rsync -av /app/multicloud_bill_tracker/ /opt/multicloud_bill_tracker/
chown -R mctapp:mctapp /opt/multicloud_bill_tracker
```

## 3.4 Install backend runtime

```bash
cd /opt/multicloud_bill_tracker/backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

## 3.5 Edit backend environment

```bash
vi /opt/multicloud_bill_tracker/backend/.env
```

Set at minimum:

```env
APP_HOST=127.0.0.1
APP_PORT=8001
ORACLE_USER=<schema>
ORACLE_PASSWORD=<password>
ORACLE_DSN=<oracle-host>:1521/<service>
JWT_SECRET_KEY=<long-random-secret>
CREDENTIAL_ENCRYPTION_KEY=<long-random-secret>
CREDENTIAL_ENCRYPTION_KEY_ID=v1
CREDENTIAL_ENCRYPTION_PREVIOUS_KEYS={}
CORS_ORIGINS=["https://<frontend-fqdn>"]
CORS_ORIGIN_REGEX=
REDIS_HOST=<redis-host>
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=<redis-password>
RESOURCE_DISCOVERY_TIMEOUT_SECONDS=300
OCI_REGION_DISCOVERY_TIMEOUT_SECONDS=600
COST_DISCOVERY_TIMEOUT_SECONDS=60
DASHBOARD_DISPLAY_CURRENCY_CODE=USD
```

## 3.6 Validate Oracle connectivity

```bash
cd /opt/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/opt/multicloud_bill_tracker/backend
python scripts/test_oracle_connection.py
```

Expected:

- `DB connection successful`

## 3.7 Validate Redis connectivity

```bash
cd /opt/multicloud_bill_tracker/backend
source .venv/bin/activate
export PYTHONPATH=/opt/multicloud_bill_tracker/backend
python scripts/test_redis.py
```

Expected:

- `Redis ping test successful`

## 3.8 Apply Oracle application objects

Connect to Oracle as the application schema owner and run:

```sql
@/opt/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql
```

## 3.9 Re-validate Oracle objects

```sql
@/opt/multicloud_bill_tracker/database/024_required_objects_validation.sql
```

Do not continue if critical packages or materialized views are missing or invalid.

## 3.10 Install frontend dependencies and build

```bash
cd /opt/multicloud_bill_tracker/frontend
npm install
npm run build
```

## 3.11 Create backend systemd unit

```bash
cat >/etc/systemd/system/mct-backend.service <<'EOF'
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
EOF
```

## 3.12 Reload and start backend service

```bash
systemctl daemon-reload
systemctl enable --now mct-backend
systemctl status mct-backend --no-pager
```

## 3.13 Create NGINX site config

```bash
cat >/etc/nginx/conf.d/mct.conf <<'EOF'
server {
    listen 443 ssl http2;
    server_name <frontend-fqdn>;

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
EOF
```

## 3.14 Validate and reload NGINX

```bash
nginx -t
systemctl enable --now nginx
systemctl reload nginx
systemctl status nginx --no-pager
```

## 3.15 Validate backend health through reverse proxy

```bash
curl https://<frontend-fqdn>/api/v1/health
curl https://<frontend-fqdn>/api/v1/infrastructure/oracle-test
curl https://<frontend-fqdn>/api/v1/infrastructure/redis-test
```

## 3.16 Open the application

Open:

- `https://<frontend-fqdn>`

## 3.17 Create first user

Example:

```bash
curl -X POST https://<frontend-fqdn>/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@example.com",
    "full_name": "Platform Admin",
    "password": "ChangeMe#123"
  }'
```

## 3.18 Log in through the UI

Use:

- `admin@example.com`
- `ChangeMe#123`

Change this password through your operational process after validation.

## 3.19 Add a test cloud account

Use the UI:

- `Cloud Accounts`
- `Add Account`

## 3.20 Run test discovery

Use the UI:

- `Discover Resources`

Confirm the job finishes successfully.

## 3.21 Run test cost sync

Use the UI:

- `Sync Cost Data`

Confirm inserted cost rows are reported.

## 3.22 Validate dashboard

Open:

- `Charts Dashboard`
- `Operations Workspace`

Confirm:

- dashboard loads
- costs appear
- trends render
- resources appear

## 4. Post-Cutover Validation Checklist

Confirm all of the following:

- backend service is active
- NGINX is active
- `/api/v1/health` returns `ok`
- Oracle test endpoint succeeds
- Redis test endpoint succeeds
- login works
- one cloud account exists
- discovery works
- cost sync works
- dashboard data appears

## 5. Rollback Trigger Points

Rollback or pause if:

- Oracle bootstrap fails
- required objects remain invalid
- backend health endpoint fails
- NGINX validation fails
- login fails after deploy
- discovery errors on a known-good test account

## 6. Immediate Rollback Commands

Stop traffic path:

```bash
systemctl stop nginx
systemctl stop mct-backend
```

If restoring previous release:

```bash
rsync -av /opt/multicloud_bill_tracker_previous/ /opt/multicloud_bill_tracker/
systemctl start mct-backend
systemctl start nginx
```

## 7. Useful Cutover Support Commands

### Backend logs

```bash
journalctl -u mct-backend -n 200 --no-pager
```

### NGINX logs

```bash
tail -n 200 /var/log/nginx/error.log
tail -n 200 /var/log/nginx/access.log
```

### App helper scripts

```bash
cd /opt/multicloud_bill_tracker
./scripts/backend.sh status
./scripts/frontend.sh status
```

