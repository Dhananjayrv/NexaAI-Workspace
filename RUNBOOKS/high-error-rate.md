# ==============================================================================
# Runbook: High Error Rate
# ==============================================================================
# Incident response for elevated API error rates
# ==============================================================================

## Overview

| Field | Value |
|-------|-------|
| **Service** | Backend API (nexaai-backend) |
| **Severity** | SEV-1 (Critical) if >5% 5xx, SEV-2 (Warning) if >10% 4xx |
| **Impact** | Users experiencing failures, degraded functionality |
| **Detection** | Prometheus alerts `HighErrorRate`, `ElevatedErrorRate` |
| **Escalation** | Page on-call for SEV-1, Slack for SEV-2 |

---

## Symptoms

- Alert firing: `HighErrorRate` or `ElevatedErrorRate`
- Grafana API Dashboard shows spike in error rate
- Increased 5xx/4xx in access logs
- User reports of failures
- Sentry error spike (if configured)

---

## Diagnosis Steps

### 1. Identify Error Type

```bash
# Check error breakdown by status code
curl -sf "http://prometheus:9090/api/v1/query?query=sum(rate(http_requests_total{job=\"backend\"}[5m])) by (status)" | jq '.data.result[] | {metric: .metric.status, value: .value[1]}'

# Check error breakdown by endpoint
curl -sf "http://prometheus:9090/api/v1/query?query=sum(rate(http_requests_total{job=\"backend\",status=~\"5..\"}[5m])) by (path)" | jq '.data.result[] | {metric: .metric.path, value: .value[1]}'
```

### 2. Check Recent Logs

```bash
# Backend logs
docker compose -f docker-compose.prod.yml logs backend --since=10m | grep -i error

# Filter by level
docker compose -f docker-compose.prod.yml logs backend --since=10m | grep '"level":"ERROR"'

# Specific endpoint errors
docker compose -f docker-compose.prod.yml logs backend --since=10m | grep '/api/v1/auth/'
```

### 3. Check Dependencies

```bash
# Database health
curl -sf https://yourdomain.com/health/ready | jq .database

# Redis health
curl -sf https://yourdomain.com/health/ready | jq .redis

# MinIO health
curl -sf https://yourdomain.com/health/ready | jq .minio

# Ollama health
docker compose -f docker-compose.prod.yml exec backend curl -sf http://ollama:11434/api/tags
```

### 4. Check Resource Usage

```bash
# Backend resources
docker stats nexaai-backend-prod --no-stream

# Database connections
docker compose -f docker-compose.prod.yml exec db psql -U nexaai -d nexaai -c "
  SELECT count(*) as connections, state 
  FROM pg_stat_activity 
  GROUP BY state;
"

# Queue depth
docker compose -f docker-compose.prod.yml exec redis redis-cli LLEN celery
```

---

## Common Causes & Solutions

### Cause 1: Database Connection Pool Exhausted

**Symptoms**: `sqlalchemy.exc.TimeoutError: QueuePool limit overflow`

**Solution**:
```bash
# 1. Check current connections
docker compose exec db psql -U nexaai -d nexaai -c "
  SELECT count(*) FROM pg_stat_activity WHERE state = 'active';
"

# 2. Increase pool size in backend config
# DATABASE_POOL_SIZE=20
# DATABASE_MAX_OVERFLOW=10

# 3. Kill long-running queries
docker compose exec db psql -U nexaai -d nexaai -c "
  SELECT pg_terminate_backend(pid) 
  FROM pg_stat_activity 
  WHERE state = 'active' 
  AND now() - query_start > interval '5 minutes';
"

# 4. Restart backend to reset pools
docker compose -f docker-compose.prod.yml restart backend
```

### Cause 2: Redis Unavailable

**Symptoms**: `redis.exceptions.ConnectionError: Connection refused`

**Solution**:
```bash
# 1. Check Redis
docker compose -f docker-compose.prod.yml exec redis redis-cli ping

# 2. Restart Redis
docker compose -f docker-compose.prod.yml restart redis

# 3. Check memory
docker compose exec redis redis-cli INFO memory | grep used_memory_human
```

### Cause 3: External API Failure (LLM Providers)

**Symptoms**: Errors in chat/completion endpoints, timeouts

**Solution**:
```bash
# 1. Check provider status
# OpenAI: https://status.openai.com
# Anthropic: https://status.anthropic.com

# 2. Check circuit breaker
docker compose -f docker-compose.prod.yml logs backend | grep -i circuit

# 3. Temporarily disable provider
# Set LLM_MODEL to local ollama model

# 4. Increase timeouts
# LLM_TIMEOUT=60
```

### Cause 4: Deployment Issue (Bad Release)

**Symptoms**: Errors started immediately after deploy

**Solution**:
```bash
# 1. Check deploy time vs error spike
# Grafana: API Dashboard → Request Rate + Error Rate

# 2. Quick rollback
./scripts/rollback.sh previous

# 3. Investigate in staging
```

### Cause 5: Resource Exhaustion (CPU/Memory)

**Symptoms**: High latency, timeouts, OOM kills

**Solution**:
```bash
# 1. Check resources
docker stats --no-stream

# 2. Scale up
docker compose -f docker-compose.prod.yml up -d --scale backend=4

# 3. Check for memory leaks
docker compose exec backend python -c "
import tracemalloc
tracemalloc.start()
# ... 
"
```

### Cause 6: Migration/Schema Issue

**Symptoms**: Errors after migration, column/table not found

**Solution**:
```bash
# 1. Check migration status
docker compose exec backend uv run alembic current

# 2. Check for drift
docker compose exec backend uv run alembic revision --autogenerate -m "check" --head=head

# 3. Run missing migrations
docker compose -f docker-compose.migrate.yml run --rm migrate

# 4. If schema mismatch, rollback migration
docker compose exec backend uv run alembic downgrade -1
```

---

## Resolution Procedures

### Immediate Mitigation

```bash
# 1. Restart affected service
docker compose -f docker-compose.prod.yml restart backend

# 2. Scale up for capacity
docker compose -f docker-compose.prod.yml up -d --scale backend=4

# 3. Enable circuit breakers (if not already)
# Circuit breakers should be always on
```

### Targeted Fixes

```bash
# For auth errors - check JWT secret
docker compose exec backend python -c "
from app.core.config import settings
print('Secret key length:', len(settings.SECRET_KEY))
"

# For rate limiting - check limits
curl -sf https://yourdomain.com/api/v1/auth/login -v 2>&1 | grep -i rate

# For file upload errors - check MinIO
docker compose exec minio mc admin info nexaai
```

---

## Verification

```bash
# 1. Error rate back to normal
curl -sf "http://prometheus:9090/api/v1/query?query=sum(rate(http_requests_total{job=\"backend\",status=~\"5..\"}[5m])) / sum(rate(http_requests_total{job=\"backend\"}[5m]))" | jq '.data.result[0].value[1]'

# 2. Latency normal
curl -sf "http://prometheus:9090/api/v1/query?query=histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{job=\"backend\"}[5m])) by (le))" | jq '.data.result[0].value[1]'

# 3. Health checks passing
curl -sf https://yourdomain.com/health/ready

# 4. Key user flows working
./scripts/smoke_tests.sh

# 5. Monitor for 30 minutes
```

---

## Post-Incident

1. **Root Cause Analysis** within 24 hours
2. **Add Regression Test** for the failure scenario
3. **Improve Monitoring** if detection was slow
4. **Update Runbook** with new findings

### RCA Template

```markdown
# RCA: High Error Rate - YYYY-MM-DD

## Timeline
- HH:MM - Alert fired (error rate X%)
- HH:MM - On-call acknowledged
- HH:MM - Root cause identified: [Cause]
- HH:MM - Fix applied: [Action]
- HH:MM - Error rate normalized

## Root Cause
[Detailed explanation]

## Impact
- Peak error rate: XX%
- Duration: XX minutes
- Affected endpoints: [List]
- Users impacted: XX%

## Action Items
- [ ] Fix: [Description] - Owner: [Name] - Due: [Date]
- [ ] Test: Add test case for [scenario] - Owner: [Name] - Due: [Date]
- [ ] Monitor: Add alert for [metric] - Owner: [Name] - Due: [Date]
```

---

## Contacts

| Role | Contact |
|------|---------|
| Primary On-Call | [PagerDuty/Phone] |
| Backend Lead | [Slack/Email] |
| Platform Lead | [Slack/Email] |

---

*Last updated: 2024*
*Version: 1.0.0*