.DEFAULT_GOAL := help

CONFIG ?= candidate
CONCURRENCY ?= 4
SPLIT ?= eval
REPEAT ?= 1

.PHONY: help setup up health seed test eval judge load cli rollback down clean logs

help:
	@echo "make setup"
	@echo "make up CONFIG=candidate"
	@echo "make health"
	@echo "make seed"
	@echo "make test"
	@echo "make eval CONFIG=baseline SPLIT=eval REPEAT=1"
	@echo "make judge CONFIG=baseline SPLIT=eval REPEAT=1"
	@echo "make load CONFIG=candidate CONCURRENCY=4"
	@echo "make cli"
	@echo "make rollback"
	@echo "make down"
	@echo "make clean"
	@echo "make logs"

setup:
	python3 scripts/setup_env.py
	uv sync --locked

up:
	AGENT_CONFIG=$(CONFIG) docker compose up -d --build --wait

health:
	curl -fsS http://localhost:8001/health
	@echo
	curl -fsS http://localhost:8000/health
	@echo

seed:
	docker compose run --rm init

test:
	bash scripts/prepare_eval.sh
	bash -c 'source scripts/eval_env.sh && uv run pytest -q'

eval:
	AGENT_CONFIG=$(CONFIG) bash scripts/run_eval.sh -m evaluation.run --split $(SPLIT) --repeat $(REPEAT)

judge:
	uv run python -m evaluation.judge --config $(CONFIG) --split $(SPLIT) --repeat $(REPEAT)

load:
	AGENT_CONFIG=$(CONFIG) bash scripts/run_eval.sh -m evaluation.load --concurrency $(CONCURRENCY) --requests 30

cli:
	uv run python -m hw3.cli

rollback:
	AGENT_CONFIG=baseline docker compose up -d --no-deps --wait agent

down:
	docker compose down

clean:
	docker compose down -v --remove-orphans
	docker compose -p hw3-eval -f compose.eval.yaml down -v --remove-orphans

logs:
	docker compose logs --tail=100 agent service init