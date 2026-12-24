# NexaAI Workspace - Unified DevOps Infrastructure

> **Complete DevOps infrastructure for NexaAI Workspace** — A unified AI-powered workspace platform with FastAPI backend, React frontend, PostgreSQL with pgvector, and comprehensive CI/CD, monitoring, and deployment automation.

> Based on the [FastAPI Full-Stack Template](https://github.com/fastapi/full-stack-fastapi-template) by Sebastián Ramírez (MIT License), with modifications and additions by Dhananjay Kumar Singh. See [LICENSE](LICENSE).

![CI](https://github.com/Dhananjayrv/NexaAI-Workspace/actions/workflows/ci.yml/badge.svg)
![CD](https://github.com/Dhananjayrv/NexaAI-Workspace/actions/workflows/cd.yml/badge.svg)
![Security](https://github.com/Dhananjayrv/NexaAI-Workspace/actions/workflows/security.yml/badge.svg)
![Docker](https://github.com/Dhananjayrv/NexaAI-Workspace/actions/workflows/docker.yml/badge.svg)

---

## Overview

This repository contains the **complete DevOps infrastructure** for NexaAI Workspace, merging configurations from Repo A and Repo B into a unified, production-ready setup.

### Key Features

| Category | Technologies |
|----------|--------------|
| **Backend** | FastAPI, Python 3.12, uv, SQLAlchemy 2.0, Alembic |
| **Frontend** | React 19, Vite, TypeScript, TanStack Router, shadcn/ui |
| **Database** | PostgreSQL 16 + pgvector, 19 models, RLS |
| **Cache/Queue** | Redis 7, Celery, Flower |
| **Storage** | MinIO (S3-compatible) |
| **AI/ML** | Ollama (local), OpenAI, Anthropic, Google, Groq, Mistral, Cohere |
| **Proxy (Dev)** | Caddy (auto HTTPS) |
| **Proxy (Prod)** | Traefik (Let's Encrypt, mTLS) |
| **CI/CD** | GitHub Actions (CI, CD, Security, Migration, Dependabot) |
| **Monitoring** | Prometheus, Grafana, Loki, Alertmanager |
| **Container** | Multi-stage Docker, non-root, health checks |

---

## Architecture

```mermaid
graph TB
    subgraph Ingress["🌐 Ingress Layer"]
        Caddy["🔒 Caddy (Dev)\nAuto HTTPS · TLS Termination"]
        Traefik["🚦 Traefik (Prod)\nLet's Encrypt · mTLS · Dashboard"]
        Nginx["🖥️ Nginx (Frontend)\nStatic Assets · SPA Routing"]
    end

    subgraph AppLayer["⚙️ Application Layer"]
        Frontend["🎨 Frontend\nReact 19 · Vite · TypeScript\nTanStack Router · shadcn/ui"]
        Backend["🔧 Backend\nFastAPI · Python 3.12 · uv\nSQLAlchemy 2.0 · Alembic"]
    end

    subgraph DataLayer["💾 Data Layer"]
        Postgres[("PostgreSQL 16 + pgvector\n19 Models · RLS")]
        Redis[("Redis 7\nCache · Sessions · Celery Broker")]
        MinIO[("MinIO\nS3-Compatible Object Storage")]
        Ollama[("Ollama\nLocal LLM Inference")]
    end

    subgraph AsyncLayer["⚡ Async Layer"]
        Celery["👷 Celery Workers\nBackground Jobs"]
        Flower["🌻 Flower\nCelery Monitoring"]
    end

    subgraph Monitoring["📊 Monitoring (Production)"]
        Prometheus["📈 Prometheus\nMetrics Collection"]
        Grafana["📊 Grafana\nDashboards & Visualization"]
        Loki["📝 Loki\nLog Aggregation"]
        Alertmanager["🚨 Alertmanager\nAlert Routing"]
        TraefikDash["🌐 Traefik Dashboard"]
    end

    %% Connections
    Caddy --> Frontend
    Caddy --> Backend
    Traefik --> Frontend
    Traefik --> Backend
    Nginx --> Frontend

    Frontend --> Backend
    Backend --> Frontend

    Backend --> Postgres
    Backend --> Redis
    Backend --> MinIO
    Backend --> Ollama

    Backend --> Celery
    Celery --> Flower

    Prometheus --> Backend
    Prometheus --> Frontend
    Prometheus --> Postgres
    Prometheus --> Redis
    Prometheus --> Celery

    Grafana --> Prometheus
    Loki --> Backend
    Alertmanager --> Prometheus
    TraefikDash --> Traefik

    classDef ingress fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#f8fafc;
    classDef app fill:#0f172a,stroke:#f97316,stroke-width:2px,color:#f8fafc;
    classDef data fill:#0f172a,stroke:#22c55e,stroke-width:2px,color:#f8fafc;
    classDef async fill:#0f172a,stroke:#a855f7,stroke-width:2px,color:#f8fafc;
    classDef monitor fill:#0f172a,stroke:#ec4899,stroke-width:2px,color:#f8fafc;

    class Caddy,Traefik,Nginx ingress;
    class Frontend,Backend app;
    class Postgres,Redis,MinIO,Ollama data;
    class Celery,Flower async;
    class Prometheus,Grafana,Loki,Alertmanager,TraefikDash monitor;
```

---

## Quick Start

### Prerequisites

- Docker >= 24.0 & Docker Compose >= 2.20
- Git >= 2.40
- 16 GB RAM, 4+ CPU cores (development)
- GPU optional (for Ollama)

### 1. Clone & Configure

```bash
git clone https://github.com/Dhananjayrv/NexaAI-Workspace.git
cd NexaAI-Workspace

# Copy environment template
cp .env.example .env.development

# Start all services
docker compose up --build
```

### 2. Run Migrations

```bash
# In another terminal
docker compose -f docker-compose.migrate.yml run --rm migrate
```

### 3. Access Applications

| Service | URL |
|---------|-----|
| **Frontend** | https://localhost |
| **Backend API** | https://localhost/api |
| **API Docs** | https://localhost/docs |
| **Mailpit** | https://mailpit.localhost |
| **Adminer** | https://adminer.localhost |
| **MinIO Console** | https://minio.localhost |
| **Flower (Celery)** | https://flower.localhost |

---

## Services

### Core Services

| Service | Port | Description |
|---------|------|-------------|
| **Caddy** | 80, 443 | Dev reverse proxy with auto HTTPS |
| **Backend** | 8000 | FastAPI application |
| **Frontend** | 3000 | React + Vite dev server |
| **Worker** | - | Celery background jobs |
| **Flower** | 5555 | Celery monitoring |

### Data Services

| Service | Port | Description |
|---------|------|-------------|
| **PostgreSQL** | 5432 | Primary database with pgvector |
| **Redis** | 6379 | Cache, sessions, Celery broker |
| **MinIO** | 9000/9001 | S3-compatible object storage |
| **Ollama** | 11434 | Local LLM inference |

### Monitoring (Production)

| Service | Port | Description |
|---------|------|-------------|
| **Prometheus** | 9090 | Metrics collection |
| **Grafana** | 3000 | Dashboards & visualization |
| **Loki** | 3100 | Log aggregation |
| **Alertmanager** | 9093 | Alert routing |
| **Traefik** | 8080 | Reverse proxy dashboard |

---

## Configuration

### Environment Files

| File | Purpose | Committed |
|------|---------|-----------|
| `.env.example` | Template with all variables | ✅ |
| `.env.development` | Local development defaults | ✅ |
| `.env.production` | Production template (no secrets) | ❌ |

### Required Variables (Production)

```bash
# Application
PROJECT_NAME=NexaAI Workspace
SECRET_KEY=<64-char-random>
FASTAPI_ENV=production

# Database
POSTGRES_PASSWORD=<64-char-random>

# MinIO
MINIO_ROOT_PASSWORD=<64-char-random>

# Authentication
FIRST_SUPERUSER=admin@yourdomain.com
FIRST_SUPERUSER_PASSWORD=<64-char-random>

# Email
SMTP_HOST=smtp.sendgrid.net
SMTP_PASSWORD=<sendgrid-api-key>

# Domain
DOMAIN=yourdomain.com
ACME_EMAIL=admin@yourdomain.com

# Monitoring
GRAFANA_ADMIN_PASSWORD=<secure-password>
FLOWER_PASSWORD=<secure-password>
TRAEFIK_AUTH=<htpasswd-output>
```

### Generate Secrets

```bash
# All secrets (run each and save)
python -c "import secrets; print(secrets.token_urlsafe(32))"
# Or use the Makefile
make generate-secrets
```

---

## Development

### Using Makefile

```bash
# Start development environment
make dev

# Run tests
make test

# Lint code
make lint

# Format code
make format

# Run migrations
make migrate

# Seed demo data
make seed

# Create admin user
make admin

# View logs
make docker-logs

# Clean up
make clean
```

### Manual Commands

```bash
# Backend shell
docker compose exec backend bash

# Frontend shell
docker compose exec frontend sh

# Database shell
docker compose exec db psql -U nexaai -d nexaai

# Redis shell
docker compose exec redis redis-cli

# Run backend tests
docker compose exec backend uv run pytest -v

# Run frontend tests
docker compose exec frontend bunx playwright test
```

### Hot Reload

Both backend and frontend support hot reload via Docker Compose `develop.watch`:

- **Backend**: Code changes sync automatically, Python changes trigger restart
- **Frontend**: Vite HMR for instant updates

---

## Deployment

```mermaid
flowchart LR
    subgraph Staging["🚀 Staging Deployment"]
        PushMain["Push to main"]
        GHSecrets["Configure GitHub Secrets\nSTAGING_HOST, STAGING_USER, STAGING_SSH_KEY"]
        AutoDeploy["Auto-Deploy via CD Workflow"]
    end

    subgraph Production["🏭 Production Deployment"]
        Manual["Manual Trigger\nvia GitHub Actions"]
        ProdSecrets["Configure GitHub Secrets\nPRODUCTION_HOST, PRODUCTION_USER, PRODUCTION_SSH_KEY\n+ All Production Env Vars"]
        WorkflowRun["gh workflow run cd.yml -f environment=production"]
    end

    subgraph ManualDeploy["🔧 Manual Deployment"]
        Clone["git clone ... /opt/nexaai-production"]
        Config["cp .env.example .env.production\nvim .env.production"]
        Deploy["docker compose -f docker-compose.prod.yml pull\nmigrate → up -d"]
    end

    subgraph ZeroDowntime["⚡ Zero-Downtime"]
        Rolling["Rolling Updates\nparallelism: 1 · delay: 10s\norder: start-first"]
    end

    PushMain --> GHSecrets --> AutoDeploy
    Manual --> ProdSecrets --> WorkflowRun
    ManualDeploy --> Clone --> Config --> Deploy
    Deploy --> ZeroDowntime

    classDef staging fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#f8fafc;
    classDef prod fill:#0f172a,stroke:#ef4444,stroke-width:2px,color:#f8fafc;
    classDef manual fill:#0f172a,stroke:#f97316,stroke-width:2px,color:#f8fafc;
    classDef zero fill:#0f172a,stroke:#22c55e,stroke-width:2px,color:#f8fafc;

    class PushMain,GHSecrets,AutoDeploy staging;
    class Manual,ProdSecrets,WorkflowRun prod;
    class Clone,Config,Deploy manual;
    class Rolling zero;
```

### Staging Deployment

Automatic on push to `main`:

```bash
# Configure GitHub Secrets:
STAGING_HOST, STAGING_USER, STAGING_SSH_KEY
```

### Production Deployment

Manual trigger via GitHub Actions:

```bash
# Configure GitHub Secrets:
PRODUCTION_HOST, PRODUCTION_USER, PRODUCTION_SSH_KEY
# Plus all production environment variables

# Trigger deployment
gh workflow run cd.yml -f environment=production
```

### Manual Deployment

```bash
# On server
git clone https://github.com/Dhananjayrv/NexaAI-Workspace.git /opt/nexaai-production
cd /opt/nexaai-production

# Configure environment
cp .env.example .env.production
vim .env.production  # Fill in ALL values

# Deploy
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.migrate.yml run --rm migrate
docker compose -f docker-compose.prod.yml up -d
```

### Zero-Downtime Deployments

Production uses rolling updates:

```yaml
# docker-compose.prod.yml
deploy:
  update_config:
    parallelism: 1
    delay: 10s
    order: start-first
```

---

## Monitoring & Observability

### Grafana Dashboards

Pre-configured dashboards in `grafana/dashboards/`:

- **API Dashboard** — Request rates, latency, errors
- **Database Dashboard** — Connections, cache hit ratio, query performance
- **AI/ML Dashboard** — LLM usage, token costs, latency
- **Business Dashboard** — Users, revenue, engagement

### Access

```bash
# Development
https://grafana.localhost

# Production
https://grafana.yourdomain.com
```

### Default Credentials

- **Username**: `admin`
- **Password**: `GRAFANA_ADMIN_PASSWORD` (from environment)

### Key Metrics

```promql
# Service health
up{job=~"backend|frontend|worker|postgresql|redis"}

# Error rate
sum(rate(http_requests_total{status=~"5.."}[5m])) / sum(rate(http_requests_total[5m]))

# Latency (p95)
histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))

# Database connections
pg_stat_activity_count / pg_settings_max_connections
```

### Log Aggregation

Loki collects logs from all services:

```bash
# Query examples in Grafana
{service="backend"} |= "error"
{service="worker"} | json | level="ERROR"
```

### Alerting

Alertmanager routes alerts:

| Severity | Channels |
|----------|----------|
| **Critical** | PagerDuty, Slack #alerts-critical, Email |
| **Warning** | Slack #alerts-warning, Email |
| **AI/ML** | Slack #alerts-ai |
| **Database** | Slack #alerts-database |

---

## Security

### Implemented Security Measures

| Layer | Implementation |
|-------|----------------|
| **Network** | Private Docker networks, minimal port exposure |
| **Transport** | TLS 1.2+ everywhere, HSTS, mTLS (prod) |
| **Application** | Security headers, CSP, rate limiting, CORS |
| **Authentication** | JWT, bcrypt/argon2, TOTP, OAuth2 |
| **Authorization** | RBAC, RLS, resource-level permissions |
| **Secrets** | Environment variables, Docker secrets, no hardcoded secrets |
| **Scanning** | SAST (Bandit, Semgrep), SCA (pip-audit, npm audit), Secrets (TruffleHog), Container (Trivy) |

### Security Headers

```nginx
X-Frame-Options: SAMEORIGIN
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block
Referrer-Policy: strict-origin-when-cross-origin
Content-Security-Policy: default-src 'self'; ...
Permissions-Policy: geolocation=(), microphone=(), camera=()
```

### Rate Limiting

```yaml
# API: 100 req/s burst 200
# Auth: 10 req/s burst 20
# Upload: 5 req/s burst 10
```

### Vulnerability Scanning

Automated in CI/CD:

```bash
# SAST
bandit -r backend/
semgrep --config=auto backend/ frontend/

# SCA
pip-audit -r backend/requirements.txt
npm audit

# Secrets
trufflehog .

# Containers
trivy image nexaai-backend:latest
```

---

## Backup & Restore

```mermaid
flowchart LR
    subgraph Automated["🤖 Automated Backups"]
        PG["PostgreSQL\nDaily pg_dump + WAL Archiving"]
        Redis["Redis\nDaily RDB + AOF"]
        MinIO["MinIO\nDaily mc mirror"]
        Config["Config\nGit + Sealed Secrets"]
    end

    subgraph Retention["📦 Retention Tiers"]
        Hot["Hot\nSSD · 7 days"]
        Warm["Warm\nHDD · 30 days"]
        Cold["Cold\nGlacier · 1 year"]
        Frozen["Frozen\nDeep Archive · 7 years"]
    end

    subgraph Manual["🔧 Manual Commands"]
        Backup["make backup"]
        Restore["make restore DATE=20240115_020000"]
        FullRestore["make full-restore DATE=20240115_020000"]
        Verify["make verify"]
    end

    Automated --> Retention
    Retention --> Manual

    classDef auto fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#f8fafc;
    classDef retention fill:#0f172a,stroke:#f97316,stroke-width:2px,color:#f8fafc;
    classDef manual fill:#0f172a,stroke:#22c55e,stroke-width:2px,color:#f8fafc;

    class PG,Redis,MinIO,Config auto;
    class Hot,Warm,Cold,Frozen retention;
    class Backup,Restore,FullRestore,Verify manual;
```

### Automated Backups

- **PostgreSQL**: Daily `pg_dump` + continuous WAL archiving
- **Redis**: Daily RDB + AOF
- **MinIO**: Daily `mc mirror`
- **Config**: Git + sealed secrets

### Retention

| Tier | Storage | Retention |
|------|---------|-----------|
| Hot | SSD | 7 days |
| Warm | HDD | 30 days |
| Cold | Glacier | 1 year |
| Frozen | Deep Archive | 7 years |

### Manual Commands

```bash
# Backup database
make backup

# Restore database
make restore DATE=20240115_020000

# Full system restore
make full-restore DATE=20240115_020000

# Verify data integrity
make verify
```

### Disaster Recovery

See [BACKUP_RESTORE.md](BACKUP_RESTORE.md) for detailed procedures.

---

## Documentation

| Document | Description |
|----------|-------------|
| [DEPLOYMENT.md](DEPLOYMENT.md) | Complete deployment guide |
| [BACKUP_RESTORE.md](BACKUP_RESTORE.md) | Backup & restore procedures |
| [UPGRADE.md](UPGRADE.md) | Upgrade & migration guide |
| [RUNBOOKS/](RUNBOOKS/) | Incident response runbooks |

### Runbooks

- [Database Down](RUNBOOKS/database-down.md)
- [High Error Rate](RUNBOOKS/high-error-rate.md)

---

## Scripts

Located in `scripts/`:

| Script | Purpose |
|--------|---------|
| `dev.py` | Local development orchestrator |
| `seed_demo.py` | Demo data seeding |
| `bootstrap_admin.py` | Initial admin creation |
| `backup_db.sh` | Database backup |
| `restore_db.sh` | Database restore |
| `full_restore.sh` | Full system restore |
| `run_migrations.py` | Migration runner |
| `verify_data.py` | Data integrity check |
| `smoke_tests.sh` | Post-deployment validation |
| `api_smoke_tests.sh` | API endpoint tests |
| `frontend_smoke_tests.sh` | Frontend tests |
| `post_upgrade_validation.sh` | Post-upgrade checks |
| `rollback.sh` | Version rollback |

---

## CI/CD Pipelines

### Workflows in `.github/workflows/`

| Workflow | Trigger | Purpose |
|----------|---------|---------|
| `ci.yml` | Push/PR | Lint, type-check, test, build |
| `cd.yml` | Push/main, manual | Build, push, deploy |
| `security.yml` | Push/PR, weekly | SAST, SCA, secret scan, container scan |
| `migration.yml` | Push/PR, daily | Migration drift check, auto-merge |
| `dependabot.yml` | Weekly | Automated dependency updates |

### Branch Protection

- `main` requires: CI pass, code review, up-to-date
- Auto-merge for Dependabot PRs (if no drift)

---

## Versioning

### Semantic Versioning

```
MAJOR.MINOR.PATCH (e.g., 2.1.3)

MAJOR: Breaking changes
MINOR: New features (backward compatible)
PATCH: Bug fixes (backward compatible)
```

### Release Process

```bash
# Bump version
make bump-version TYPE=patch|minor|major

# Creates tag and pushes
# Triggers CD workflow
# Creates GitHub Release
```

---

## Support

For issues, questions, or contributions:

- **GitHub Issues**: https://github.com/Dhananjayrv/NexaAI-Workspace/issues
- **Email**: kdhananjay444@gmail.com
- **LinkedIn**: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/
- **GitHub**: https://github.com/Dhananjayrv

---

*Built with ❤️ by Dhananjay Kumar Singh*  
*Last updated: 2026*
