#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONF_FILE="$ROOT_DIR/deploy/nginx-prod.conf"
PID_FILE="$ROOT_DIR/run/frontend-prod.pid"
LOG_FILE="$ROOT_DIR/logs/frontend-prod.log"
ACCESS_LOG_FILE="$ROOT_DIR/logs/frontend-prod-access.log"
DIST_DIR="$ROOT_DIR/frontend/dist/multicloud-bill-tracker-ui/browser"
PORT=4300

find_port_pid() {
  ss -ltnp 2>/dev/null | awk -v port=":$PORT" '$4 ~ port {print $NF}' | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | head -n 1
}

is_running() {
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid="$(cat "$PID_FILE")"
    if kill -0 "$pid" >/dev/null 2>&1; then
      return 0
    fi
  fi
  return 1
}

start_service() {
  if is_running; then
    echo "Frontend production server is already running with PID $(cat "$PID_FILE")"
    return 0
  fi

  local existing_pid
  existing_pid="$(find_port_pid || true)"
  if [[ -n "${existing_pid:-}" ]]; then
    echo "Port $PORT is already in use by PID $existing_pid"
    echo "Stop the existing listener before starting the frontend production server"
    exit 1
  fi

  if [[ ! -f "$DIST_DIR/index.html" ]]; then
    echo "Frontend production build not found at $DIST_DIR"
    echo "Build it first with: cd $ROOT_DIR/frontend && npm run build"
    exit 1
  fi

  mkdir -p \
    "$ROOT_DIR/run" \
    "$ROOT_DIR/logs" \
    "$ROOT_DIR/run/nginx/client_temp" \
    "$ROOT_DIR/run/nginx/proxy_temp" \
    "$ROOT_DIR/run/nginx/fastcgi_temp" \
    "$ROOT_DIR/run/nginx/uwsgi_temp" \
    "$ROOT_DIR/run/nginx/scgi_temp"

  : >"$LOG_FILE"
  : >"$ACCESS_LOG_FILE"

  nginx -c "$CONF_FILE" -p "$ROOT_DIR"
  sleep 2

  if is_running; then
    echo "Frontend production server started on port 4300 with PID $(cat "$PID_FILE")"
    echo "Log file: $LOG_FILE"
    echo "Access log: $ACCESS_LOG_FILE"
  else
    echo "Frontend production server failed to start. Check $LOG_FILE"
    exit 1
  fi
}

stop_service() {
  if ! is_running; then
    local existing_pid
    existing_pid="$(find_port_pid || true)"
    if [[ -z "${existing_pid:-}" ]]; then
      rm -f "$PID_FILE"
      echo "Frontend production server is not running"
      return 0
    fi
    echo "$existing_pid" >"$PID_FILE"
  fi

  local pid
  pid="$(cat "$PID_FILE")"
  kill "$pid" >/dev/null 2>&1 || true

  for _ in {1..15}; do
    if ! kill -0 "$pid" >/dev/null 2>&1; then
      rm -f "$PID_FILE"
      echo "Frontend production server stopped"
      return 0
    fi
    sleep 1
  done

  kill -9 "$pid" >/dev/null 2>&1 || true
  rm -f "$PID_FILE"
  echo "Frontend production server force-stopped"
}

status_service() {
  if is_running; then
    echo "Frontend production server is running with PID $(cat "$PID_FILE") on port 4300"
    echo "Log file: $LOG_FILE"
  elif [[ -n "$(find_port_pid || true)" ]]; then
    echo "A process is listening on port 4300 with PID $(find_port_pid), but it is not managed by frontend-prod.sh"
  else
    echo "Frontend production server is stopped"
  fi
}

case "${1:-}" in
  start)
    start_service
    ;;
  stop)
    stop_service
    ;;
  status)
    status_service
    ;;
  restart)
    stop_service
    start_service
    ;;
  *)
    echo "Usage: $0 {start|stop|status|restart}"
    exit 1
    ;;
esac
