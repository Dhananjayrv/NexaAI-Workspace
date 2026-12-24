#!/usr/bin/env bash
# ==============================================================================
# Rollback Script for NexaAI Workspace
# ==============================================================================
# Rolls back to a previous version of the application
# ==============================================================================

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
REGISTRY="${REGISTRY:-ghcr.io}"
ORG="${ORG:-$(basename $(git config --get remote.origin.url) .git)}"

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
Usage: $0 <target_version> [OPTIONS]

Arguments:
    target_version            Version tag to rollback to (e.g., "v1.2.3", "previous", "latest")

Options:
    --services SERVICES       Comma-separated list of services to rollback (default: all)
                              Options: backend,frontend,worker,all
    --skip-db                 Skip database rollback
    --skip-migrations         Skip migration rollback
    --dry-run                 Show what would be done without doing it
    --force                   Skip confirmation
    --help                    Show this help

Environment Variables:
    REGISTRY                  Container registry (default: ghcr.io)
    ORG                       Organization/repository (default: from git remote)
    COMPOSE_FILE              Docker compose file (default: docker-compose.prod.yml)

Examples:
    $0 previous                 # Rollback to previous version
    $0 v1.2.3                   # Rollback to specific version
    $0 v1.2.3 --services backend,worker  # Rollback only specific services
    $0 previous --dry-run       # Show what would happen

EOF
}

# Default values
TARGET_VERSION="${1:-}"
SERVICES="all"
SKIP_DB=false
SKIP_MIGRATIONS=false
DRY_RUN=false
FORCE=false

# Parse arguments
shift || true
while [[ $# -gt 0 ]]; do
    case $1 in
        --services)
            SERVICES="$2"
            shift 2
            ;;
        --skip-db)
            SKIP_DB=true
            shift
            ;;
        --skip-migrations)
            SKIP_MIGRATIONS=true
            shift
            ;;
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        --force)
            FORCE=true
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

if [[ -z "${TARGET_VERSION}" ]]; then
    error "Target version required"
    usage
    exit 1
fi

# Handle "previous" keyword
if [[ "${TARGET_VERSION}" == "previous" ]];
    # Get previous version from git tags
    PREV_TAG=$(git tag --sort=-version:refname | grep -v "^$(git describe --tags --abbrev=0)$" | head -1)
    if [[ -z "${PREV_TAG}" ]]; then
        error "No previous tag found"
        exit 1
    fi
    TARGET_VERSION="${PREV_TAG}"
    log "Previous version detected: ${TARGET_VERSION}"
fi

# Validate version format
if [[ ! "${TARGET_VERSION}" =~ ^v?[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9]+)?$ ]]; then
    warn "Version format may be incorrect: ${TARGET_VERSION}"
fi

# Parse services
IFS=',' read -ra SERVICE_ARRAY <<< "${SERVICES}"
VALID_SERVICES=("backend" "frontend" "worker")
for svc in "${SERVICE_ARRAY[@]}"; do
    if [[ "${svc}" != "all" ]] && [[ ! " ${VALID_SERVICES[@]} " =~ " ${svc} " ]]; then
        error "Invalid service: ${svc}. Valid: ${VALID_SERVICES[*]}, all"
        exit 1
    fi
done

# Confirm rollback
if [[ "${FORCE}" != "true" ]]; then
    warn "=== APPLICATION ROLLBACK ==="
    echo "Target version: ${TARGET_VERSION}"
    echo "Services: ${SERVICES}"
    echo "Skip DB: ${SKIP_DB}"
    echo "Skip Migrations: ${SKIP_MIGRATIONS}"
    echo ""
    read -p "Continue with rollback? (yes/no): " -r
    echo
    if [[ ! $REPLY =~ ^[Yy][Ee][Ss]$ ]]; then
        info "Rollback cancelled"
        exit 0
    fi
fi

# Get current version for tagging
CURRENT_VERSION=$(docker compose -f "${COMPOSE_FILE}" images --format json | jq -r '.[] | select(.Repository | contains("backend")) | .Tag' | head -1)
if [[ -z "${CURRENT_VERSION}" || "${CURRENT_VERSION}" == "<none>" ]]; then
    CURRENT_VERSION="unknown"
fi

log "Current version: ${CURRENT_VERSION}"
log "Rolling back to: ${TARGET_VERSION}"

# Tag current as failed for reference
if [[ "${DRY_RUN}" != "true" ]]; then
    for svc in backend frontend worker; do
        CURRENT_IMAGE="${REGISTRY}/${ORG}/${svc}:${CURRENT_VERSION}"
        FAILED_IMAGE="${REGISTRY}/${ORG}/${svc}:failed-$(date +%Y%m%d-%H%M%S)"
        
        if docker image inspect "${CURRENT_IMAGE}" > /dev/null 2>&1; then
            docker tag "${CURRENT_IMAGE}" "${FAILED_IMAGE}"
            log "Tagged current ${svc} as ${FAILED_IMAGE}"
        fi
    done
fi

# Pull target images
log "Pulling target images for ${TARGET_VERSION}..."
for svc in "${SERVICE_ARRAY[@]}"; do
    if [[ "${svc}" == "all" ]]; then
        SERVICES_TO_PULL=("backend" "frontend" "worker")
    else
        SERVICES_TO_PULL=("${svc}")
    fi
    
    for s in "${SERVICES_TO_PULL[@]}"; do
        TARGET_IMAGE="${REGISTRY}/${ORG}/${s}:${TARGET_VERSION}"
        
        if [[ "${DRY_RUN}" == "true" ]]; then
            info "[DRY RUN] Would pull ${TARGET_IMAGE}"
        else
            log "Pulling ${TARGET_IMAGE}..."
            docker pull "${TARGET_IMAGE}" || {
                error "Failed to pull ${TARGET_IMAGE}"
                exit 1
            }
            
            # Tag as latest for docker-compose
            docker tag "${TARGET_IMAGE}" "${REGISTRY}/${ORG}/${s}:latest"
            log "Tagged ${s}:${TARGET_VERSION} as latest"
        fi
    done
done

# Rollback database if needed
if [[ "${SKIP_DB}" != "true" && "${SKIP_MIGRATIONS}" != "true" ]]; then
    log "Checking if database migration rollback needed..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        info "[DRY RUN] Would check/rollback migrations"
    else
        # Check current migration vs target
        CURRENT_REV=$(docker compose -f "${COMPOSE_FILE}" exec -T backend uv run alembic current 2>/dev/null | tail -1 | awk '{print $1}')
        TARGET_REV=$(docker run --rm --entrypoint sh "${REGISTRY}/${ORG}/backend:${TARGET_VERSION}" -c "uv run alembic history --verbose | head -1 | awk '{print \$1}'")
        
        if [[ "${CURRENT_REV}" != "${TARGET_REV}" ]]; then
            warn "Migration revision mismatch detected"
            warn "Current: ${CURRENT_REV}, Target: ${TARGET_REV}"
            
            read -p "Rollback database migrations? (yes/no): " -r
            echo
            if [[ $REPLY =~ ^[Yy][Ee][Ss]$ ]]; then
                log "Rolling back migrations..."
                docker compose -f "${COMPOSE_FILE}" exec -T backend uv run alembic downgrade "${TARGET_REV}"
                log "Migration rollback completed"
            fi
        else
            log "Migrations match target version"
        fi
    fi
fi

# Deploy rolled back version
log "Deploying rolled back version..."
if [[ "${DRY_RUN}" == "true" ]]; then
    info "[DRY RUN] Would deploy with: docker compose -f ${COMPOSE_FILE} up -d --force-recreate"
else
    docker compose -f "${COMPOSE_FILE}" up -d --force-recreate --remove-orphans
    
    # Wait for health
    log "Waiting for services to be healthy..."
    for i in {1..30}; do
        if curl -sf https://localhost/health/ready > /dev/null 2>&1; then
            log "Services healthy!"
            break
        fi
        sleep 10
    done
    
    # Verify rollback
    DEPLOYED_VERSION=$(curl -sf https://localhost/api/v1/utils/health-check/ | jq -r '.version')
    log "Deployed version: ${DEPLOYED_VERSION}"
    
    if [[ "${DEPLOYED_VERSION}" != "${TARGET_VERSION#v}" && "${DEPLOYED_VERSION}" != "${TARGET_VERSION}" ]]; then
        warn "Version mismatch: expected ${TARGET_VERSION}, got ${DEPLOYED_VERSION}"
    else
        log "Version matches target!"
    fi
fi

# Run smoke tests
if [[ "${DRY_RUN}" != "true" ]]; then
    log "Running smoke tests..."
    if [[ -f "./scripts/smoke_tests.sh" ]]; then
        ./scripts/smoke_tests.sh || warn "Some smoke tests failed"
    fi
fi

log "=== Rollback Completed ==="
echo ""
info "Rollback summary:"
info "  From: ${CURRENT_VERSION}"
info "  To: ${TARGET_VERSION}"
info "  Services: ${SERVICES}"
echo ""
info "Next steps:"
info "1. Verify application functionality"
info "2. Check monitoring dashboards"
info "3. Notify stakeholders"
info "4. Investigate root cause of original issue"