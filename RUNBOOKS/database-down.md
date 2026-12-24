# ==============================================================================
# Runbook: Database Down
# ==============================================================================
# Incident response for PostgreSQL database unavailability
# ==============================================================================

## Overview

| Field | Value |
|-------|-------|
| **Service** | PostgreSQL (nexaai-db) |
| **Severity** | SEV-1 (Critical) |
| **Impact** | All API requests fail, no data access |
| **Detection** | Prometheus alert `PostgreSQLDown`, health checks failing |
| **Escalation** | Page on-call immediately |

---

## Symptoms

- API returns 503/500 errors
- `/health/ready` returns `database: unhealthy`
- Prometheus alert: `PostgreSQLDown` firing
- `docker compose ps` shows db container unhealthy or exited
- Application logs show connection errors:
  ```
  sqlalchemy.exc.OperationalError: (psycopg2.OperationalError) 
  could not connect to server: Connection refused
  ```

---

## Diagnosis Steps

### 1. Check Container Status

```bash
# Check container state
docker compose -f docker-compose.prod.yml ps db

# Check container logs
docker compose -f docker-compose.prod.yml logs db --tail 100

# Check health check status
docker inspect nexaai-db-prod | jq '.[0].State.Health'
```

### 2. Check Resource Usage

```bash
# CPU/Memory
docker stats nexaai-db-prod --no-stream

# Disk space
docker exec nexaai-db-prod df -h /var/lib/postgresql/data

# Disk I/O
docker exec nexaai-db-prod iostat -x 1 3
```

### 3. Check PostgreSQL Logs

```bash
# View PostgreSQL logs
docker compose -f docker-compose.prod.yml exec db \
  tail -100 /var/lib/postgresql/data/log/postgresql-*.log

# Or if logging to stderr
docker compose -f docker-compose.prod.yml logs db | grep -i error
```

### 4. Check Network Connectivity

```bash
# From backend container
docker compose -f docker-compose.prod.yml exec backend \
  nc -zv db 5432

# From host
nc -zv localhost 5432
```

---

## Common Causes & Solutions

### Cause 1: Container Crashed (OOM)

**Symptoms**: Container exited with code 137, `OOMKilled: true`

**Solution**:
```bash
# 1. Check memory limits
docker inspect nexaai-db-prod | jq '.[0].HostConfig.Memory'

# 2. Increase memory limit in docker-compose.prod.yml
# deploy:
#   resources:
#     limits:
#       memory: 8G  # Increase from current

# 3. Restart with new limits
docker compose -f docker-compose.prod.yml up -d db
```

### Cause 2: Disk Full

**Symptoms**: `df -h` shows 100% usage, logs show "No space left on device"

**Solution**:
```bash
# 1. Check disk usage
docker exec nexaai-db-prod df -h

# 2. Clean up old WAL files (if archiving)
docker exec nexaai-db-prod find /var/lib/postgresql/data/pg_wal -name '*.backup' -mtime +7 -delete

# 3. Increase disk size (cloud provider) or add volume

# 4. Restart database
docker compose -f docker-compose.prod.yml restart db
```

### Cause 3: Corrupted Data Directory

**Symptoms**: PostgreSQL fails to start, logs show corruption errors

**Solution**:
```bash
# 1. Try recovery mode
docker compose -f docker-compose.prod.yml exec db bash -c "
  echo 'recovery_target_action = promote' > /var/lib/postgresql/data/recovery.signal
"

# 2. If failed, restore from backup
./scripts/restore_db.sh ./backups/nexaai_latest.dump --clean

# 3. Or full system restore
./scripts/full_restore.sh pre_incident_backup
```

### Cause 4: Configuration Error

**Symptoms**: PostgreSQL starts but immediately exits, config errors in logs

**Solution**:
```bash
# 1. Check config
docker compose -f docker-compose.prod.yml exec db \
  cat /var/lib/postgresql/data/postgresql.conf

# 2. Fix configuration in docker-compose.prod.yml or init scripts

# 3. Restart
docker compose -f docker-compose.prod.yml restart db
```

### Cause 5: Network/Partition Issue

**Symptoms**: Container running but unreachable

**Solution**:
```bash
# 1. Check Docker network
docker network inspect nexaai-network-prod

# 2. Restart network
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml up -d

# 3. Check firewall/security groups
```

---

## Resolution Procedures

### Quick Restart (Try First)

```bash
# Graceful restart
docker compose -f docker-compose.prod.yml restart db

# Wait for health
for i in {1..30}; do
  if docker compose -f docker-compose.prod.yml exec db pg_isready -U nexaai; then
    echo "Database ready"
    break
  fi
  sleep 2
done
```

### Force Restart

```bash
# Force recreate container
docker compose -f docker-compose.prod.yml up -d --force-recreate db
```

### Restore from Backup

```bash
# 1. Stop application
docker compose -f docker-compose.prod.yml stop backend worker frontend

# 2. Restore database
./scripts/restore_db.sh ./backups/nexaai_latest.dump --clean

# 3. Start application
docker compose -f docker-compose.prod.yml start backend worker frontend
```

### Failover to Replica (If Configured)

```bash
# 1. Promote replica
docker compose -f docker-compose.prod.yml exec db-replica \
  pg_ctl promote -D /var/lib/postgresql/data

# 2. Update DNS/connection string to point to replica

# 3. Provision new replica
```

---

## Verification

```bash
# 1. Database connectivity
docker compose -f docker-compose.prod.yml exec db pg_isready -U nexaai -d nexaai

# 2. Application health
curl -f https://yourdomain.com/health/ready

# 3. API functionality
curl -f https://yourdomain.com/api/v1/utils/health-check/

# 4. Check replication (if applicable)
docker compose -f docker-compose.prod.yml exec db psql -U nexaai -d nexaai -c "
  SELECT * FROM pg_stat_replication;
"

# 5. Monitor for 15 minutes
watch -n 30 'curl -sf https://yourdomain.com/health/ready'
```

---

## Post-Incident

1. **Root Cause Analysis** within 24 hours
2. **Update Runbook** with findings
3. **Improve Monitoring** if detection was slow
4. **Schedule Preventive Maintenance** if needed

### RCA Template

```markdown
# RCA: Database Down - YYYY-MM-DD

## Timeline
- HH:MM - Alert fired
- HH:MM - On-call acknowledged
- HH:MM - Root cause identified
- HH:MM - Resolution applied
- HH:MM - Service restored

## Root Cause
[Technical explanation]

## Impact
- Duration: XX minutes
- Users affected: XX%
- Requests failed: XX

## Action Items
- [ ] Fix: [Description] - Owner: [Name] - Due: [Date]
- [ ] Monitor: [Description] - Owner: [Name] - Due: [Date]
- [ ] Process: [Description] - Owner: [Name] - Due: [Date]
```

---

## Contacts

| Role | Contact |
|------|---------|
| Primary On-Call | [PagerDuty/Phone] |
| Secondary On-Call | [PagerDuty/Phone] |
| Database Admin | [Slack/Email] |
| Infrastructure Lead | [Slack/Email] |

---

*Last updated: 2024*
*Version: 1.0.0*