SHELL := /bin/bash

COMPOSE ?= docker compose
PYTHON ?= python3
API_BASE ?= http://localhost:8000
SEED_FLAGS ?=
DEMO_FLAGS ?= --repeat 2
LOAD_TEST_FLAGS ?= --concurrency 50 --requests 50 --json-output docs/load-test-mock-50.json

.DEFAULT_GOAL := help

.PHONY: help dev seed demo load-test test lint clean wait-api

help:
	@echo "Common RAG Gateway workflows:"
	@echo "  make dev    - Start the backend stack in mock AI mode"
	@echo "  make seed   - Upload sample documents to the running API"
	@echo "  make demo   - Start stack, seed docs, run demo queries twice"
	@echo "  make load-test - Run 50-concurrent mock-mode query load test"
	@echo "  make test   - Run backend pytest suite"
	@echo "  make lint   - Run backend Ruff checks and frontend build checks"
	@echo "  make clean  - Stop containers and remove local generated files"

.env:
	cp .env.example .env

dev: .env
	USE_MOCK_AI=true $(COMPOSE) up --build

seed:
	$(PYTHON) scripts/seed_sample_docs.py --api-base "$(API_BASE)" $(SEED_FLAGS)

demo: .env
	USE_MOCK_AI=true $(COMPOSE) up -d --build
	$(MAKE) wait-api API_BASE="$(API_BASE)"
	$(MAKE) seed API_BASE="$(API_BASE)"
	$(PYTHON) scripts/run_demo_queries.py --api-base "$(API_BASE)" $(DEMO_FLAGS)

load-test: .env
	USE_MOCK_AI=true $(COMPOSE) up -d --build
	$(MAKE) wait-api API_BASE="$(API_BASE)"
	$(MAKE) seed API_BASE="$(API_BASE)"
	$(PYTHON) scripts/load_test.py --api-base "$(API_BASE)" $(LOAD_TEST_FLAGS)

test:
	cd backend && USE_MOCK_AI=true $(PYTHON) -m pytest -q

lint:
	cd backend && $(PYTHON) -m ruff check app tests ../scripts
	cd frontend && npm run build

clean:
	$(COMPOSE) down --remove-orphans
	rm -rf backend/.pytest_cache backend/.ruff_cache frontend/dist
	find backend scripts -type d -name "__pycache__" -prune -exec rm -rf {} +

wait-api:
	@echo "Waiting for API readiness at $(API_BASE)..."
	@for attempt in $$(seq 1 90); do \
		if curl -fsS "$(API_BASE)/api/v1/health/ready" >/dev/null; then \
			echo "API is ready."; \
			exit 0; \
		fi; \
		sleep 2; \
	done; \
	echo "API did not become ready. Recent API logs:"; \
	$(COMPOSE) logs --tail=100 api; \
	exit 1
