#!/usr/bin/env bash
# ==============================================================================
# Database Backup Script for NexaAI Workspace
# ==============================================================================
# Creates a compressed, parallel backup of the PostgreSQL database
# ==============================================================================

set -euo pipefail

# Default values
DB_HOST="${DB_HOST:-db}"
DB_PORT="${DB_PORT:-5432}"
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
Usage: $0 [OPTIONS]

Options:
    -h, --host HOST           Database host (default: db)
    -P, --port PORT           Database port (default: 5432)
    -u, --user USER           Database user (default: nexaai)
    -d, --database DB         Database name (default: nexaai)
    -o, --output-dir DIR      Output directory (default: ./backups)
    -c, --compress LEVEL      Compression level 0-9 (default: 9)
    -j, --jobs N              Parallel jobs (default: 4)
    -r, --retention DAYS      Retention days (default: 30)
    --upload-s3               Upload to S3 (requires AWS CLI)
    --s3-bucket BUCKET        S3 bucket name
    --encrypt                 Encrypt with GPG (requires GPG_KEY)
    --gpg-key KEY             GPG key for encryption
    --help                    Show this help

Environment Variables:
    PGPASSWORD                Database password (required)
    POSTGRES_PASSWORD         Alternative password variable

Examples:
    $0
    $0 --host localhost --upload-s3 --s3-bucket my-backups
    $0 --encrypt --gpg-key "user@example.com"
    PGPASSWORD=secret $0 --retention 7

EOF
}

# Parse arguments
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
        -o|--output-dir)
            OUTPUT_DIR="$2"
            shift 2
            ;;
        -c|--compress)
            COMPRESS_LEVEL="$2"
            shift 2
            ;;
        -j|--jobs)
            JOBS="$2"
            shift 2
            ;;
        -r|--retention)
            RETENTION_DAYS="$2"
            shift 2
            ;;
        --upload-s3)
            UPLOAD_S3="true"
            shift
            ;;
        --s3-bucket)
            S3_BUCKET="$2"
            shift 2
            ;;
        --encrypt)
            ENCRYPT="true"
            shift
            ;;
        --gpg-key)
            GPG_KEY="$2"
            shift 2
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

# Check password
if [[ -z "${PGPASSWORD:-}" && -z "${POSTGRES_PASSWORD:-}" ]]; then
    error "Database password not set. Set PGPASSWORD or POSTGRES_PASSWORD environment variable."
    exit 1
fi

# Use POSTGRES_PASSWORD if PGPASSWORD not set
export PGPASSWORD="${PGPASSWORD:-${POSTGRES_PASSWORD}}"

# Check pg_dump
if ! command -v pg_dump &> /dev/null; then
    error "pg_dump not found. Install postgresql-client package."
    exit 1
fi

# Create output directory
mkdir -p "${OUTPUT_DIR}"

# Timestamp
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="nexaai_${TIMESTAMP}.dump"
BACKUP_PATH="${OUTPUT_DIR}/${BACKUP_FILE}"

log "Starting backup of ${DB_NAME} from ${DB_HOST}:${DB_PORT}"
info "Output: ${BACKUP_PATH}"
info "Compression: ${COMPRESS_LEVEL}, Jobs: ${JOBS}"

# Run backup
pg_dump \
    -h "${DB_HOST}" \
    -p "${DB_PORT}" \
    -U "${DB_USER}" \
    -d "${DB_NAME}" \
    -Fc \
    -Z "${COMPRESS_LEVEL}" \
    -j "${JOBS}" \
    -f "${BACKUP_PATH}"

if [[ $? -ne 0 ]]; then
    error "Backup failed!"
    exit 1
fi

# Get backup size
BACKUP_SIZE=$(du -h "${BACKUP_PATH}" | cut -f1)
log "Backup completed: ${BACKUP_FILE} (${BACKUP_SIZE})"

# Encrypt if requested
if [[ "${ENCRYPT}" == "true" && -n "${GPG_KEY}" ]]; then
    log "Encrypting backup..."
    if ! command -v gpg &> /dev/null; then
        error "GPG not found. Install gnupg package."
        exit 1
    fi
    
    gpg --trust-model always --encrypt --recipient "${GPG_KEY}" \
        --output "${BACKUP_PATH}.gpg" "${BACKUP_PATH}"
    
    if [[ $? -eq 0 ]]; then
        rm "${BACKUP_PATH}"
        BACKUP_PATH="${BACKUP_PATH}.gpg"
        BACKUP_FILE="${BACKUP_FILE}.gpg"
        log "Backup encrypted: ${BACKUP_FILE}"
    else
        error "Encryption failed!"
        exit 1
    fi
fi

# Upload to S3 if requested
if [[ "${UPLOAD_S3}" == "true" && -n "${S3_BUCKET}" ]]; then
    log "Uploading to S3..."
    if ! command -v aws &> /dev/null; then
        warn "AWS CLI not found, skipping S3 upload"
    else
        aws s3 cp "${BACKUP_PATH}" "s3://${S3_BUCKET}/postgres/${BACKUP_FILE}" \
            --storage-class GLACIER_IR
        
        if [[ $? -eq 0 ]]; then
            log "Uploaded to s3://${S3_BUCKET}/postgres/${BACKUP_FILE}"
        else
            error "S3 upload failed!"
            exit 1
        fi
    fi
fi

# Cleanup old backups
log "Cleaning up backups older than ${RETENTION_DAYS} days..."
find "${OUTPUT_DIR}" -name 'nexaai_*.dump*' -mtime +${RETENTION_DAYS} -delete

log "Backup process completed successfully!"