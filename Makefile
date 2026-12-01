.PHONY: help install lock dev demo demo-export demo-build retrain db-start db-migrate test lint format clean run run-dev build deploy \
        helm-deps helm-lint helm-package helm-deploy-dev helm-deploy-staging helm-deploy-prod

help:
	@echo "Property Cortex - Development Makefile"
	@echo ""
	@echo "Targets:"
	@echo "  install      Install Python dependencies"
	@echo "  lock         Regenerate requirements.lock and requirements-dev.lock"
	@echo "  dev          Install dev dependencies"
	@echo "  demo         Reproduce the evaluation on a committed real extract (~2 min)"
	@echo "  retrain      Rebuild the evaluation artifact and the served model (~40 min)"
	@echo "  db-start     Start PostgreSQL + PostGIS + Redis"
	@echo "  db-migrate   Run database migrations"
	@echo "  test         Run tests"
	@echo "  lint         Run linting (ruff)"
	@echo "  format       Format code (ruff)"
	@echo "  clean        Clean build artifacts"
	@echo "  run          Run backend server"
	@echo "  run-dev      Run backend in dev mode with hot reload"
	@echo "  build        Build Docker images"
	@echo "  deploy       Deploy with Docker Compose"
	@echo ""
	@echo "Helm Targets:"
	@echo "  helm-deps            Update Helm chart dependencies"
	@echo "  helm-lint            Lint the Helm chart"
	@echo "  helm-package         Package the Helm chart"
	@echo "  helm-deploy-dev      Deploy to dev Kubernetes cluster"
	@echo "  helm-deploy-staging  Deploy to staging Kubernetes cluster"
	@echo "  helm-deploy-prod     Deploy to production Kubernetes cluster"

install:
	pip install -e .

# Regenerate both lockfiles. --universal emits environment markers so one file
# covers macOS and Linux: xgboost pulls nvidia-nccl-cu13 on Linux only, and a
# lock resolved on macOS without markers fails --require-hashes in the Docker
# build. --python-version 3.12 matches CI; resolving under a newer interpreter
# can pick versions CI cannot install.
#
# uv resolves this tree in about two seconds. pip-compile --generate-hashes
# takes upwards of half an hour on it, because it downloads every candidate.
lock:
	uv pip compile pyproject.toml --universal --python-version 3.12 \
		--generate-hashes --output-file requirements.lock
	uv pip compile pyproject.toml --extra dev --universal --python-version 3.12 \
		--generate-hashes --output-file requirements-dev.lock

dev: install
	pip install -e ".[dev]"
	.venv/bin/pre-commit install

demo:
	@PYTHONPATH=src/backend .venv/bin/python scripts/run_demo.py

# The public demo: a static build with its data exported ahead of time.
# See docs/demo.md. Roughly four minutes, most of it the per-H3-cell amenity
# build. Needs the Postgres container and the local OSM amenity extracts, which
# are 84 MB and not committed — so this runs on a machine that has them, not in
# CI.
demo-export:
	@PYTHONPATH=src/backend .venv/bin/python scripts/build_demo_export.py

# The bundle itself, into frontend/dist-demo/. Deploy with:
#   npx wrangler pages deploy frontend/dist-demo --project-name property-cortex-demo
demo-build: demo-export
	@cd frontend && npm run build:demo

# The order matters: the served model reads the correction, the honest metrics
# and the drift curve out of the evaluation artifact, so the artifact has to be
# rebuilt before the model that embeds it. Roughly 40 minutes on the full
# database, almost all of it cross-validation.
retrain:
	PYTHONPATH=src/backend .venv/bin/python scripts/generate_evaluation_report.py --country GB
	PYTHONPATH=src/backend .venv/bin/python scripts/measure_conformal_intervals.py --patch-report
	PYTHONPATH=src/backend .venv/bin/python scripts/measure_temporal_evaluation.py --patch-report
	PYTHONPATH=src/backend .venv/bin/python scripts/train_valuation_model.py --country GB
	PYTHONPATH=src/backend .venv/bin/python scripts/build_coverage_summary.py

db-start:
	docker compose up -d postgres redis

db-migrate:
	.venv/bin/alembic upgrade head

test:
	PYTHONPATH=src/backend .venv/bin/pytest tests/ -v --cov=src/backend --cov-report=term-missing

lint:
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .

format:
	.venv/bin/ruff format .
	.venv/bin/ruff check --fix .

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -rf build/ dist/ *.egg-info

run:
	PYTHONPATH=src/backend .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000

run-dev:
	PYTHONPATH=src/backend .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

build:
	docker compose build

deploy:
	docker compose up -d --build

db-shell:
	docker compose exec postgres psql -U property_cortex

redis-shell:
	docker compose exec redis redis-cli

logs:
	docker compose logs -f

# Helm targets
HELM_CHART := infra/helm
HELM_RELEASE := property-cortex
HELM_NAMESPACE := property-cortex

helm-deps:
	helm dependency update $(HELM_CHART)

helm-lint:
	helm lint $(HELM_CHART) -f $(HELM_CHART)/values.yaml

helm-package:
	helm package $(HELM_CHART) -d $(HELM_CHART)/releases

helm-deploy-dev: helm-deps
	helm upgrade --install $(HELM_RELEASE) $(HELM_CHART) \
		--namespace $(HELM_NAMESPACE) \
		--create-namespace \
		-f $(HELM_CHART)/values.yaml \
		-f $(HELM_CHART)/values-dev.yaml \
		--set global.environment=development \
		--wait \
		--timeout 10m

helm-deploy-staging: helm-deps
	helm upgrade --install $(HELM_RELEASE) $(HELM_CHART) \
		--namespace $(HELM_NAMESPACE) \
		--create-namespace \
		-f $(HELM_CHART)/values.yaml \
		-f $(HELM_CHART)/values-staging.yaml \
		--set global.environment=staging \
		--wait \
		--timeout 15m

helm-deploy-prod: helm-deps
	helm upgrade --install $(HELM_RELEASE) $(HELM_CHART) \
		--namespace $(HELM_NAMESPACE) \
		--create-namespace \
		-f $(HELM_CHART)/values.yaml \
		-f $(HELM_CHART)/values-prod.yaml \
		--set global.environment=production \
		--wait \
		--timeout 20m

helm-uninstall:
	helm uninstall $(HELM_RELEASE) --namespace $(HELM_NAMESPACE)
