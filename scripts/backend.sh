#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
PID_FILE="$ROOT_DIR/run/backend.pid"
LOG_FILE="$ROOT_DIR/logs/backend.log"
PORT=8001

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
    echo "Backend is already running with PID $(cat "$PID_FILE")"
    return 0
  fi

  local existing_pid
  existing_pid="$(find_port_pid || true)"
  if [[ -n "${existing_pid:-}" ]]; then
    echo "$existing_pid" >"$PID_FILE"
    echo "Backend is already listening on port $PORT with PID $existing_pid"
    return 0
  fi

  if [[ ! -d "$BACKEND_DIR/.venv" ]]; then
    echo "Backend virtual environment not found at $BACKEND_DIR/.venv"
    echo "Create it first with: cd $BACKEND_DIR && python3 -m venv .venv"
    exit 1
  fi

  mkdir -p "$ROOT_DIR/run" "$ROOT_DIR/logs"

  nohup bash -lc "
    cd '$BACKEND_DIR'
    export PYTHONPATH='$BACKEND_DIR'
    exec '$BACKEND_DIR/.venv/bin/python3' -m uvicorn app.main:app --host 0.0.0.0 --port 8001
  " >>"$LOG_FILE" 2>&1 &

  echo $! >"$PID_FILE"
  sleep 2

  if is_running; then
    echo "Backend started on port 8001 with PID $(cat "$PID_FILE")"
    echo "Log file: $LOG_FILE"
  else
    echo "Backend failed to start. Check $LOG_FILE"
    exit 1
  fi
}

stop_service() {
  if ! is_running; then
    local existing_pid
    existing_pid="$(find_port_pid || true)"
    if [[ -z "${existing_pid:-}" ]]; then
      rm -f "$PID_FILE"
      echo "Backend is not running"
      return 0
    fi
    echo "$existing_pid" >"$PID_FILE"
  fi

  local pid
  pid="$(cat "$PID_FILE")"
  kill "$pid" >/dev/null 2>&1 || true

  for _ in {1..10}; do
    if ! kill -0 "$pid" >/dev/null 2>&1; then
      rm -f "$PID_FILE"
      echo "Backend stopped"
      return 0
    fi
    sleep 1
  done

  kill -9 "$pid" >/dev/null 2>&1 || true
  rm -f "$PID_FILE"
  echo "Backend force-stopped"
}

status_service() {
  if is_running; then
    echo "Backend is running with PID $(cat "$PID_FILE") on port 8001"
    echo "Log file: $LOG_FILE"
  elif [[ -n "$(find_port_pid || true)" ]]; then
    echo "Backend is running on port 8001 with PID $(find_port_pid), but the PID file is missing"
  else
    echo "Backend is stopped"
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
