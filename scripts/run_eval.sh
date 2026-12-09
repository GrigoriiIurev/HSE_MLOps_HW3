#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

source scripts/eval_env.sh

mkdir -p results

bash scripts/prepare_eval.sh

SERVICE_PID=""

cleanup() {
    if [ -n "$SERVICE_PID" ]; then
        kill "$SERVICE_PID" 2>/dev/null || true
        wait "$SERVICE_PID" 2>/dev/null || true
    fi
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if curl -fsS http://localhost:8101/health >/dev/null 2>&1; then
    echo "Evaluation service is already running"
    echo "Stop the existing service on port 8101 first"
    exit 1
fi

uv run python -m uvicorn hw3.service.main:app \
    --host 127.0.0.1 \
    --port 8101 \
    > results/service_eval.log 2>&1 &

SERVICE_PID=$!

READY=0

for attempt in $(seq 1 60); do
    if ! kill -0 "$SERVICE_PID" 2>/dev/null; then
        cat results/service_eval.log
        exit 1
    fi

    if curl -fsS http://localhost:8101/health >/dev/null 2>&1; then
        READY=1
        break
    fi

    sleep 1
done

if [ "$READY" -ne 1 ]; then
    echo "Evaluation service failed to start"
    exit 1
fi

uv run python "$@"