.PHONY: install test test-unit test-contract test-integration test-security test-e2e bench api worker web docker-up docker-down

install:
	python -m pip install -e ".[dev]"

test:
	python -m pytest

test-unit:
	python -m pytest tests/unit

test-contract:
	python -m pytest tests/contract

test-integration:
	python -m pytest tests/integration

test-security:
	python -m pytest tests/security

test-e2e:
	python -m pytest tests/e2e

bench:
	python -m mosaic_core.evaluation.runner

api:
	python -m uvicorn services.api.app:app --host 0.0.0.0 --port 8000 --reload

worker:
	python -m services.worker.main

web:
	cd apps/web && npm.cmd run dev

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down
