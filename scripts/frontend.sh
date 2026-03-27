#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
PID_FILE="$ROOT_DIR/run/frontend.pid"
LOG_FILE="$ROOT_DIR/logs/frontend.log"
FRONTEND_HOST="${FRONTEND_HOST:-0.0.0.0}"
FRONTEND_PORT="${FRONTEND_PORT:-4300}"

find_port_pid() {
  ss -ltnp 2>/dev/null | awk -v port=":$FRONTEND_PORT" '$4 ~ port {print $NF}' | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | head -n 1
}

dependencies_ready() {
  [[ -d "$FRONTEND_DIR/node_modules" ]] &&
  [[ -d "$FRONTEND_DIR/node_modules/@angular-devkit/build-angular" ]] &&
  [[ -f "$FRONTEND_DIR/node_modules/ajv/dist/ajv.js" ]]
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
    echo "Frontend is already running with PID $(cat "$PID_FILE")"
    return 0
  fi

  local existing_pid
  existing_pid="$(find_port_pid || true)"
  if [[ -n "${existing_pid:-}" ]]; then
    echo "$existing_pid" >"$PID_FILE"
    echo "Frontend is already listening on $FRONTEND_HOST:$FRONTEND_PORT with PID $existing_pid"
    return 0
  fi

  if ! dependencies_ready; then
    echo "Frontend dependencies are missing or incomplete"
    echo "Repair them with: cd $FRONTEND_DIR && npm install"
    exit 1
  fi

  mkdir -p "$ROOT_DIR/run" "$ROOT_DIR/logs"
  : >"$LOG_FILE"

  nohup bash -lc "
    cd '$FRONTEND_DIR'
    exec npm start -- --host '$FRONTEND_HOST' --port '$FRONTEND_PORT'
  " >>"$LOG_FILE" 2>&1 &

  echo $! >"$PID_FILE"
  sleep 5

  if is_running; then
    echo "Frontend started on $FRONTEND_HOST:$FRONTEND_PORT with PID $(cat "$PID_FILE")"
    echo "Log file: $LOG_FILE"
  else
    echo "Frontend failed to start. Check $LOG_FILE"
    exit 1
  fi
}

stop_service() {
  if ! is_running; then
    local existing_pid
    existing_pid="$(find_port_pid || true)"
    if [[ -z "${existing_pid:-}" ]]; then
      rm -f "$PID_FILE"
      echo "Frontend is not running"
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
      echo "Frontend stopped"
      return 0
    fi
    sleep 1
  done

  kill -9 "$pid" >/dev/null 2>&1 || true
  rm -f "$PID_FILE"
  echo "Frontend force-stopped"
}

status_service() {
  if is_running; then
    echo "Frontend is running with PID $(cat "$PID_FILE") on $FRONTEND_HOST:$FRONTEND_PORT"
    echo "Log file: $LOG_FILE"
  elif [[ -n "$(find_port_pid || true)" ]]; then
    echo "Frontend is running on $FRONTEND_HOST:$FRONTEND_PORT with PID $(find_port_pid), but the PID file is missing"
  else
    echo "Frontend is stopped"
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
