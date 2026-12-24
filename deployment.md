# ==============================================================================
# NexaAI Workspace - Deployment Guide
# ==============================================================================
# Comprehensive deployment documentation for local, staging, and production
# environments.
#
# Contact: kdhananjay444@gmail.com
# GitHub: https://github.com/Dhananjayrv
# LinkedIn: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/
# ==============================================================================

---

## Table of Contents

1. [Overview](#overview)
2. [Prerequisites](#prerequisites)
3. [Local Development](#local-development)
4. [Staging Deployment](#staging-deployment)
5. [Production Deployment](#production-deployment)
6. [Configuration Management](#configuration-management)
7. [Database Migrations](#database-migrations)
8. [Monitoring & Observability](#monitoring--observability)
9. [Troubleshooting](#troubleshooting)
10. [Rollback Procedures](#rollback-procedures)

---

## Overview

NexaAI Workspace is a full-stack AI-powered workspace platform consisting of:

- **Backend**: FastAPI (Python 3.12) with 13 route modules, AI services, pgvector
- **Frontend**: React 19 + Vite + shadcn/ui + TanStack Router
- **Database**: PostgreSQL 16 with pgvector, 19 models, RLS, Alembic migrations
- **Cache/Queue**: Redis 7 for caching, sessions, and Celery broker
- **Storage**: MinIO for S3-compatible object storage
- **AI/ML**: Ollama for local LLM inference, multiple external providers
- **Proxy**: Caddy (dev) / Traefik (prod) for HTTPS and routing
- **Monitoring**: Prometheus, Grafana, Loki, Alertmanager

### Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Client    │────▶│  Caddy/     │────▶│  Backend    │
│  (Browser)  │     │  Traefik    │     │  (FastAPI)  │
└─────────────┘     └─────────────┘     └──────┬──────┘
                                               │
                    ┌─────────────┐             │
                    │   MinIO     │◀────────────┤
                    │  (Storage)  │             │
                    └─────────────┘             │
                                               ▼
                    ┌─────────────┐     ┌─────────────┐
                    │   Redis     │◀───▶│   Celery    │
                    │  (Cache/    │     │  Workers    │
                    │   Queue)    │     └─────────────┘
                    └─────────────┘
                           │
                           ▼
                    ┌─────────────┐
                    │ PostgreSQL  │
                    │  + pgvector │
                    └─────────────┘
                           │
                           ▼
                    ┌─────────────┐
                    │   Ollama    │
                    │  (Local     │
                    │   LLM)      │
                    └─────────────┘
```

---

## Prerequisites

### System Requirements

| Component | Development | Staging | Production |
|-----------|-------------|---------|------------|
| CPU | 4+ cores | 8+ cores | 16+ cores |
| RAM | 16 GB | 32 GB | 64 GB |
| Disk | 50 GB SSD | 100 GB SSD | 500 GB SSD |
| GPU | Optional | Recommended | Required for LLMs |

### Software Dependencies

- **Docker** >= 24.0
- **Docker Compose** >= 2.20
- **Git** >= 2.40
- **Make** (optional, for convenience commands)

### External Services (Production)

- **Domain name** with DNS control
- **SMTP provider** (SendGrid, AWS SES, etc.)
- **Stripe account** (for billing)
- **Sentry account** (optional, for error tracking)
- **Cloud provider** (AWS, GCP, Azure, DigitalOcean, etc.)

---

## Local Development

### Quick Start

```bash
# 1. Clone repository
git clone https://github.com/Dhananjayrv/NexaAI-Workspace.git
cd NexaAI-Workspace

# 2. Copy environment template
cp .env.example .env.development

# 3. Start all services
docker compose up --build

# 4. Run migrations (in another terminal)
docker compose -f docker-compose.migrate.yml run --rm migrate

# 5. Access applications
# Frontend: https://localhost
# Backend API: https://localhost/api
# API Docs: https://localhost/docs
# Mailpit: https://mailpit.localhost
# Adminer: https://adminer.localhost
# MinIO Console: https://minio.localhost
# Flower: https://flower.localhost
```

### Development Workflow

```bash
# Start with hot reload
docker compose up --build

# View logs
docker compose logs -f backend
docker compose logs -f frontend

# Run backend tests
docker compose exec backend uv run pytest

# Run frontend tests
docker compose exec frontend bunx playwright test

# Run linting
docker compose exec backend uv run ruff check .
docker compose exec frontend bun run lint

# Type checking
docker compose exec backend uv run mypy .
docker compose exec frontend bun run tsc --noEmit

# Database shell
docker compose exec db psql -U nexaai -d nexaai

# Redis shell
docker compose exec redis redis-cli

# MinIO client
docker compose exec minio mc alias set local http://localhost:9000 minioadmin password
```

### Useful Commands

```bash
# Reset everything
docker compose down -v
docker compose up --build

# Rebuild specific service
docker compose build backend
docker compose up -d backend

# Run migrations only
docker compose -f docker-compose.migrate.yml run --rm migrate

# Seed demo data
docker compose exec backend python scripts/seed_demo.py

# Create admin user
docker compose exec backend python scripts/bootstrap_admin.py
```

### IDE Integration

#### VS Code

Install recommended extensions:
- Docker
- Python (with Pylance)
- TypeScript/JavaScript
- ESLint
- Biome
- Tailwind CSS IntelliSense

Configure `.vscode/settings.json`:
```json
{
  "python.defaultInterpreterPath": "/app/backend/.venv/bin/python",
  "python.linting.ruffEnabled": true,
  "python.formatting.provider": "ruff",
  "editor.formatOnSave": true,
  "editor.codeActionsOnSave": {
    "source.fixAll.ruff": "explicit",
    "source.organizeImports.ruff": "explicit"
  }
}
```

---

## Staging Deployment

### Infrastructure Setup

1. **Provision server** (4 vCPU, 16 GB RAM, 100 GB SSD)
2. **Install Docker & Docker Compose**
3. **Configure DNS**: `staging.yourdomain.com` → Server IP
4. **Set up firewall**: Allow 80, 443, 22 (SSH)

### Deployment Steps

```bash
# 1. Clone repository on server
git clone https://github.com/Dhananjayrv/NexaAI-Workspace.git /opt/nexaai-staging
cd /opt/nexaai-staging

# 2. Configure environment
cp .env.example .env.production
# Edit .env.production with staging values
vim .env.production

# 3. Generate secrets
# Run these commands and save outputs:
python -c "import secrets; print(secrets.token_urlsafe(32))"  # POSTGRES_PASSWORD
python -c "import secrets; print(secrets.token_urlsafe(32))"  # SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(32))"  # FIRST_SUPERUSER_PASSWORD
python -c "import secrets; print(secrets.token_urlsafe(32))"  # MINIO_ROOT_PASSWORD

# 4. Deploy
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.migrate.yml run --rm migrate
docker compose -f docker-compose.prod.yml up -d

# 5. Verify deployment
curl -f https://staging.yourdomain.com/health/live
curl -f https://staging.yourdomain.com/api/v1/utils/health-check/
```

### Staging-Specific Configuration

```bash
# .env.production for staging
DOMAIN=staging.yourdomain.com
FASTAPI_ENV=production
LOG_LEVEL=INFO
SENTRY_DSN=  # Optional: separate Sentry project for staging
ACME_EMAIL=admin@yourdomain.com
```

### GitHub Actions Deployment

The `cd.yml` workflow automatically deploys to staging on push to `main`:

1. Add repository secrets:
   - `STAGING_HOST`: Server IP/hostname
   - `STAGING_USER`: SSH username
   - `STAGING_SSH_KEY`: Private SSH key

2. Push to main triggers automatic staging deployment

---

## Production Deployment

### Infrastructure Requirements

#### Minimum Production Specs

| Service | CPU | Memory | Disk |
|---------|-----|--------|------|
| Database | 4 vCPU | 16 GB | 200 GB SSD |
| Redis | 2 vCPU | 4 GB | 20 GB SSD |
| Backend (x2) | 4 vCPU | 8 GB | 20 GB SSD |
| Frontend | 1 vCPU | 1 GB | 10 GB SSD |
| Workers (x2) | 4 vCPU | 8 GB | 20 GB SSD |
| Proxy | 1 vCPU | 1 GB | 10 GB SSD |
| Monitoring | 2 vCPU | 4 GB | 50 GB SSD |

#### High Availability Setup

```
                    ┌─────────────┐
                    │  Load       │
                    │  Balancer   │
                    └──────┬──────┘
                           │
          ┌────────────────┼────────────────┐
          ▼                ▼                ▼
    ┌──────────┐     ┌──────────┐     ┌──────────┐
    │ Backend 1│     │ Backend 2│     │ Backend 3│
    └────┬─────┘     └────┬─────┘     └────┬─────┘
         │                │                │
         └────────────────┼────────────────┘
                          ▼
                   ┌──────────────┐
                   │  PostgreSQL  │
                   │   (Primary)  │
                   └──────┬───────┘
                          │
                   ┌──────┴───────┐
                   │  PostgreSQL  │
                   │  (Replica)   │
                   └──────────────┘
```

### Production Deployment Steps

#### 1. Server Preparation

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Configure firewall
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

# Create deployment user
sudo adduser deploy
sudo usermod -aG docker deploy
```

#### 2. SSL Certificates (Let's Encrypt)

Traefik handles this automatically with the `ACME_EMAIL` environment variable.

#### 3. Deploy Application

```bash
# Switch to deploy user
sudo su - deploy

# Clone repository
git clone https://github.com/Dhananjayrv/NexaAI-Workspace.git /opt/nexaai-production
cd /opt/nexaai-production

# Configure environment
cp .env.example .env.production
vim .env.production  # Fill in ALL required values

# Generate Traefik auth
docker run --rm httpd:alpine htpasswd -nbB admin "secure-password"

# Deploy
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.migrate.yml run --rm migrate
docker compose -f docker-compose.prod.yml up -d

# Verify
curl -f https://yourdomain.com/health/live
curl -f https://yourdomain.com/api/v1/utils/health-check/
```

#### 4. Post-Deployment Verification

```bash
# Check all services healthy
docker compose -f docker-compose.prod.yml ps

# Check logs
docker compose -f docker-compose.prod.yml logs -f backend
docker compose -f docker-compose.prod.yml logs -f frontend
docker compose -f docker-compose.prod.yml logs -f worker

# Test critical paths
curl -f https://yourdomain.com/
curl -f https://yourdomain.com/api/v1/utils/health-check/
curl -f https://yourdomain.com/health/ready

# Verify SSL
curl -vI https://yourdomain.com/ 2>&1 | grep -i "SSL\|TLS\|certificate"
```

### GitHub Actions Production Deployment

1. Configure repository secrets:
   - `PRODUCTION_HOST`
   - `PRODUCTION_USER`
   - `PRODUCTION_SSH_KEY`
   - All production environment variables as secrets

2. Manual trigger via GitHub Actions UI:
   - Go to Actions → CD → Run workflow
   - Select "production" environment

---

## Configuration Management

### Environment Files

| File | Purpose | Committed? |
|------|---------|------------|
| `.env.example` | Template with all variables | Yes |
| `.env.development` | Local development defaults | Yes |
| `.env.production` | Production template (no secrets) | No |

### Required Variables (Production)

```bash
# Application
PROJECT_NAME=NexaAI Workspace
FASTAPI_ENV=production
SECRET_KEY=<64-char-random>
BUILD_VERSION=1.0.0

# Database
POSTGRES_USER=nexaai
POSTGRES_PASSWORD=<64-char-random>
POSTGRES_DB=nexaai

# Redis
REDIS_URL=redis://redis:6379/0

# MinIO
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=<64-char-random>
MINIO_BUCKET=nexaai

# Authentication
FIRST_SUPERUSER=admin@yourdomain.com
FIRST_SUPERUSER_PASSWORD=<64-char-random>
CORS_ORIGINS=["https://yourdomain.com"]

# Email
SMTP_HOST=smtp.sendgrid.net
SMTP_PORT=587
SMTP_TLS=true
SMTP_USER=apikey
SMTP_PASSWORD=<sendgrid-api-key>
EMAILS_FROM_EMAIL=noreply@yourdomain.com

# AI
OLLAMA_BASE_URL=http://host.docker.internal:11434
LLM_MODEL=gemma3

# Domain
DOMAIN=yourdomain.com
FRONTEND_HOST=https://yourdomain.com
VITE_API_URL=https://yourdomain.com
VITE_WS_URL=wss://yourdomain.com
ACME_EMAIL=admin@yourdomain.com

# Monitoring
SENTRY_DSN=<sentry-dsn>
GRAFANA_ADMIN_PASSWORD=<secure-password>
FLOWER_PASSWORD=<secure-password>
TRAEFIK_AUTH=<htpasswd-output>
```

### Secret Generation Commands

```bash
# All secrets (run each and save)
python -c "import secrets; print(secrets.token_urlsafe(32))"
# Or use openssl:
openssl rand -base64 32
```

---

## Database Migrations

### Running Migrations

```bash
# Development
docker compose exec backend uv run alembic upgrade head

# Production (via migration compose)
docker compose -f docker-compose.migrate.yml run --rm migrate

# Manual on production server
docker compose -f docker-compose.prod.yml exec backend uv run alembic upgrade head
```

### Creating Migrations

```bash
# Auto-generate from model changes
docker compose exec backend uv run alembic revision --autogenerate -m "description"

# Manual migration
docker compose exec backend uv run alembic revision -m "description"
```

### Migration Safety

```bash
# Check current revision
docker compose exec backend uv run alembic current

# Show history
docker compose exec backend uv run alembic history

# Show pending changes (drift detection)
docker compose exec backend uv run alembic revision --autogenerate -m "check_drift" --head=head
# If files generated, drift exists!
```

### Rollback Migrations

```bash
# Rollback one revision
docker compose exec backend uv run alembic downgrade -1

# Rollback to specific revision
docker compose exec backend uv run alembic downgrade <revision>

# Rollback to base
docker compose exec backend uv run alembic downgrade base
```

---

## Monitoring & Observability

### Accessing Dashboards

| Service | URL | Credentials |
|---------|-----|-------------|
| Grafana | https://grafana.yourdomain.com | admin / GRAFANA_ADMIN_PASSWORD |
| Prometheus | https://prometheus.yourdomain.com | - |
| Alertmanager | https://alertmanager.yourdomain.com | - |
| Loki | https://loki.yourdomain.com | - |
| Traefik | https://traefik.yourdomain.com | admin / TRAEFIK_AUTH |

### Key Dashboards

1. **API Dashboard** - Request rates, latency, errors
2. **Database Dashboard** - Connections, cache hit ratio, query performance
3. **AI/ML Dashboard** - LLM usage, token costs, latency
4. **Business Dashboard** - Users, revenue, engagement

### Log Aggregation

```bash
# View logs in Loki via Grafana
# Query examples:
{service="backend"} |= "error"
{service="worker"} | json | level="ERROR"
{service="frontend"} |= "failed"
```

### Alerting

Critical alerts route to:
- PagerDuty (if configured)
- Slack #alerts-critical
- Email

Warning alerts route to:
- Slack #alerts-warning
- Email

---

## Troubleshooting

### Common Issues

#### Backend Won't Start

```bash
# Check logs
docker compose logs backend

# Common causes:
# 1. Database not ready - check db health
# 2. Migration failed - run migrations manually
# 3. Config error - check environment variables
# 4. Port conflict - ensure 8000 not in use
```

#### Frontend Build Fails

```bash
# Check build logs
docker compose logs frontend

# Common causes:
# 1. TypeScript errors - run type check locally
# 2. Missing dependencies - check package.json
# 3. Memory issues - increase Docker memory limit
```

#### Database Connection Issues

```bash
# Test connectivity
docker compose exec backend python -c "
import asyncpg
import asyncio
async def test():
    conn = await asyncpg.connect('postgresql://nexaai:pass@db:5432/nexaai')
    print(await conn.fetchval('SELECT 1'))
    await conn.close()
asyncio.run(test())
"

# Check pgvector extension
docker compose exec db psql -U nexaai -d nexaai -c "SELECT * FROM pg_extension WHERE extname='vector';"
```

#### Redis Connection Issues

```bash
# Test connectivity
docker compose exec backend python -c "
import redis
r = redis.from_url('redis://redis:6379/0')
print(r.ping())
"
```

#### Ollama Not Responding

```bash
# Check Ollama logs
docker compose logs ollama

# Test API
curl http://localhost:11434/api/tags

# Pull model if missing
docker compose exec ollama ollama pull gemma3
```

#### High Memory Usage

```bash
# Check container stats
docker stats

# Check for memory leaks in backend
docker compose exec backend python -c "
import tracemalloc
tracemalloc.start()
# ... your code ...
snapshot = tracemalloc.take_snapshot()
top_stats = snapshot.statistics('lineno')
for stat in top_stats[:10]:
    print(stat)
"
```

### Health Check Endpoints

```bash
# Liveness (basic)
curl https://yourdomain.com/health/live

# Readiness (dependencies)
curl https://yourdomain.com/health/ready

# Detailed health
curl https://yourdomain.com/api/v1/utils/health-check/
```

---

## Rollback Procedures

### Application Rollback

```bash
# 1. List available images
docker images ghcr.io/yourorg/nexaai-workspace/backend

# 2. Tag previous version
docker tag ghcr.io/yourorg/nexaai-workspace/backend:previous \
         ghcr.io/yourorg/nexaai-workspace/backend:rollback

# 3. Update docker-compose.prod.yml to use rollback tag
# Or use docker compose with override:
docker compose -f docker-compose.prod.yml \
  -f docker-compose.rollback.yml up -d

# 4. Verify
curl -f https://yourdomain.com/health/ready
```

### Database Rollback

```bash
# 1. Restore from backup (see BACKUP_RESTORE.md)
./scripts/restore_db.sh backup_20240115_020000.sql.gz

# 2. Rollback migrations if needed
docker compose exec backend uv run alembic downgrade -1

# 3. Verify data integrity
docker compose exec backend python scripts/verify_data.py
```

### Full System Rollback

```bash
# 1. Stop current deployment
docker compose -f docker-compose.prod.yml down

# 2. Restore database from backup
./scripts/restore_db.sh latest_backup.sql.gz

# 3. Restore MinIO data (if needed)
# Restore from MinIO backup

# 4. Deploy previous version
git checkout v1.2.3  # Previous tag
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.migrate.yml run --rm migrate
docker compose -f docker-compose.prod.yml up -d
```

---

## Maintenance Windows

### Scheduled Maintenance

| Task | Frequency | Window |
|------|-----------|--------|
| Database vacuum | Weekly | Sunday 03:00 UTC |
| Log rotation | Daily | 00:00 UTC |
| Certificate renewal | Automatic | - |
| Security updates | Monthly | First Saturday |
| Dependency updates | Weekly | Monday (via Dependabot) |

### Zero-Downtime Deployments

The production setup supports rolling updates:

```bash
# Deploy new version with zero downtime
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d --remove-orphans

# Monitor rollout
watch docker compose -f docker-compose.prod.yml ps
```

---

## Security Checklist

- [ ] All secrets generated and stored securely
- [ ] HTTPS enforced (HSTS enabled)
- [ ] Security headers configured
- [ ] Rate limiting active
- [ ] Database passwords rotated quarterly
- [ ] MinIO credentials rotated quarterly
- [ ] SSH key-based authentication only
- [ ] Firewall configured (minimal ports)
- [ ] Regular vulnerability scans (Trivy)
- [ ] Dependency scanning enabled
- [ ] Secret scanning enabled
- [ ] Backup encryption enabled
- [ ] Audit logging enabled

---

## Support

For deployment issues:

1. Check logs: `docker compose logs -f <service>`
2. Review this guide
3. Check GitHub Issues: https://github.com/Dhananjayrv/NexaAI-Workspace/issues
4. Contact: kdhananjay444@gmail.com

---

*Last updated: 2024*
*Version: 1.0.0*