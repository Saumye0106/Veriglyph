# Common tasks. `make help` lists them.
DB_URL ?= postgresql+psycopg://veriglyph:veriglyph@127.0.0.1:5432/veriglyph
ADMIN_URL ?= postgresql+psycopg://veriglyph:veriglyph@127.0.0.1:5432/postgres

.PHONY: help db data install setup demo test test-backend test-frontend lint

help:
	@echo "make setup          start Postgres, install dependencies, build the synthetic data"
	@echo "make demo           migrate, load data, start the API (8000) and the UI (5173)"
	@echo "make test           backend and frontend tests"
	@echo "make lint           ruff and the frontend type check"

db:
	docker compose -f infra/docker-compose.yml up -d

data:
	python -I scripts/data/generate_large.py . --families 100 --seed 777 --events 1000 --recalls data/eval/recall_patterns.json

install:
	pip install -r backend/requirements-dev.txt
	cd frontend && npm ci

setup: db install data

demo:
	VERIGLYPH_DATABASE_URL=$(DB_URL) scripts/demo/run_demo.sh

test-backend:
	cd backend && VERIGLYPH_TEST_ADMIN_URL=$(ADMIN_URL) python -m pytest -q

test-frontend:
	cd frontend && npm run typecheck && npm test

test: test-backend test-frontend

lint:
	cd backend && ruff check app/core app/db app/services app/agents app/api app/main.py app/cli.py tests/db tests/api
	cd frontend && npm run typecheck
