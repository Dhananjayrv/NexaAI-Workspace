#!/usr/bin/env bash
# ==============================================================================
# Full System Restore Script for NexaAI Workspace
# ==============================================================================
# Restores database, Redis, MinIO, and configuration from backups
# ==============================================================================

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

BACKUP_DIR="${BACKUP_DIR:-./backups}"
BACKUP_DATE="${1:-latest}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
MIGRATE_COMPOSE="${MIGRATE_COMPOSE:-docker-compose.migrate.yml}"

log() {
    echo -e "${GREEN}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $*"
}

error() {
    echo -e "${RED}[$(date '+%Y-%m-%d %H:%M:%S')] ERROR:${NC} $*" >&2
}

warn() {
    echo -e "${YELLOW}[$(date '+%Y-%m-%d %H:%M:%S')] WARN:${NC} $*"
}

info() {
    echo -e "${BLUE}[$(date '+%Y-%m-%d %H:%M:%S')] INFO:${NC} $*"
}

usage() {
    cat << EOF
Usage: $0 [BACKUP_DATE] [OPTIONS]

Arguments:
    BACKUP_DATE               Backup date (YYYYMMDD_HHMMSS) or "latest" (default)

Environment Variables:
    BACKUP_DIR                Backup directory (default: ./backups)
    COMPOSE_FILE              Production compose file (default: docker-compose.prod.yml)
    MIGRATE_COMPOSE           Migration compose file (default: docker-compose.migrate.yml)
    PGPASSWORD                Database password (required)
    POSTGRES_PASSWORD         Alternative password variable

Options:
    --help                    Show this help
    --dry-run                 Show what would be restored without doing it
    --skip-db                 Skip database restore
    --skip-redis              Skip Redis restore
    --skip-minio              Skip MinIO restore
    --skip-config             Skip config restore
    --force                   Skip confirmation prompts

Examples:
    $0                              # Restore latest backup
    $0 20240115_020000              # Restore specific backup
    $0 --dry-run                    # Show what would be restored
    $0 --skip-redis --skip-minio    # Restore only database

EOF
}

# Parse arguments
DRY_RUN=false
SKIP_DB=false
SKIP_REDIS=false
SKIP_MINIO=false
SKIP_CONFIG=false
FORCE=false

while [[ $# -gt 0 ]]; do
    case $1 in
        --help)
            usage
            exit 0
            ;;
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        --skip-db)
            SKIP_DB=true
            shift
            ;;
        --skip-redis)
            SKIP_REDIS=true
            shift
            ;;
        --skip-minio)
            SKIP_MINIO=true
            shift
            ;;
        --skip-config)
            SKIP_CONFIG=true
            shift
            ;;
        --force)
            FORCE=true
            shift
            ;;
        *)
            if [[ "$1" != --* ]]; then
                BACKUP_DATE="$1"
            else
                error "Unknown option: $1"
                usage
                exit 1
            fi
            shift
            ;;
    esac
done

# Check password
if [[ -z "${PGPASSWORD:-}" && -z "${POSTGRES_PASSWORD:-}" ]]; then
    error "Database password not set. Set PGPASSWORD or POSTGRES_PASSWORD environment variable."
    exit 1
fi

export PGPASSWORD="${PGPASSWORD:-${POSTGRES_PASSWORD}}"

# Find backup files
find_latest_backup() {
    local pattern="$1"
    local file=$(ls -t ${BACKUP_DIR}/${pattern} 2>/dev/null | head -1)
    echo "$file"
}

if [[ "${BACKUP_DATE}" == "latest" ]]; then
    DB_BACKUP=$(find_latest_backup "nexaai_*.dump*")
    REDIS_RDB=$(find_latest_backup "redis_*.rdb")
    REDIS_AOF=$(find_latest_backup "redis_*.aof")
    MINIO_BACKUP=$(find_latest_backup "minio_*.tar.gz")
    CONFIG_BACKUP=$(find_latest_backup "config_*.tar.gz")
    
    # Extract date from DB backup for consistent naming
    if [[ -n "$DB_BACKUP" ]]; then
        BACKUP_DATE=$(basename "$DB_BACKUP" | sed 's/nexaai_\(.*\)\.dump.*/\1/')
    else
        BACKUP_DATE=$(date +%Y%m%d_%H%M%S)
    fi
else
    DB_BACKUP="${BACKUP_DIR}/nexaai_${BACKUP_DATE}.dump"
    [[ -f "${DB_BACKUP}.gz" ]] && DB_BACKUP="${DB_BACKUP}.gz"
    [[ -f "${DB_BACKUP}.gpg" ]] && DB_BACKUP="${DB_BACKUP}.gpg"
    
    REDIS_RDB="${BACKUP_DIR}/redis_${BACKUP_DATE}.rdb"
    REDIS_AOF="${BACKUP_DIR}/redis_${BACKUP_DATE}.aof"
    MINIO_BACKUP="${BACKUP_DIR}/minio_${BACKUP_DATE}.tar.gz"
    CONFIG_BACKUP="${BACKUP_DIR}/config_${BACKUP_DATE}.tar.gz"
fi

# Verify backup files exist
verify_backups() {
    local missing=()
    
    if [[ "${SKIP_DB}" != "true" && ! -f "${DB_BACKUP}" ]]; then
        missing+=("Database backup: ${DB_BACKUP}")
    fi
    
    if [[ "${SKIP_REDIS}" != "true" ]]; then
        [[ -f "${REDIS_RDB}" ]] || missing+=("Redis RDB: ${REDIS_RDB}")
        [[ -f "${REDIS_AOF}" ]] || missing+=("Redis AOF: ${REDIS_AOF}")
    fi
    
    if [[ "${SKIP_MINIO}" != "true" && ! -f "${MINIO_BACKUP}" ]]; then
        missing+=("MinIO backup: ${MINIO_BACKUP}")
    fi
    
    if [[ "${SKIP_CONFIG}" != "true" && ! -f "${CONFIG_BACKUP}" ]]; then
        warn "Config backup not found: ${CONFIG_BACKUP}"
    fi
    
    if [[ ${#missing[@]} -gt 0 ]]; then
        error "Missing backup files:"
        for m in "${missing[@]}"; do
            error "  - $m"
        done
        exit 1
    fi
}

# Confirm restore
confirm_restore() {
    if [[ "${FORCE}" == "true" ]]; then
        return 0
    fi
    
    echo ""
    warn "=== FULL SYSTEM RESTORE ==="
    warn "This will OVERWRITE all current data!"
    echo ""
    echo "Backup date: ${BACKUP_DATE}"
    echo "Backup directory: ${BACKUP_DIR}"
    echo ""
    echo "Files to restore:"
    [[ "${SKIP_DB}" != "true" ]] && echo "  - Database: $(basename ${DB_BACKUP})"
    [[ "${SKIP_REDIS}" != "true" ]] && echo "  - Redis RDB: $(basename ${REDIS_RDB})"
    [[ "${SKIP_REDIS}" != "true" ]] && echo "  - Redis AOF: $(basename ${REDIS_AOF})"
    [[ "${SKIP_MINIO}" != "true" ]] && echo "  - MinIO: $(basename ${MINIO_BACKUP})"
    [[ "${SKIP_CONFIG}" != "true" ]] && echo "  - Config: $(basename ${CONFIG_BACKUP})"
    echo ""
    
    read -p "Are you sure you want to continue? (yes/no): " -r
    echo
    if [[ ! $REPLY =~ ^[Yy][Ee][Ss]$ ]]; then
        info "Restore cancelled"
        exit 0
    fi
}

# Restore database
restore_database() {
    if [[ "${SKIP_DB}" == "true" ]]; then
        info "Skipping database restore"
        return 0
    fi
    
    log "Restoring database from ${DB_BACKUP}..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        info "[DRY RUN] Would restore database"
        return 0
    fi
    
    # Start only database
    docker compose -f "${COMPOSE_FILE}" up -d db
    
    # Wait for database to be ready
    info "Waiting for database to be ready..."
    for i in {1..30}; do
        if docker compose -f "${COMPOSE_FILE}" exec -T db pg_isready -U nexaai -d nexaai > /dev/null 2>&1; then
            break
        fi
        sleep 2
    done
    
    # Run restore script
    ./scripts/restore_db.sh "${DB_BACKUP}" --clean --if-exists
    
    log "Database restore completed"
}

# Restore Redis
restore_redis() {
    if [[ "${SKIP_REDIS}" == "true" ]]; then
        info "Skipping Redis restore"
        return 0
    fi
    
    log "Restoring Redis..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        info "[DRY RUN] Would restore Redis"
        return 0
    fi
    
    # Start Redis
    docker compose -f "${COMPOSE_FILE}" up -d redis
    sleep 5
    
    # Copy backup files
    docker cp "${REDIS_RDB}" nexaai-redis-prod:/data/dump.rdb
    docker cp "${REDIS_AOF}" nexaai-redis-prod:/data/appendonly.aof
    
    # Fix permissions
    docker compose -f "${COMPOSE_FILE}" exec -T redis chown redis:redis /data/dump.rdb /data/appendonly.aof
    
    # Restart Redis to load data
    docker compose -f "${COMPOSE_FILE}" restart redis
    sleep 5
    
    log "Redis restore completed"
}

# Restore MinIO
restore_minio() {
    if [[ "${SKIP_MINIO}" == "true" ]]; then
        info "Skipping MinIO restore"
        return 0
    fi
    
    log "Restoring MinIO..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        info "[DRY RUN] Would restore MinIO"
        return 0
    fi
    
    # Start MinIO
    docker compose -f "${COMPOSE_FILE}" up -d minio
    sleep 10
    
    # Extract and restore
    TEMP_DIR=$(mktemp -d)
    tar -xzf "${MINIO_BACKUP}" -C "${TEMP_DIR}"
    
    # Configure mc
    docker run --rm --network host \
        -v "${TEMP_DIR}:/restore" \
        minio/mc alias set nexaai http://minio:9000 minioadmin password
    
    # Remove existing bucket contents
    docker run --rm --network host \
        minio/mc rm --recursive --force nexaai/nexaai 2>/dev/null || true
    
    # Restore
    docker run --rm --network host \
        -v "${TEMP_DIR}:/restore" \
        minio/mc mirror --overwrite /restore/minio_${BACKUP_DATE} nexaai/nexaai
    
    rm -rf "${TEMP_DIR}"
    
    log "MinIO restore completed"
}

# Restore configuration
restore_config() {
    if [[ "${SKIP_CONFIG}" == "true" || ! -f "${CONFIG_BACKUP}" ]]; then
        info "Skipping config restore"
        return 0
    fi
    
    log "Restoring configuration..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        info "[DRY RUN] Would restore config"
        return 0
    fi
    
    tar -xzf "${CONFIG_BACKUP}" -C /
    
    log "Configuration restore completed"
}

# Verify restore
verify_restore() {
    log "Verifying restore..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        info "[DRY RUN] Would verify restore"
        return 0
    fi
    
    # Start all services
    docker compose -f "${COMPOSE_FILE}" up -d
    
    # Wait for services
    info "Waiting for services to be healthy..."
    sleep 30
    
    # Check health
    for i in {1..12}; do
        if curl -sf https://localhost/health/ready > /dev/null 2>&1; then
            log "Health check passed!"
            break
        fi
        sleep 10
    done
    
    # Run verification script
    if [[ -f "./scripts/verify_data.py" ]]; then
        info "Running data verification..."
        ./scripts/verify_data.py || warn "Data verification had warnings"
    fi
    
    log "Restore verification completed"
}

main() {
    echo "=== Full System Restore ==="
    echo "Backup date: ${BACKUP_DATE}"
    echo "Backup directory: ${BACKUP_DIR}"
    echo ""
    
    verify_backups
    confirm_restore
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        info "DRY RUN MODE - No changes will be made"
    fi
    
    # Stop all services first
    log "Stopping all services..."
    docker compose -f "${COMPOSE_FILE}" down
    
    # Restore components
    restore_database
    restore_redis
    restore_minio
    restore_config
    
    # Verify
    verify_restore
    
    log "=== Full System Restore Completed ==="
    echo ""
    info "Next steps:"
    info "1. Verify application functionality"
    info "2. Check monitoring dashboards"
    info "3. Run smoke tests: ./scripts/smoke_tests.sh"
    info "4. Notify stakeholders"
}

main "$@"