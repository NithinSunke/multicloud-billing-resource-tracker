#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "[1/5] Building frontend production bundle"
cd "$ROOT_DIR/frontend"
npm run build

echo "[2/5] Restarting backend production API"
cd "$ROOT_DIR"
./scripts/backend.sh restart

echo "[3/5] Restarting frontend production server"
./scripts/frontend.sh stop || true
./scripts/frontend-prod.sh restart

echo "[4/5] Validating backend health"
curl --fail --silent http://127.0.0.1:8001/api/v1/health
echo

echo "[5/5] Validating frontend entrypoint"
curl --fail --silent -I http://127.0.0.1:4300

echo
echo "Production-mode deployment completed."
