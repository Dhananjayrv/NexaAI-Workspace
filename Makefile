# ==============================================================================
# Makefile for NexaAI Workspace
# ==============================================================================
# Convenience commands for development, testing, and deployment
# ==============================================================================

.PHONY: help dev build test lint format migrate seed admin clean \
        docker-dev docker-prod docker-migrate docker-logs \
        backup restore verify rollback deploy-staging deploy-prod \
        check-version bump-version release

# Default target
help:
	@echo "NexaAI Workspace - Available Commands"
	@echo ""
	@echo "Development:"
	@echo "  make dev              Start development environment with hot reload"
	@echo "  make build            Build all Docker images"
	@echo "  make test             Run all tests"
	@echo "  make lint             Run linters (ruff, biome)"
	@echo "  make format           Format code (ruff, biome)"
	@echo "  make migrate          Run database migrations"
	@echo "  make seed             Seed demo data"
	@echo "  make admin            Create admin user"
	@echo "  make clean            Clean up Docker resources"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-dev       Start development stack"
	@echo "  make docker-prod      Start production stack"
	@echo "  make docker-migrate   Run migrations via Docker"
	@echo "  make docker-logs      View Docker logs"
	@echo ""
	@echo "Backup & Restore:"
	@echo "  make backup           Backup database"
	@echo "  make restore          Restore database (specify DATE=YYYYMMDD_HHMMSS)"
	@echo "  make verify           Verify data integrity"
	@echo "  make rollback         Rollback to previous version (VERSION=v1.2.3)"
	@echo ""
	@echo "Deployment:"
	@echo "  make deploy-staging   Deploy to staging"
	@echo "  make deploy-prod      Deploy to production"
	@echo ""
	@echo "Version Management:"
	@echo "  make check-version    Show current version"
	@echo "  make bump-version     Bump version (TYPE=patch|minor|major)"
	@echo "  make release          Create release"

# Development Commands
dev:
	python scripts/dev.py start --follow

build:
	docker compose -f docker-compose.yml build

test:
	# Backend tests
	docker compose -f docker-compose.yml exec -T backend uv run pytest -v
	# Frontend tests
	docker compose -f docker-compose.yml exec -T frontend bunx playwright test

lint:
	# Python linting
	docker compose -f docker-compose.yml exec -T backend uv run ruff check .
	docker compose -f docker-compose.yml exec -T backend uv run mypy .
	# Frontend linting
	docker compose -f docker-compose.yml exec -T frontend bun run lint

format:
	# Python formatting
	docker compose -f docker-compose.yml exec -T backend uv run ruff format .
	docker compose -f docker-compose.yml exec -T backend uv run ruff check . --fix
	# Frontend formatting
	docker compose -f docker-compose.yml exec -T frontend bun run lint

migrate:
	python scripts/run_migrations.py

seed:
	docker compose -f docker-compose.yml exec -T backend python scripts/seed_demo.py

admin:
	docker compose -f docker-compose.yml exec -T backend python scripts/bootstrap_admin.py

clean:
	docker compose -f docker-compose.yml down -v --remove-orphans
	docker system prune -f

# Docker Commands
docker-dev:
	docker compose -f docker-compose.yml up --build -d
	@echo "Waiting for services..."
	@sleep 10
	@make migrate
	@echo ""
	@echo "Development environment ready!"
	@echo "Frontend: https://localhost"
	@echo "Backend:  https://localhost/api"
	@echo "API Docs: https://localhost/docs"

docker-prod:
	docker compose -f docker-compose.prod.yml pull
	docker compose -f docker-compose.migrate.yml run --rm migrate
	docker compose -f docker-compose.prod.yml up -d --remove-orphans

docker-migrate:
	docker compose -f docker-compose.migrate.yml run --rm migrate

docker-logs:
	docker compose -f docker-compose.yml logs -f

docker-logs-backend:
	docker compose -f docker-compose.yml logs -f backend

docker-logs-frontend:
	docker compose -f docker-compose.yml logs -f frontend

docker-ps:
	docker compose -f docker-compose.yml ps

docker-shell-backend:
	docker compose -f docker-compose.yml exec backend bash

docker-shell-frontend:
	docker compose -f docker-compose.yml exec frontend sh

docker-shell-db:
	docker compose -f docker-compose.yml exec db psql -U nexaai -d nexaai

docker-shell-redis:
	docker compose -f docker-compose.yml exec redis redis-cli

# Backup & Restore
backup:
	./scripts/backup_db.sh --upload-s3 --s3-bucket nexaai-backups-prod

restore:
	@if [ -z "$(DATE)" ]; then \
		echo "Usage: make restore DATE=YYYYMMDD_HHMMSS"; \
		exit 1; \
	fi
	./scripts/restore_db.sh ./backups/nexaai_$(DATE).dump --clean

verify:
	./scripts/verify_data.py

rollback:
	@if [ -z "$(VERSION)" ]; then \
		echo "Usage: make rollback VERSION=v1.2.3"; \
		exit 1; \
	fi
	./scripts/rollback.sh $(VERSION)

full-restore:
	@if [ -z "$(DATE)" ]; then \
		echo "Usage: make full-restore DATE=YYYYMMDD_HHMMSS"; \
		exit 1; \
	fi
	./scripts/full_restore.sh $(DATE)

# Deployment
deploy-staging:
	@echo "Deploying to staging..."
	git push origin main

deploy-prod:
	@echo "Deploying to production..."
	gh workflow run cd.yml -f environment=production

# Version Management
check-version:
	@git describe --tags --abbrev=0 2>/dev/null || echo "No tags found"

bump-version:
	@if [ -z "$(TYPE)" ]; then \
		echo "Usage: make bump-version TYPE=patch|minor|major"; \
		exit 1; \
	fi
	@CURRENT=$$(git describe --tags --abbrev=0 2>/dev/null | sed 's/^v//' || echo "0.0.0"); \
	IFS='.' read -r MAJOR MINOR PATCH <<< "$$CURRENT"; \
	case $(TYPE) in \
		patch) PATCH=$$((PATCH + 1)) ;; \
		minor) MINOR=$$((MINOR + 1)); PATCH=0 ;; \
		major) MAJOR=$$((MAJOR + 1)); MINOR=0; PATCH=0 ;; \
		*) echo "Invalid TYPE: $(TYPE)"; exit 1 ;; \
	esac; \
	NEW_VERSION="v$$MAJOR.$$MINOR.$$PATCH"; \
	echo "Bumping version from $$CURRENT to $$NEW_VERSION"; \
	git tag -a $$NEW_VERSION -m "Release $$NEW_VERSION"; \
	git push origin $$NEW_VERSION

release:
	@CURRENT=$$(git describe --tags --abbrev=0 2>/dev/null || echo "v0.0.0"); \
	echo "Creating release for $$CURRENT"; \
	gh release create $$CURRENT --generate-notes

# Utility Commands
check-deps:
	@command -v docker >/dev/null 2>&1 || { echo "Docker not installed"; exit 1; }
	@command -v docker compose >/dev/null 2>&1 || { echo "Docker Compose not installed"; exit 1; }
	@command -v git >/dev/null 2>&1 || { echo "Git not installed"; exit 1; }
	@command -v python3 >/dev/null 2>&1 || { echo "Python 3 not installed"; exit 1; }
	@echo "All dependencies installed"

generate-secrets:
	@echo "Generating secure secrets..."
	@echo "SECRET_KEY: $$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
	@echo "POSTGRES_PASSWORD: $$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
	@echo "MINIO_ROOT_PASSWORD: $$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
	@echo "FIRST_SUPERUSER_PASSWORD: $$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
	@echo "GRAFANA_ADMIN_PASSWORD: $$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
	@echo "FLOWER_PASSWORD: $$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
	@echo "TRAEFIK_AUTH: $$(docker run --rm httpd:alpine htpasswd -nbB admin $$(python3 -c 'import secrets; print(secrets.token_urlsafe(16))'))"

health-check:
	@curl -sf https://localhost/health/live && echo "Live: OK" || echo "Live: FAILED"
	@curl -sf https://localhost/health/ready && echo "Ready: OK" || echo "Ready: FAILED"
	@curl -sf https://localhost/api/v1/utils/health-check/ && echo "API: OK" || echo "API: FAILED"

# CI Commands (used in GitHub Actions)
ci-lint:
	uv run ruff check backend/
	uv run ruff format backend/ --check
	uv run mypy backend/
	cd frontend && bun run lint

ci-test:
	uv run pytest backend/ --cov=app --cov-report=xml
	cd frontend && bunx playwright test

ci-build:
	docker build -f backend/Dockerfile -t nexaai-backend:test --target production .
	docker build -f frontend/Dockerfile -t nexaai-frontend:test --target production .
	docker build -f backend/Dockerfile.worker -t nexaai-worker:test --target production .

ci-security:
	uv run pip-audit -r backend/requirements.txt
	cd frontend && bunx npm audit
	uv run bandit -r backend/
	bunx semgrep --config=auto backend/
	bunx semgrep --config=auto frontend/

# Documentation
docs-serve:
	@echo "Starting docs server..."
	@echo "Docs available at http://localhost:8000"

# Database utilities
db-shell:
	docker compose -f docker-compose.yml exec db psql -U nexaai -d nexaai

db-dump:
	docker compose -f docker-compose.yml exec db pg_dump -U nexaai nexaai > dump_$(shell date +%Y%m%d_%H%M%S).sql

db-vacuum:
	docker compose -f docker-compose.yml exec db psql -U nexaai -d nexaai -c "VACUUM ANALYZE;"

db-reindex:
	docker compose -f docker-compose.yml exec db psql -U nexaai -d nexaai -c "REINDEX DATABASE nexaai;"

# Monitoring
prometheus-query:
	@if [ -z "$(QUERY)" ]; then echo "Usage: make prometheus-query QUERY='up'"; exit 1; fi
	@curl -sf "http://prometheus:9090/api/v1/query?query=$(QUERY)" | jq .

grafana-dashboards:
	@echo "Available Grafana dashboards:"
	@ls -la grafana/dashboards/

# Cleanup
clean-all:
	docker compose -f docker-compose.yml down -v --remove-orphans
	docker compose -f docker-compose.prod.yml down -v --remove-orphans
	docker system prune -af --volumes
	rm -rf backups/*
	rm -rf .pytest_cache
	rm -rf htmlcov
	rm -rf frontend/node_modules
	rm -rf frontend/dist
	rm -rf backend/.venv
	@echo "Complete cleanup done"