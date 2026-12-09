#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

source scripts/eval_env.sh

docker compose -p hw3-eval -f compose.eval.yaml up -d --wait

uv run python -m hw3.service.init_db
uv run python -m hw3.service.seed
uv run python -m hw3.agent.init_vectors
uv run python -m hw3.agent.index_knowledge