# ==============================================================================
# NexaAI Workspace - Backup & Restore Procedures
# ==============================================================================
# Database backup, restore, and disaster recovery procedures
#
# Contact: kdhananjay444@gmail.com
# GitHub: https://github.com/Dhananjayrv
# LinkedIn: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/
# ==============================================================================

---

## Table of Contents

1. [Overview](#overview)
2. [Backup Strategy](#backup-strategy)
3. [Automated Backups](#automated-backups)
4. [Manual Backup Procedures](#manual-backup-procedures)
5. [Restore Procedures](#restore-procedures)
6. [Disaster Recovery](#disaster-recovery)
7. [Verification & Testing](#verification--testing)
8. [Storage & Retention](#storage--retention)

---

## Overview

This document covers backup and restore procedures for all persistent data in NexaAI Workspace:

| Data Store | Backup Method | Frequency | Retention |
|------------|---------------|-----------|-----------|
| PostgreSQL | `pg_dump` + WAL archiving | Daily + Continuous | 30 days / 1 year |
| Redis | RDB + AOF | Daily | 7 days |
| MinIO | `mc mirror` | Daily | 30 days |
| Configuration | Git + Sealed Secrets | On change | Indefinite |

### Recovery Objectives

| Scenario | RTO (Recovery Time) | RPO (Recovery Point) |
|----------|---------------------|----------------------|
| Single table corruption | < 15 min | < 1 hour |
| Database failure | < 1 hour | < 5 min (WAL) |
| Full region outage | < 4 hours | < 24 hours |
| Ransomware/attack | < 24 hours | < 24 hours |

---

## Backup Strategy

### PostgreSQL Backup Strategy

#### 1. Logical Backups (pg_dump)
- **Frequency**: Daily at 02:00 UTC
- **Format**: Custom format (compressed, parallel)
- **Content**: Full database schema + data
- **Retention**: 30 daily + 12 monthly + 7 yearly

#### 2. Physical Backups (WAL Archiving)
- **Method**: Continuous archiving with `pg_receivewal`
- **Frequency**: Continuous (streaming)
- **Retention**: 7 days WAL + base backups weekly
- **Enables**: Point-in-time recovery (PITR)

#### 3. Replica for Read Backups
- Use read replica for backup operations
- Zero impact on primary performance

### Redis Backup Strategy

- **RDB Snapshots**: Every 1 hour (configured in redis.conf)
- **AOF**: Every second (fsync everysec)
- **Manual backup**: Daily `BGSAVE` + copy dump.rdb

### MinIO Backup Strategy

- **Method**: `mc mirror` to secondary storage
- **Frequency**: Daily at 03:00 UTC
- **Retention**: 30 days versioned

---

## Automated Backups

### Kubernetes CronJob (Production)

```yaml
# backup-cronjob.yaml
apiVersion: batch/v1
kind: CronJob
metadata:
  name: postgres-backup
  namespace: nexaai
spec:
  schedule: "0 2 * * *"  # Daily at 02:00 UTC
  successfulJobsHistoryLimit: 3
  failedJobsHistoryLimit: 3
  jobTemplate:
    spec:
      template:
        spec:
          containers:
          - name: backup
            image: postgres:16
            command:
            - /bin/bash
            - -c
            - |
              pg_dump -h $POSTGRES_HOST -U $POSTGRES_USER -d $POSTGRES_DB \
                -Fc -Z 9 -j 4 -f /backups/nexaai_$(date +%Y%m%d_%H%M%S).dump
              # Upload to S3/GCS
              aws s3 cp /backups/nexaai_$(date +%Y%m%d_%H%M%S).dump \
                s3://nexaai-backups/postgres/ --storage-class GLACIER_IR
            env:
            - name: POSTGRES_HOST
              valueFrom:
                secretKeyRef:
                  name: postgres-credentials
                  key: host
            - name: POSTGRES_USER
              valueFrom:
                secretKeyRef:
                  name: postgres-credentials
                  key: username
            - name: POSTGRES_DB
              value: "nexaai"
            volumeMounts:
            - name: backup-storage
              mountPath: /backups
          volumes:
          - name: backup-storage
            emptyDir: {}
          restartPolicy: OnFailure
```

### Docker Compose Backup Service

```yaml
# Add to docker-compose.prod.yml
services:
  backup:
    image: postgres:16
    container_name: nexaai-backup
    command: >
      sh -c "
        while true; do
          sleep 86400  # 24 hours
          pg_dump -h db -U ${POSTGRES_USER} -d ${POSTGRES_DB} \
            -Fc -Z 9 -j 4 \
            -f /backups/nexaai_$(date +%Y%m%d_%H%M%S).dump
          # Keep last 30 backups
          find /backups -name 'nexaai_*.dump' -mtime +30 -delete
        done
      "
    volumes:
      - nexaai-backups:/backups
    environment:
      - PGPASSWORD=${POSTGRES_PASSWORD}
    depends_on:
      - db
    networks:
      - nexaai-network
```

### Backup Scripts

#### scripts/backup_db.sh

```bash
#!/usr/bin/env bash
# ==============================================================================
# Database Backup Script for NexaAI Workspace
# ==============================================================================
# Usage: ./scripts/backup_db.sh [options]
# Options:
#   -h, --host          Database host (default: db)
#   -u, --user          Database user (default: nexaai)
#   -d, --database      Database name (default: nexaai)
#   -o, --output-dir    Output directory (default: ./backups)
#   -c, --compress      Compression level 0-9 (default: 9)
#   -j, --jobs          Parallel jobs (default: 4)
#   -r, --retention     Retention days (default: 30)
#   --upload-s3         Upload to S3 (requires AWS CLI)
#   --s3-bucket         S3 bucket name
#   --encrypt           Encrypt with GPG (requires GPG_KEY)
# ==============================================================================

set -euo pipefail

# Defaults
DB_HOST="${DB_HOST:-db}"
DB_USER="${DB_USER:-nexaai}"
DB_NAME="${DB_NAME:-nexaai}"
OUTPUT_DIR="${OUTPUT_DIR:-./backups}"
COMPRESS_LEVEL="${COMPRESS_LEVEL:-9}"
JOBS="${JOBS:-4}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
UPLOAD_S3="${UPLOAD_S3:-false}"
S3_BUCKET="${S3_BUCKET:-}"
ENCRYPT="${ENCRYPT:-false}"
GPG_KEY="${GPG_KEY:-}"

# Timestamp
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="nexaai_${TIMESTAMP}.dump"
BACKUP_PATH="${OUTPUT_DIR}/${BACKUP_FILE}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() {
    echo -e "${GREEN}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $*"
}

error() {
    echo -e "${RED}[$(date '+%Y-%m-%d %H:%M:%S')] ERROR:${NC} $*" >&2
}

warn() {
    echo -e "${YELLOW}[$(date '+%Y-%m-%d %H:%M:%S')] WARN:${NC} $*"
}

# Create output directory
mkdir -p "${OUTPUT_DIR}"

# Check pg_dump availability
if ! command -v pg_dump &> /dev/null; then
    error "pg_dump not found. Install postgresql-client."
    exit 1
fi

# Run backup
log "Starting backup of ${DB_NAME} from ${DB_HOST}..."
log "Output: ${BACKUP_PATH}"

PGPASSWORD="${PGPASSWORD:-${POSTGRES_PASSWORD}}" pg_dump \
    -h "${DB_HOST}" \
    -U "${DB_USER}" \
    -d "${DB_NAME}" \
    -Fc \
    -Z "${COMPRESS_LEVEL}" \
    -j "${JOBS}" \
    -f "${BACKUP_PATH}"

if [ $? -ne 0 ]; then
    error "Backup failed!"
    exit 1
fi

# Get backup size
BACKUP_SIZE=$(du -h "${BACKUP_PATH}" | cut -f1)
log "Backup completed: ${BACKUP_FILE} (${BACKUP_SIZE})"

# Encrypt if requested
if [ "${ENCRYPT}" = "true" ] && [ -n "${GPG_KEY}" ]; then
    log "Encrypting backup..."
    gpg --trust-model always --encrypt --recipient "${GPG_KEY}" \
        --output "${BACKUP_PATH}.gpg" "${BACKUP_PATH}"
    rm "${BACKUP_PATH}"
    BACKUP_PATH="${BACKUP_PATH}.gpg"
    BACKUP_FILE="${BACKUP_FILE}.gpg"
    log "Backup encrypted: ${BACKUP_FILE}"
fi

# Upload to S3 if requested
if [ "${UPLOAD_S3}" = "true" ] && [ -n "${S3_BUCKET}" ]; then
    log "Uploading to S3..."
    if ! command -v aws &> /dev/null; then
        warn "AWS CLI not found, skipping S3 upload"
    else
        aws s3 cp "${BACKUP_PATH}" "s3://${S3_BUCKET}/postgres/${BACKUP_FILE}" \
            --storage-class GLACIER_IR
        log "Uploaded to s3://${S3_BUCKET}/postgres/${BACKUP_FILE}"
    fi
fi

# Cleanup old backups
log "Cleaning up backups older than ${RETENTION_DAYS} days..."
find "${OUTPUT_DIR}" -name 'nexaai_*.dump*' -mtime +${RETENTION_DAYS} -delete

log "Backup process completed successfully!"
```

#### scripts/backup_minio.sh

```bash
#!/usr/bin/env bash
# ==============================================================================
# MinIO Backup Script for NexaAI Workspace
# ==============================================================================
# Mirrors MinIO bucket to backup destination
# ==============================================================================

set -euo pipefail

MINIO_ENDPOINT="${MINIO_ENDPOINT:-minio:9000}"
MINIO_ACCESS_KEY="${MINIO_ACCESS_KEY:-minioadmin}"
MINIO_SECRET_KEY="${MINIO_SECRET_KEY}"
MINIO_BUCKET="${MINIO_BUCKET:-nexaai}"
BACKUP_DEST="${BACKUP_DEST:-/backups/minio}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"

# Configure mc
mc alias set nexaai "http://${MINIO_ENDPOINT}" "${MINIO_ACCESS_KEY}" "${MINIO_SECRET_KEY}"

# Create backup directory
mkdir -p "${BACKUP_DEST}"

# Mirror bucket
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="${BACKUP_DEST}/${TIMESTAMP}"

mc mirror --overwrite "nexaai/${MINIO_BUCKET}" "${BACKUP_DIR}"

# Compress
tar -czf "${BACKUP_DIR}.tar.gz" -C "${BACKUP_DEST}" "${TIMESTAMP}"
rm -rf "${BACKUP_DIR}"

# Cleanup old backups
find "${BACKUP_DEST}" -name '*.tar.gz' -mtime +${RETENTION_DAYS} -delete

echo "MinIO backup completed: ${BACKUP_DIR}.tar.gz"
```

---

## Manual Backup Procedures

### PostgreSQL Manual Backup

```bash
# 1. Connect to database container
docker compose -f docker-compose.prod.yml exec db bash

# 2. Run pg_dump
pg_dump -U nexaai -d nexaai -Fc -Z 9 -j 4 > /tmp/nexaai_backup_$(date +%Y%m%d).dump

# 3. Copy to host
docker cp nexaai-db-prod:/tmp/nexaai_backup_$(date +%Y%m%d).dump ./backups/

# 4. Verify backup
pg_restore --list ./backups/nexaai_backup_$(date +%Y%m%d).dump | head -20
```

### PostgreSQL Backup with Exclusions

```bash
# Exclude large tables (e.g., audit logs, embeddings)
pg_dump -U nexaai -d nexaai \
  -Fc -Z 9 -j 4 \
  --exclude-table='audit_logs' \
  --exclude-table='embeddings' \
  --exclude-table='vector_chunks' \
  -f /tmp/nexaai_backup_no_vectors.dump
```

### Redis Manual Backup

```bash
# Trigger BGSAVE
docker compose -f docker-compose.prod.yml exec redis redis-cli BGSAVE

# Wait for completion
docker compose -f docker-compose.prod.yml exec redis redis-cli LASTSAVE

# Copy RDB file
docker cp nexaai-redis-prod:/data/dump.rdb ./backups/redis_$(date +%Y%m%d).rdb

# Also copy AOF
docker cp nexaai-redis-prod:/data/appendonly.aof ./backups/redis_$(date +%Y%m%d).aof
```

### MinIO Manual Backup

```bash
# Configure mc client
docker run --rm -it \
  -v $(pwd)/.mc:/root/.mc \
  minio/mc alias set nexaai http://minio:9000 minioadmin password

# Mirror to local
docker run --rm -it \
  -v $(pwd)/.mc:/root/.mc \
  -v $(pwd)/backups:/backups \
  minio/mc mirror nexaai/nexaai /backups/minio_$(date +%Y%m%d)

# Or use mc directly if installed locally
mc mirror nexaai/nexaai ./backups/minio_$(date +%Y%m%d)
```

### Configuration Backup

```bash
# Backup environment files (no secrets!)
cp .env.production ./backups/env_production_$(date +%Y%m%d).bak

# Backup docker-compose files
cp docker-compose.prod.yml ./backups/
cp Caddyfile ./backups/
cp nginx.conf ./backups/
cp prometheus.yml ./backups/
cp -r grafana/dashboards ./backups/grafana_dashboards_$(date +%Y%m%d)
cp -r alertmanager ./backups/alertmanager_$(date +%Y%m%d)
```

---

## Restore Procedures

### PostgreSQL Restore

#### Full Database Restore

```bash
#!/usr/bin/env bash
# ==============================================================================
# Database Restore Script for NexaAI Workspace
# ==============================================================================
# Usage: ./scripts/restore_db.sh <backup_file> [options]
# Options:
#   -h, --host          Database host (default: db)
#   -u, --user          Database user (default: nexaai)
#   -d, --database      Database name (default: nexaai)
#   -c, --clean         Clean (drop) database before restore
#   -j, --jobs          Parallel jobs (default: 4)
#   --no-owner          Skip ownership restoration
#   --no-privileges     Skip privileges restoration
# ==============================================================================

set -euo pipefail

BACKUP_FILE="${1:-}"
if [ -z "${BACKUP_FILE}" ]; then
    echo "Usage: $0 <backup_file> [options]"
    echo "Example: $0 ./backups/nexaai_20240115_020000.dump"
    exit 1
fi

DB_HOST="${DB_HOST:-db}"
DB_USER="${DB_USER:-nexaai}"
DB_NAME="${DB_NAME:-nexaai}"
CLEAN="${CLEAN:-false}"
JOBS="${JOBS:-4}"
NO_OWNER="${NO_OWNER:-false}"
NO_PRIVILEGES="${NO_PRIVILEGES:-false}"

if [ ! -f "${BACKUP_FILE}" ]; then
    echo "Backup file not found: ${BACKUP_FILE}"
    exit 1
fi

# Check pg_restore
if ! command -v pg_restore &> /dev/null; then
    echo "pg_restore not found. Install postgresql-client."
    exit 1
fi

echo "Restoring ${BACKUP_FILE} to ${DB_NAME} on ${DB_HOST}..."

# Build pg_restore command
RESTORE_CMD="pg_restore -h ${DB_HOST} -U ${DB_USER} -d ${DB_NAME} -j ${JOBS}"

if [ "${CLEAN}" = "true" ]; then
    RESTORE_CMD="${RESTORE_CMD} -c"
fi

if [ "${NO_OWNER}" = "true" ]; then
    RESTORE_CMD="${RESTORE_CMD} --no-owner"
fi

if [ "${NO_PRIVILEGES}" = "true" ]; then
    RESTORE_CMD="${RESTORE_CMD} --no-privileges"
fi

RESTORE_CMD="${RESTORE_CMD} ${BACKUP_FILE}"

# Execute restore
PGPASSWORD="${PGPASSWORD:-${POSTGRES_PASSWORD}}" eval "${RESTORE_CMD}"

if [ $? -eq 0 ]; then
    echo "Restore completed successfully!"
else
    echo "Restore failed!"
    exit 1
fi
```

#### Point-in-Time Recovery (PITR)

```bash
# 1. Stop application
docker compose -f docker-compose.prod.yml stop backend worker frontend

# 2. Create recovery signal file
docker compose -f docker-compose.prod.yml exec db bash -c "
  echo \"restore_target_time = '2024-01-15 10:30:00'\" > /var/lib/postgresql/data/recovery.signal
  echo \"recovery_target_action = 'promote'\" >> /var/lib/postgresql/data/recovery.signal
"

# 3. Restart PostgreSQL with WAL replay
docker compose -f docker-compose.prod.yml restart db

# 4. Monitor logs
docker compose -f docker-compose.prod.yml logs -f db

# 5. Verify recovery
docker compose -f docker-compose.prod.yml exec db psql -U nexaai -d nexaai -c "SELECT now();"

# 6. Restart application
docker compose -f docker-compose.prod.yml start backend worker frontend
```

#### Selective Table Restore

```bash
# Restore specific tables only
pg_restore -h db -U nexaai -d nexaai \
  -t users -t workspaces -t projects \
  -j 4 \
  ./backups/nexaai_20240115_020000.dump
```

### Redis Restore

```bash
# 1. Stop Redis
docker compose -f docker-compose.prod.yml stop redis

# 2. Copy backup files
docker cp ./backups/redis_20240115.rdb nexaai-redis-prod:/data/dump.rdb
docker cp ./backups/redis_20240115.aof nexaai-redis-prod:/data/appendonly.aof

# 3. Fix permissions
docker compose -f docker-compose.prod.yml exec redis chown redis:redis /data/dump.rdb /data/appendonly.aof

# 4. Start Redis
docker compose -f docker-compose.prod.yml start redis

# 5. Verify
docker compose -f docker-compose.prod.yml exec redis redis-cli INFO memory
```

### MinIO Restore

```bash
# 1. Configure mc
mc alias set nexaai http://minio:9000 minioadmin password

# 2. Remove existing bucket contents (CAREFUL!)
mc rm --recursive --force nexaai/nexaai

# 3. Restore from backup
mc mirror --overwrite ./backups/minio_20240115 nexaai/nexaai

# 4. Verify
mc ls nexaai/nexaai
mc stat nexaai/nexaai/some-file.pdf
```

### Full System Restore

```bash
#!/usr/bin/env bash
# ==============================================================================
# Full System Restore for NexaAI Workspace
# ==============================================================================
# Restores database, Redis, MinIO, and configuration
# ==============================================================================

set -euo pipefail

BACKUP_DATE="${1:-latest}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"

echo "Starting full system restore from ${BACKUP_DATE}..."

# 1. Stop all services
echo "Stopping services..."
docker compose -f docker-compose.prod.yml down

# 2. Restore database
echo "Restoring database..."
if [ "${BACKUP_DATE}" = "latest" ]; then
    DB_BACKUP=$(ls -t ${BACKUP_DIR}/nexaai_*.dump* | head -1)
else
    DB_BACKUP="${BACKUP_DIR}/nexaai_${BACKUP_DATE}.dump"
fi

if [ ! -f "${DB_BACKUP}" ]; then
    echo "Database backup not found: ${DB_BACKUP}"
    exit 1
fi

# Start only database
docker compose -f docker-compose.prod.yml up -d db
sleep 10

# Restore
./scripts/restore_db.sh "${DB_BACKUP}" --clean

# 3. Restore Redis
echo "Restoring Redis..."
if [ "${BACKUP_DATE}" = "latest" ]; then
    REDIS_RDB=$(ls -t ${BACKUP_DIR}/redis_*.rdb | head -1)
    REDIS_AOF=$(ls -t ${BACKUP_DIR}/redis_*.aof | head -1)
else
    REDIS_RDB="${BACKUP_DIR}/redis_${BACKUP_DATE}.rdb"
    REDIS_AOF="${BACKUP_DIR}/redis_${BACKUP_DATE}.aof"
fi

docker compose -f docker-compose.prod.yml up -d redis
sleep 5
docker cp "${REDIS_RDB}" nexaai-redis-prod:/data/dump.rdb
docker cp "${REDIS_AOF}" nexaai-redis-prod:/data/appendonly.aof
docker compose -f docker-compose.prod.yml restart redis

# 4. Restore MinIO
echo "Restoring MinIO..."
if [ "${BACKUP_DATE}" = "latest" ]; then
    MINIO_BACKUP=$(ls -t ${BACKUP_DIR}/minio_*.tar.gz | head -1)
else
    MINIO_BACKUP="${BACKUP_DIR}/minio_${BACKUP_DATE}.tar.gz"
fi

docker compose -f docker-compose.prod.yml up -d minio
sleep 10

# Extract and mirror
TEMP_DIR=$(mktemp -d)
tar -xzf "${MINIO_BACKUP}" -C "${TEMP_DIR}"
mc alias set nexaai http://minio:9000 minioadmin password
mc mirror --overwrite "${TEMP_DIR}/minio_${BACKUP_DATE}" nexaai/nexaai
rm -rf "${TEMP_DIR}"

# 5. Start all services
echo "Starting all services..."
docker compose -f docker-compose.prod.yml up -d

# 6. Verify
echo "Verifying restore..."
sleep 30
curl -f https://yourdomain.com/health/ready
curl -f https://yourdomain.com/api/v1/utils/health-check/

echo "Full system restore completed!"
```

---

## Disaster Recovery

### Recovery Scenarios

#### Scenario 1: Database Corruption

```bash
# 1. Assess damage
docker compose exec db psql -U nexaai -d nexaai -c "SELECT pg_is_in_recovery();"

# 2. If minor corruption, try REINDEX
docker compose exec db psql -U nexaai -d nexaai -c "REINDEX DATABASE nexaai;"

# 3. If major, restore from backup
./scripts/restore_db.sh ./backups/nexaai_latest.dump --clean
```

#### Scenario 2: Accidental Data Deletion

```bash
# 1. Identify when deletion occurred
# 2. Use PITR to recover to just before deletion
# 3. Or restore specific table from backup
pg_restore -t deleted_table ./backups/nexaai_20240115.dump | psql -U nexaai -d nexaai
```

#### Scenario 3: Ransomware Attack

```bash
# 1. Isolate affected systems
# 2. Verify backup integrity (offline backups)
# 3. Provision clean infrastructure
# 4. Restore from known-good backup
# 5. Rotate all credentials
# 6. Implement additional monitoring
```

#### Scenario 4: Region Outage

```bash
# 1. Failover to DR region
# 2. Update DNS to DR region
# 3. Restore from cross-region backups
# 4. Verify application functionality
# 5. Communicate status to stakeholders
```

### DR Runbook Template

```markdown
# DR Runbook: [Scenario Name]

## Detection
- Alert: [Alert name]
- Symptoms: [Observable symptoms]
- Impact: [User/business impact]

## Response
1. [Immediate action]
2. [Assessment steps]
3. [Decision point]

## Recovery
1. [Step 1: Provision infrastructure]
2. [Step 2: Restore data]
3. [Step 3: Verify integrity]
4. [Step 4: Restore service]
5. [Step 5: Validate functionality]

## Communication
- Internal: [Slack channel, email list]
- External: [Status page, customer notification]

## Post-Incident
- Root cause analysis
- Update runbook
- Improve detection/prevention
```

---

## Verification & Testing

### Backup Verification

```bash
# 1. Verify backup file integrity
pg_restore --list ./backups/nexaai_20240115.dump > /dev/null && echo "OK"

# 2. Test restore to staging
./scripts/restore_db.sh ./backups/nexaai_20240115.dump \
  --host staging-db --database nexaai_staging --clean

# 3. Run data integrity checks
docker compose exec backend python scripts/verify_data.py

# 4. Verify row counts
docker compose exec db psql -U nexaai -d nexaai -c "
  SELECT schemaname, relname, n_live_tup
  FROM pg_stat_user_tables
  ORDER BY n_live_tup DESC;
"
```

### Automated Backup Testing

```yaml
# .github/workflows/backup-test.yml
name: Backup Restore Test

on:
  schedule:
    - cron: "0 6 * * 0"  # Weekly on Sunday

jobs:
  test-restore:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      
      - name: Download latest backup
        run: |
          aws s3 cp s3://nexaai-backups/postgres/latest.dump ./backup.dump
      
      - name: Start test database
        run: docker run -d --name test-db -e POSTGRES_PASSWORD=test postgres:16
      
      - name: Wait for database
        run: sleep 10
      
      - name: Restore backup
        run: |
          pg_restore -h localhost -U postgres -d postgres -j 4 ./backup.dump
      
      - name: Verify data
        run: |
          psql -h localhost -U postgres -d postgres -c "
            SELECT COUNT(*) FROM users;
            SELECT COUNT(*) FROM workspaces;
          "
      
      - name: Cleanup
        run: docker rm -f test-db
```

### Restore Testing Schedule

| Test Type | Frequency | Environment |
|-----------|-----------|-------------|
| Full restore test | Monthly | Staging |
| Table-level restore | Weekly | Staging |
| PITR test | Quarterly | Staging |
| DR drill | Semi-annually | DR region |

---

## Storage & Retention

### Backup Storage Tiers

| Tier | Storage Class | Retention | Use Case |
|------|---------------|-----------|----------|
| Hot | SSD / Standard | 7 days | Recent restores |
| Warm | HDD / Nearline | 30 days | Monthly recovery |
| Cold | Glacier / Archive | 1 year | Compliance, yearly |
| Frozen | Deep Archive | 7 years | Legal/regulatory |

### Encryption

All backups encrypted at rest:
- **In-transit**: TLS 1.3
- **At-rest**: AES-256 (S3 SSE-S3 / GCS CMEK)
- **Application-level**: GPG for additional layer

### Access Control

```bash
# IAM policy for backup access
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {"AWS": "arn:aws:iam::123456789:role/BackupRole"},
      "Action": ["s3:GetObject", "s3:PutObject"],
      "Resource": "arn:aws:s3:::nexaai-backups/*"
    }
  ]
}
```

### Compliance

- **GDPR**: 30-day retention for personal data backups
- **SOC 2**: Encrypted backups, access logging, annual restore tests
- **HIPAA**: If applicable, encrypted PHI, audit trails, 6-year retention

---

## Monitoring Backups

### Prometheus Metrics

```promql
# Backup success
backup_job_success{job="postgres-backup"} == 1

# Backup age
time() - backup_last_success_timestamp_seconds < 86400

# Backup size
backup_size_bytes

# Backup duration
backup_duration_seconds
```

### Alerting Rules

```yaml
- alert: BackupFailed
  expr: backup_job_success{job="postgres-backup"} == 0
  for: 0m
  labels:
    severity: critical
  annotations:
    summary: "PostgreSQL backup failed"

- alert: BackupStale
  expr: time() - backup_last_success_timestamp_seconds > 86400
  for: 0m
  labels:
    severity: warning
  annotations:
    summary: "Backup is older than 24 hours"

- alert: BackupSizeAnomaly
  expr: |
    backup_size_bytes > backup_size_bytes[24h] * 2
  for: 0m
  labels:
    severity: warning
  annotations:
    summary: "Backup size doubled - possible data anomaly"
```

---

## Contact

For backup/restore issues:

1. Check monitoring alerts
2. Review this guide
3. Run verification scripts
4. Contact: kdhananjay444@gmail.com

---

*Last updated: 2024*
*Version: 1.0.0*