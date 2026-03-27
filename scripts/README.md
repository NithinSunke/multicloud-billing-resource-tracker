# Service Scripts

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

External frontend access:

```bash
FRONTEND_HOST=0.0.0.0 FRONTEND_PORT=4300 ./scripts/frontend.sh start
```

If the server firewall is enabled, allow the port:

```bash
sudo firewall-cmd --add-port=4300/tcp --permanent
sudo firewall-cmd --reload
```

Logs are written to `logs/backend.log` and `logs/frontend.log`.
PIDs are stored in `run/backend.pid` and `run/frontend.pid`.
