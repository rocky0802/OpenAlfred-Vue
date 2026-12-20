#!/usr/bin/env bash
set -euo pipefail
cd /app
if [[ -z "${JWT_SECRET:-}" || -z "${EMAIL_ENCRYPTION_KEY:-}" ]]; then
    echo 'JWT_SECRET and EMAIL_ENCRYPTION_KEY must be configured' >&2
    exit 1
fi
mkdir -p /data/memory/_templates /app/.langgraph_api
cp -n /app/assets/memory/_templates/*.md /data/memory/_templates/ || true
pids=()
stop_all() {
    trap - TERM INT
    for pid in "${pids[@]}"; do kill -TERM "$pid" 2>/dev/null || true; done
    wait || true
}
trap 'stop_all; exit 0' TERM INT
python -c 'import asyncio; from core.database import init_db; asyncio.run(init_db())'
langgraph dev --allow-blocking --host 127.0.0.1 --port 2024 --no-browser --no-reload &
pids+=("$!")
python -m uvicorn app:app --app-dir /app/src --host 0.0.0.0 --port 7788 &
pids+=("$!")
python /app/src/worker.py &
pids+=("$!")
status=0
wait -n "${pids[@]}" || status=$?
stop_all
exit "$((status == 0 ? 1 : status))"
