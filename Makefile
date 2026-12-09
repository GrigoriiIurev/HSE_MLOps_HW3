.DEFAULT_GOAL := help

CONFIG ?= candidate
CONCURRENCY ?= 4
SPLIT ?= eval
REPEAT ?= $(if $(filter eval,$(SPLIT)),1,)
REPEAT_ARG = $(if $(strip $(REPEAT)),--repeat $(REPEAT),)

.PHONY: help setup up health seed test test-clean eval judge load cli rollback down clean logs

test-clean:
	uv run python scripts/clean_check.py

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
	SOURCE_COMMIT=$$(git rev-parse HEAD) SOURCE_DIRTY=$$(if test -n "$$(git status --porcelain)"; then echo true; else echo false; fi) AGENT_CONFIG=$(CONFIG) docker compose up -d --build --wait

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
	AGENT_CONFIG=$(CONFIG) bash scripts/run_eval.sh -m evaluation.run --split $(SPLIT) $(REPEAT_ARG)

judge:
	uv run python -m evaluation.judge --config $(CONFIG) --split $(SPLIT) $(REPEAT_ARG)

load:
	AGENT_CONFIG=$(CONFIG) bash scripts/run_eval.sh -m evaluation.load --config $(CONFIG) --concurrency $(CONCURRENCY) --requests 30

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