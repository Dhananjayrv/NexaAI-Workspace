#!/usr/bin/env bash
# ==============================================================================
# Database Restore Script for NexaAI Workspace
# ==============================================================================
# Restores a PostgreSQL database from a pg_dump custom format backup
# ==============================================================================

set -euo pipefail

# Default values
DB_HOST="${DB_HOST:-db}"
DB_PORT="${DB_PORT:-5432}"
DB_USER="${DB_USER:-nexaai}"
DB_NAME="${DB_NAME:-nexaai}"
JOBS="${JOBS:-4}"
CLEAN="${CLEAN:-false}"
NO_OWNER="${NO_OWNER:-false}"
NO_PRIVILEGES="${NO_PRIVILEGES:-false}"
IF_EXISTS="${IF_EXISTS:-false}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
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

info() {
    echo -e "${BLUE}[$(date '+%Y-%m-%d %H:%M:%S')] INFO:${NC} $*"
}

usage() {
    cat << EOF
Usage: $0 <backup_file> [OPTIONS]

Arguments:
    backup_file               Path to backup file (.dump or .dump.gpg)

Options:
    -h, --host HOST           Database host (default: db)
    -P, --port PORT           Database port (default: 5432)
    -u, --user USER           Database user (default: nexaai)
    -d, --database DB         Database name (default: nexaai)
    -j, --jobs N              Parallel jobs (default: 4)
    --clean                   Clean (drop) database objects before restore
    --no-owner                Skip ownership restoration
    --no-privileges           Skip privileges restoration
    --if-exists               Use IF EXISTS when dropping objects
    --help                    Show this help

Environment Variables:
    PGPASSWORD                Database password (required)
    POSTGRES_PASSWORD         Alternative password variable

Examples:
    $0 ./backups/nexaai_20240115_020000.dump
    $0 ./backups/nexaai_20240115_020000.dump --clean --no-owner
    $0 ./backups/nexaai_20240115_020000.dump.gpg (auto-decrypts if gpg available)

EOF
}

# Check arguments
if [[ $# -lt 1 ]]; then
    usage
    exit 1
fi

BACKUP_FILE="$1"
shift

# Parse remaining arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--host)
            DB_HOST="$2"
            shift 2
            ;;
        -P|--port)
            DB_PORT="$2"
            shift 2
            ;;
        -u|--user)
            DB_USER="$2"
            shift 2
            ;;
        -d|--database)
            DB_NAME="$2"
            shift 2
            ;;
        -j|--jobs)
            JOBS="$2"
            shift 2
            ;;
        --clean)
            CLEAN="true"
            shift
            ;;
        --no-owner)
            NO_OWNER="true"
            shift
            ;;
        --no-privileges)
            NO_PRIVILEGES="true"
            shift
            ;;
        --if-exists)
            IF_EXISTS="true"
            shift
            ;;
        --help)
            usage
            exit 0
            ;;
        *)
            error "Unknown option: $1"
            usage
            exit 1
            ;;
    esac
done

# Check backup file exists
if [[ ! -f "${BACKUP_FILE}" ]]; then
    error "Backup file not found: ${BACKUP_FILE}"
    exit 1
fi

# Check password
if [[ -z "${PGPASSWORD:-}" && -z "${POSTGRES_PASSWORD:-}" ]]; then
    error "Database password not set. Set PGPASSWORD or POSTGRES_PASSWORD environment variable."
    exit 1
fi

export PGPASSWORD="${PGPASSWORD:-${POSTGRES_PASSWORD}}"

# Check pg_restore
if ! command -v pg_restore &> /dev/null; then
    error "pg_restore not found. Install postgresql-client package."
    exit 1
fi

# Handle encrypted backup
RESTORE_FILE="${BACKUP_FILE}"
if [[ "${BACKUP_FILE}" == *.gpg ]]; then
    if ! command -v gpg &> /dev/null; then
        error "GPG not found. Install gnupg package to decrypt backup."
        exit 1
    fi
    
    log "Decrypting backup..."
    RESTORE_FILE="${BACKUP_FILE%.gpg}"
    gpg --decrypt --output "${RESTORE_FILE}" "${BACKUP_FILE}"
    
    if [[ $? -ne 0 ]]; then
        error "Decryption failed!"
        exit 1
    fi
    
    log "Backup decrypted: ${RESTORE_FILE}"
fi

# Verify backup file
log "Verifying backup file..."
pg_restore --list "${RESTORE_FILE}" > /dev/null
if [[ $? -ne 0 ]]; then
    error "Backup file verification failed!"
    exit 1
fi

log "Starting restore of ${DB_NAME} on ${DB_HOST}:${DB_PORT}"
info "Backup file: ${RESTORE_FILE}"
info "Jobs: ${JOBS}"

# Build pg_restore command
RESTORE_CMD="pg_restore \
    -h ${DB_HOST} \
    -p ${DB_PORT} \
    -U ${DB_USER} \
    -d ${DB_NAME} \
    -j ${JOBS} \
    --verbose"

if [[ "${CLEAN}" == "true" ]]; then
    RESTORE_CMD="${RESTORE_CMD} --clean"
fi

if [[ "${IF_EXISTS}" == "true" ]]; then
    RESTORE_CMD="${RESTORE_CMD} --if-exists"
fi

if [[ "${NO_OWNER}" == "true" ]]; then
    RESTORE_CMD="${RESTORE_CMD} --no-owner"
fi

if [[ "${NO_PRIVILEGES}" == "true" ]]; then
    RESTORE_CMD="${RESTORE_CMD} --no-privileges"
fi

RESTORE_CMD="${RESTORE_CMD} ${RESTORE_FILE}"

# Execute restore
log "Executing restore..."
eval "${RESTORE_CMD}"

RESTORE_EXIT=$?

# Cleanup decrypted file if we created one
if [[ "${BACKUP_FILE}" == *.gpg && -f "${RESTORE_FILE}" ]]; then
    rm -f "${RESTORE_FILE}"
    log "Cleaned up decrypted file"
fi

if [[ ${RESTORE_EXIT} -eq 0 ]]; then
    log "Restore completed successfully!"
else
    error "Restore failed with exit code ${RESTORE_EXIT}!"
    exit ${RESTORE_EXIT}
fi