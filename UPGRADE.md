# ==============================================================================
# NexaAI Workspace - Upgrade Guide
# ==============================================================================
# Migration, rolling updates, and version upgrade procedures
#
# Contact: kdhananjay444@gmail.com
# GitHub: https://github.com/Dhananjayrv
# LinkedIn: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/
# ==============================================================================

---

## Table of Contents

1. [Overview](#overview)
2. [Versioning Strategy](#versioning-strategy)
3. [Pre-Upgrade Checklist](#pre-upgrade-checklist)
4. [Patch Upgrades](#patch-upgrades)
5. [Minor Upgrades](#minor-upgrades)
6. [Major Upgrades](#major-upgrades)
7. [Database Migrations](#database-migrations)
8. [Rolling Updates](#rolling-updates)
9. [Rollback Procedures](#rollback-procedures)
10. [Post-Upgrade Validation](#post-upgrade-validation)
11. [Troubleshooting](#troubleshooting)

---

## Overview

This guide covers upgrading NexaAI Workspace across different version types:

| Upgrade Type | Version Change | Risk Level | Downtime | Frequency |
|--------------|----------------|------------|----------|-----------|
| Patch | 1.0.0 → 1.0.1 | Low | Zero | Weekly |
| Minor | 1.0.0 → 1.1.0 | Medium | Zero* | Monthly |
| Major | 1.0.0 → 2.0.0 | High | Planned | Quarterly |

*Zero-downtime for stateless services; database migrations may require brief maintenance window.

### Upgrade Principles

1. **Always backup first** - Run full backup before any upgrade
2. **Test in staging** - Validate upgrades in staging environment
3. **Read release notes** - Check for breaking changes
4. **Monitor during upgrade** - Watch metrics and logs
4. **Have rollback plan** - Know how to revert quickly
5. **Communicate** - Notify stakeholders of maintenance windows

---

## Versioning Strategy

### Semantic Versioning

```
MAJOR.MINOR.PATCH (e.g., 2.1.3)

MAJOR: Breaking changes, incompatible API
MINOR: New features, backward compatible
PATCH: Bug fixes, backward compatible
```

### Release Channels

| Channel | Branch | Stability | Use Case |
|---------|--------|-----------|----------|
| `latest` | `main` | Stable | Production |
| `beta` | `release/v*` | Pre-release | Staging |
| `alpha` | `develop` | Unstable | Development |
| `nightly` | `main` (daily) | Experimental | CI testing |

### Support Policy

| Version | Support Status | Security Updates | Bug Fixes |
|---------|----------------|------------------|-----------|
| Current (N) | Active | Yes | Yes |
| Previous (N-1) | Maintenance | Yes | Critical only |
| Older (N-2+) | End of Life | No | No |

---

## Pre-Upgrade Checklist

### 1. Review Release Notes

```bash
# Check GitHub releases
gh release list --repo Dhananjayrv/NexaAI-Workspace --limit 10

# View specific release
gh release view v1.2.0 --repo Dhananjayrv/NexaAI-Workspace
```

### 2. Check Breaking Changes

Look for:
- [ ] API endpoint changes
- [ ] Database schema changes
- [ ] Environment variable changes
- [ ] Dependency version requirements
- [ ] Configuration file changes
- [ ] Removed/deprecated features

### 3. Verify Prerequisites

```bash
# Check current version
docker compose exec backend python -c "import app; print(app.__version__)"

# Check Docker version
docker --version
docker compose version

# Check disk space
df -h /opt/nexaai-production

# Check backup status
ls -la ./backups/ | head -5
```

### 4. Run Pre-Upgrade Checks

```bash
# 1. Database health
docker compose exec db psql -U nexaai -d nexaai -c "
  SELECT pg_is_in_recovery(), 
         pg_database_size('nexaai')/1024/1024/1024 as size_gb;
"

# 2. Migration status
docker compose exec backend uv run alembic current
docker compose exec backend uv run alembic heads

# 3. Check for drift
docker compose exec backend uv run alembic revision --autogenerate -m "pre_upgrade_check" --head=head
# If files generated, resolve drift before upgrading!

# 4. Service health
curl -f https://yourdomain.com/health/ready
```

### 5. Create Backup

```bash
# Full system backup
./scripts/backup_db.sh --upload-s3 --s3-bucket nexaai-backups-prod

# Verify backup
./scripts/verify_backup.sh ./backups/nexaai_latest.dump
```

### 6. Notify Stakeholders

```markdown
# Maintenance Notification Template

**Scheduled Maintenance: NexaAI Workspace Upgrade to v{X.Y.Z}**

- **Date**: YYYY-MM-DD
- **Time**: HH:MM - HH:MM UTC
- **Duration**: ~30 minutes
- **Impact**: Brief API unavailability during database migration
- **Rollback Plan**: Automatic rollback if health checks fail

**Changes**:
- [List key changes from release notes]

**Contact**: oncall@yourdomain.com
```

---

## Patch Upgrades

Patch upgrades (1.0.0 → 1.0.1) are low-risk, zero-downtime updates.

### Automated Patch Upgrade

```bash
# 1. Pull latest images
docker compose -f docker-compose.prod.yml pull

# 2. Deploy with rolling update
docker compose -f docker-compose.prod.yml up -d --remove-orphans

# 3. Verify
watch -n 5 'docker compose -f docker-compose.prod.yml ps'

# 4. Run health checks
for i in {1..12}; do
  curl -f https://yourdomain.com/health/ready && break
  sleep 5
done
```

### GitHub Actions Patch Deploy

```yaml
# Triggered automatically on patch release tag (v1.0.x)
# Or manual via workflow_dispatch
```

### Post-Patch Verification

```bash
# Check version
curl https://yourdomain.com/api/v1/utils/health-check/ | jq .version

# Check logs for errors
docker compose -f docker-compose.prod.yml logs --since=10m backend | grep -i error

# Check metrics
# Grafana: API Dashboard → Error Rate, Latency
```

---

## Minor Upgrades

Minor upgrades (1.0.0 → 1.1.0) add features, may require migrations.

### Pre-Minor Upgrade

```bash
# 1. Review migration files
ls -la backend/alembic/versions/ | grep -E "^[0-9]" | tail -10

# 2. Check migration complexity
docker compose exec backend uv run alembic show head

# 3. Estimate migration time
# Run on staging copy first:
# docker compose -f docker-compose.staging.yml exec backend uv run alembic upgrade head
```

### Minor Upgrade Procedure

```bash
#!/usr/bin/env bash
# Minor upgrade script

set -euo pipefail

NEW_VERSION="${1:-}"
if [ -z "${NEW_VERSION}" ]; then
    echo "Usage: $0 <version>"
    exit 1
fi

echo "Starting minor upgrade to ${NEW_VERSION}..."

# 1. Backup
echo "Creating backup..."
./scripts/backup_db.sh --upload-s3 --s3-bucket nexaai-backups-prod

# 2. Pull images
echo "Pulling images..."
docker compose -f docker-compose.prod.yml pull

# 3. Run migrations (may need brief downtime)
echo "Running migrations..."
docker compose -f docker-compose.migrate.yml run --rm migrate

# 4. Deploy new version
echo "Deploying new version..."
docker compose -f docker-compose.prod.yml up -d --remove-orphans

# 5. Verify
echo "Verifying deployment..."
sleep 30
curl -f https://yourdomain.com/health/ready

# 6. Run smoke tests
echo "Running smoke tests..."
./scripts/smoke_tests.sh

echo "Minor upgrade to ${NEW_VERSION} completed!"
```

### Database Migration During Minor Upgrade

```bash
# Option 1: Online migration (preferred for small changes)
docker compose -f docker-compose.migrate.yml run --rm migrate

# Option 2: Blue-green migration (for large changes)
# 1. Provision new database
# 2. Run migrations on new database
# 3. Switch traffic
# 4. Decommission old database

# Option 3: Expand-contract pattern
# 1. Add new columns/tables (expand)
# 2. Deploy code using new schema
# 3. Backfill data
# 4. Remove old columns/tables (contract)
```

---

## Major Upgrades

Major upgrades (1.0.0 → 2.0.0) involve breaking changes.

### Major Upgrade Planning

```markdown
# Major Upgrade Plan: v1.x → v2.0

## Timeline
- **Week 1**: Code review, staging deployment
- **Week 2**: Staging testing, performance testing
- **Week 3**: DR drill, stakeholder review
- **Week 4**: Production upgrade (scheduled maintenance)

## Breaking Changes
- [ ] API v1 → v2 migration
- [ ] Database schema redesign
- [ ] Authentication changes
- [ ] Configuration restructuring

## Migration Strategy
- [ ] Blue-green deployment
- [ ] Database migration plan
- [ ] Client SDK updates
- [ ] Rollback procedures tested
```

### Major Upgrade Procedure

```bash
#!/usr/bin/env bash
# Major upgrade script - requires maintenance window

set -euo pipefail

NEW_VERSION="${1:-2.0.0}"
MAINTENANCE_WINDOW_MINUTES="${2:-60}"

echo "=== MAJOR UPGRADE TO ${NEW_VERSION} ==="
echo "Maintenance window: ${MAINTENANCE_WINDOW_MINUTES} minutes"
echo ""

# 1. Final backup
echo "1/8 Creating final backup..."
./scripts/backup_db.sh --upload-s3 --s3-bucket nexaai-backups-prod --encrypt

# 2. Enable maintenance mode
echo "2/8 Enabling maintenance mode..."
docker compose -f docker-compose.prod.yml exec traefik \
  sed -i 's/# maintenance/maintenance/' /etc/traefik/dynamic.yml
docker compose -f docker-compose.prod.yml restart traefik

# 3. Stop application services (keep DB/Redis)
echo "3/8 Stopping application services..."
docker compose -f docker-compose.prod.yml stop backend frontend worker flower

# 4. Run major migrations
echo "4/8 Running major migrations..."
docker compose -f docker-compose.migrate.yml run --rm migrate

# 5. Verify database
echo "5/8 Verifying database..."
docker compose exec db psql -U nexaai -d nexaai -c "SELECT version();"

# 6. Pull and deploy new images
echo "6/8 Deploying new version..."
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d --remove-orphans

# 7. Wait for healthy
echo "7/8 Waiting for services to be healthy..."
for i in $(seq 1 $((MAINTENANCE_WINDOW_MINUTES * 2))); do
  if curl -sf https://yourdomain.com/health/ready > /dev/null; then
    echo "Services healthy!"
    break
  fi
  sleep 30
done

# 8. Disable maintenance mode
echo "8/8 Disabling maintenance mode..."
docker compose -f docker-compose.prod.yml exec traefik \
  sed -i 's/maintenance/# maintenance/' /etc/traefik/dynamic.yml
docker compose -f docker-compose.prod.yml restart traefik

# 9. Post-upgrade validation
echo "Running post-upgrade validation..."
./scripts/post_upgrade_validation.sh

echo "=== MAJOR UPGRADE COMPLETED ==="
```

### Blue-Green Major Upgrade (Zero Downtime)

```bash
# 1. Provision green environment
# - New servers/containers
# - New database (restored from backup + migrated)

# 2. Validate green environment
# - Run full test suite
# - Load test
# - Smoke tests

# 3. Switch traffic
# - Update DNS/load balancer
# - Monitor error rates

# 4. Decommission blue environment
# - After 24-48 hours validation
```

---

## Database Migrations

### Migration Types

| Type | Description | Downtime | Example |
|------|-------------|----------|---------|
| **Additive** | Add table/column/index | Zero | New feature table |
| **Expand** | Add column with default | Zero | New optional field |
| **Contract** | Remove column/table | Zero* | Deprecated field |
| **Transform** | Change data type/format | Brief | JSON → JSONB |
| **Structural** | Rename, split, merge | Planned | Table redesign |

*Requires expand-contract pattern for zero-downtime.

### Safe Migration Patterns

#### 1. Adding a Column (Zero Downtime)

```python
# Good: Add nullable column with default
op.add_column('users', sa.Column('timezone', sa.String(50), 
                                 nullable=True, default='UTC'))

# Later: Make non-nullable after backfill
# op.alter_column('users', 'timezone', nullable=False)
```

#### 2. Adding an Index (Zero Downtime)

```python
# Good: Concurrent index (PostgreSQL)
op.create_index('ix_users_email', 'users', ['email'], 
                postgresql_concurrently=True)
```

#### 3. Renaming a Column (Expand-Contract)

```python
# Migration 1: Expand
op.add_column('users', sa.Column('full_name', sa.String(200), nullable=True))
# Backfill: UPDATE users SET full_name = first_name || ' ' || last_name

# Migration 2: Contract (after code deploy)
op.drop_column('users', 'first_name')
op.drop_column('users', 'last_name')
```

#### 4. Changing Column Type

```python
# Use USING clause for safe conversion
op.execute("ALTER TABLE users ALTER COLUMN metadata TYPE JSONB USING metadata::JSONB")
```

### Migration Checklist

```bash
# Before migration
- [ ] Migration reviewed by team
- [ ] Tested on staging copy
- [ ] Rollback plan documented
- [ ] Estimated duration < maintenance window
- [ ] Concurrent index for large tables

# During migration
- [ ] Monitor progress: tail -f logs
- [ ] Check for locks: SELECT * FROM pg_locks WHERE NOT granted;
- [ ] Verify no long-running queries blocked

# After migration
- [ ] Verify schema: \d+ table_name
- [ ] Check row counts
- [ ] Run application health checks
- [ ] Monitor error rates for 30 min
```

### Migration Monitoring

```bash
# Watch migration progress
docker compose -f docker-compose.migrate.yml logs -f migrate

# Check for blocking locks
docker compose exec db psql -U nexaai -d nexaai -c "
  SELECT pid, state, query_start, query
  FROM pg_stat_activity
  WHERE state != 'idle' AND query NOT LIKE '%pg_stat_activity%';
"

# Check migration status
docker compose exec backend uv run alembic current
docker compose exec backend uv run alembic history --verbose
```

---

## Rolling Updates

### Kubernetes Rolling Update (Production)

```yaml
# deployment.yaml
spec:
  replicas: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  template:
    spec:
      containers:
      - name: backend
        readinessProbe:
          httpGet:
            path: /health/ready
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 10
        livenessProbe:
          httpGet:
            path: /health/live
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 30
```

### Docker Compose Rolling Update

```bash
# Zero-downtime deploy with Docker Compose
# Note: Limited compared to Kubernetes

# 1. Scale up new version
docker compose -f docker-compose.prod.yml up -d --scale backend=4 --no-recreate

# 2. Wait for health
sleep 30

# 3. Scale down old version
docker compose -f docker-compose.prod.yml up -d --scale backend=2 --no-recreate

# Or use: docker compose up -d --force-recreate --no-deps backend
```

### Update Strategies by Service

| Service | Strategy | Max Unavailable |
|---------|----------|-----------------|
| Backend | Rolling | 0 (with 3+ replicas) |
| Frontend | Rolling | 0 (static files) |
| Worker | Rolling | 1 (drain queue first) |
| Database | Blue-green | N/A |
| Redis | Replica failover | N/A |

### Worker Draining

```bash
# Graceful worker shutdown
docker compose -f docker-compose.prod.yml exec worker \
  celery -A app.core.celery_app control shutdown

# Wait for queue drain
docker compose -f docker-compose.prod.yml exec worker \
  celery -A app.core.celery_app inspect active_queues
```

---

## Rollback Procedures

### Application Rollback

```bash
#!/usr/bin/env bash
# Rollback to previous version

set -euo pipefail

PREVIOUS_TAG="${1:-previous}"

echo "Rolling back to ${PREVIOUS_TAG}..."

# 1. Tag current as failed
docker tag ghcr.io/org/nexaai-backend:latest \
         ghcr.io/org/nexaai-backend:failed-$(date +%Y%m%d)

# 2. Pull previous version
docker pull ghcr.io/org/nexaai-backend:${PREVIOUS_TAG}
docker pull ghcr.io/org/nexaai-frontend:${PREVIOUS_TAG}
docker pull ghcr.io/org/nexaai-worker:${PREVIOUS_TAG}

# 3. Deploy previous version
docker tag ghcr.io/org/nexaai-backend:${PREVIOUS_TAG} \
         ghcr.io/org/nexaai-backend:latest
docker tag ghcr.io/org/nexaai-frontend:${PREVIOUS_TAG} \
         ghcr.io/org/nexaai-frontend:latest
docker tag ghcr.io/org/nexaai-worker:${PREVIOUS_TAG} \
         ghcr.io/org/nexaai-worker:latest

docker compose -f docker-compose.prod.yml up -d --force-recreate

# 4. Verify
curl -f https://yourdomain.com/health/ready

echo "Rollback completed!"
```

### Database Rollback

```bash
# 1. Restore database from backup
./scripts/restore_db.sh ./backups/nexaai_before_upgrade.dump --clean

# 2. Rollback migrations if needed
docker compose exec backend uv run alembic downgrade -1

# 3. Verify
docker compose exec backend uv run alembic current
```

### Full Rollback (Emergency)

```bash
#!/usr/bin/env bash
# Emergency full rollback - use when upgrade causes critical issues

set -euo pipefail

echo "=== EMERGENCY ROLLBACK ==="

# 1. Stop all services
docker compose -f docker-compose.prod.yml down

# 2. Restore database from pre-upgrade backup
# (Assumes backup was created before upgrade)
./scripts/full_restore.sh pre_upgrade_backup

# 3. Deploy previous known-good version
git checkout v1.2.3  # Previous stable tag
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d

# 4. Verify
./scripts/smoke_tests.sh

echo "=== EMERGENCY ROLLBACK COMPLETED ==="
```

---

## Post-Upgrade Validation

### Automated Validation Script

```bash
#!/usr/bin/env bash
# scripts/post_upgrade_validation.sh

set -euo pipefail

echo "=== Post-Upgrade Validation ==="

# 1. Health checks
echo "1/6 Checking health endpoints..."
curl -sf https://yourdomain.com/health/live | jq -e '.status == "ok"'
curl -sf https://yourdomain.com/health/ready | jq -e '.database == "healthy" && .redis == "healthy"'

# 2. API smoke tests
echo "2/6 Running API smoke tests..."
./scripts/api_smoke_tests.sh

# 3. Frontend smoke tests
echo "3/6 Running frontend smoke tests..."
./scripts/frontend_smoke_tests.sh

# 4. Database integrity
echo "4/6 Checking database integrity..."
docker compose exec backend python scripts/verify_data.py

# 5. Metrics validation
echo "5/6 Validating metrics..."
# Check Prometheus targets up
curl -sf http://prometheus:9090/api/v1/targets | jq -e '.data.activeTargets[] | select(.health=="up")'

# 6. Error rate check
echo "6/6 Checking error rates..."
ERROR_RATE=$(curl -sf http://prometheus:9090/api/v1/query?query=rate\(http_requests_total{status=~\"5..\"}[5m]\) | jq -r '.data.result[0].value[1]')
if (( $(echo "$ERROR_RATE > 0.01" | bc -l) )); then
    echo "ERROR: High error rate detected: $ERROR_RATE"
    exit 1
fi

echo "=== All Validations Passed ==="
```

### API Smoke Tests

```bash
#!/usr/bin/env bash
# scripts/api_smoke_tests.sh

API_BASE="https://yourdomain.com/api/v1"

# Test authentication
TOKEN=$(curl -sf -X POST "$API_BASE/auth/login" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=admin@yourdomain.com&password=$ADMIN_PASSWORD" | jq -r .access_token)

# Test protected endpoint
curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/users/me" | jq -e '.email'

# Test workspace creation
WORKSPACE=$(curl -sf -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Test Workspace","description":"Smoke test"}' \
  "$API_BASE/workspaces" | jq -r .id)

# Cleanup
curl -sf -X DELETE -H "Authorization: Bearer $TOKEN" \
  "$API_BASE/workspaces/$WORKSPACE"

echo "API smoke tests passed!"
```

### Frontend Smoke Tests

```bash
#!/usr/bin/env bash
# scripts/frontend_smoke_tests.sh

# Using Playwright
cd frontend
bunx playwright test --project=chromium --grep="smoke" \
  --base-url=https://yourdomain.com

echo "Frontend smoke tests passed!"
```

### Metrics Validation Queries

```promql
# All services up
up{job=~"backend|frontend|worker|postgresql|redis|minio|traefik"} == 1

# Error rate < 1%
sum(rate(http_requests_total{status=~"5.."}[5m])) 
/ sum(rate(http_requests_total[5m])) < 0.01

# Latency p95 < 500ms
histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le)) < 0.5

# Database connections < 80%
pg_stat_activity_count / pg_settings_max_connections < 0.8

# Queue depth < 100
celery_queue_depth < 100
```

---

## Troubleshooting

### Common Upgrade Issues

#### Migration Fails

```bash
# Check error
docker compose -f docker-compose.migrate.yml logs migrate

# Common fixes:
# 1. Lock timeout - increase lock_timeout
# 2. Deadlock - retry migration
# 3. Data integrity - fix data first
# 4. Dependency - run in correct order

# Manual migration step
docker compose exec backend uv run alembic upgrade <specific_revision>
```

#### Service Won't Start

```bash
# Check logs
docker compose -f docker-compose.prod.yml logs backend

# Common causes:
# 1. Config error - check env vars
# 2. Database not ready - wait for health check
# 3. Migration incomplete - run migrate
# 4. Port conflict - check other services
```

#### High Error Rate After Upgrade

```bash
# 1. Check new error types
docker compose logs backend | grep -i error | head -50

# 2. Check metrics
# Grafana: API Dashboard → Errors by endpoint

# 3. Quick rollback if critical
./scripts/rollback.sh previous
```

#### Performance Degradation

```bash
# 1. Check query plans
docker compose exec db psql -U nexaai -d nexaai -c "
  EXPLAIN ANALYZE SELECT * FROM users WHERE email = 'test@example.com';
"

# 2. Check indexes
docker compose exec db psql -U nexaai -d nexaai -c "
  SELECT * FROM pg_stat_user_indexes WHERE idx_scan = 0;
"

# 3. Run ANALYZE
docker compose exec db psql -U nexaai -d nexaai -c "ANALYZE;"
```

### Upgrade Debugging Commands

```bash
# Container inspection
docker inspect nexaai-backend-prod | jq '.[0].State'

# Network connectivity
docker compose exec backend nc -zv db 5432
docker compose exec backend nc -zv redis 6379

# Resource usage
docker stats --no-stream

# Disk usage
docker system df
df -h /var/lib/docker

# Configuration verification
docker compose -f docker-compose.prod.yml config
```

---

## Upgrade Checklists

### Patch Upgrade Checklist

- [ ] Review patch release notes
- [ ] Pull latest images
- [ ] Deploy with rolling update
- [ ] Verify health checks
- [ ] Check error rates (5 min)
- [ ] Update version tag

### Minor Upgrade Checklist

- [ ] Review minor release notes
- [ ] Check migration files
- [ ] Test migration on staging
- [ ] Create backup
- [ ] Run migrations
- [ ] Deploy new version
- [ ] Verify health checks
- [ ] Run smoke tests
- [ ] Monitor metrics (30 min)
- [ ] Update documentation

### Major Upgrade Checklist

- [ ] Create upgrade plan document
- [ ] Review all breaking changes
- [ ] Update client SDKs
- [ ] Provision blue-green (if needed)
- [ ] Full backup + verify
- [ ] Enable maintenance mode
- [ ] Run major migrations
- [ ] Deploy new version
- [ ] Comprehensive testing
- [ ] Disable maintenance mode
- [ ] Post-upgrade monitoring (2 hours)
- [ ] Stakeholder sign-off
- [ ] Update runbooks
- [ ] Retrospective meeting

---

## Contact

For upgrade issues:

1. Check this guide
2. Review release notes
3. Check monitoring dashboards
4. Run diagnostic scripts
5. Contact: kdhananjay444@gmail.com

---

*Last updated: 2024*
*Version: 1.0.0*