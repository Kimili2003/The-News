.DEFAULT_GOAL := help

PYTHON := .venv/bin/python
BACKEND_PYTHON := ../.venv/bin/python

.PHONY: help install check-env db migrate backend frontend up down logs lint test audit smoke

help:
	@echo "THENEWS development commands"
	@echo
	@echo "  make install   Install Python and Node.js dependencies"
	@echo "  make db        Start the local PostgreSQL service"
	@echo "  make migrate   Apply database migrations"
	@echo "  make backend   Start the backend on 127.0.0.1:8000"
	@echo "  make frontend  Start the frontend on 127.0.0.1:3000"
	@echo "  make up        Build and start the full container stack"
	@echo "  make down      Stop the full container stack"
	@echo "  make lint      Check Python formatting and import hygiene"
	@echo "  make test      Run backend and frontend checks"
	@echo "  make audit     Audit Python and production npm dependencies"
	@echo "  make smoke     Test a running backend end to end"

install:
	python3 -m venv .venv
	$(PYTHON) -m pip install -e 'backend[dev]'
	cd frontend && npm ci

check-env:
	@test -f .env || (echo "Missing .env. Run: cp .env.example .env" && exit 1)

db:
	docker compose -f infra/docker-compose.yml up -d postgres

migrate: check-env
	set -a; . ./.env; set +a; cd backend && $(BACKEND_PYTHON) -m alembic upgrade head

backend: check-env
	$(PYTHON) -m uvicorn app.main:app --app-dir backend --env-file .env --reload --host 127.0.0.1 --port 8000

frontend:
	cd frontend && npm run dev

up: check-env
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs --follow --tail=100

lint:
	cd backend && $(BACKEND_PYTHON) -m ruff check app alembic
	$(PYTHON) -m ruff check --config backend/pyproject.toml --extend-per-file-ignores 'scripts/*.py:E402' scripts

test: lint
	cd backend && $(BACKEND_PYTHON) -m pytest -q
	cd frontend && npm test
	cd frontend && npm run typecheck
	cd frontend && npm run build

audit:
	cd backend && $(BACKEND_PYTHON) -m pip_audit
	cd frontend && npm audit --omit=dev

smoke:
	$(PYTHON) scripts/smoke_test_app.py --base http://127.0.0.1:8000
