#!/usr/bin/env bash
# ==============================================================================
# Post-Upgrade Validation Script for NexaAI Workspace
# ==============================================================================
# Comprehensive validation after deployment/upgrade
# ==============================================================================

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

API_BASE="${API_BASE:-https://localhost/api/v1}"
FRONTEND_URL="${FRONTEND_URL:-https://localhost}"
PROMETHEUS_URL="${PROMETHEUS_URL:-http://prometheus:9090}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@example.com}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-}"

log() {
    echo -e "${GREEN}[$(date '+%H:%M:%S')]${NC} $*"
}

error() {
    echo -e "${RED}[$(date '+%H:%M:%S')] ERROR:${NC} $*" >&2
}

warn() {
    echo -e "${YELLOW}[$(date '+%H:%M:%S')] WARN:${NC} $*"
}

info() {
    echo -e "${BLUE}[$(date '+%H:%M:%S')] INFO:${NC} $*"
}

TESTS_PASSED=0
TESTS_FAILED=0

pass_test() {
    ((TESTS_PASSED++))
    log "PASS: $1"
}

fail_test() {
    ((TESTS_FAILED++))
    error "FAIL: $1"
}

run_test() {
    local test_name="$1"
    shift
    if "$@"; then
        pass_test "$test_name"
        return 0
    else
        fail_test "$test_name"
        return 1
    fi
}

# Get auth token
get_token() {
    if [[ -z "$ADMIN_PASSWORD" ]]; then
        warn "ADMIN_PASSWORD not set"
        return 1
    fi
    
    TOKEN=$(curl -sf -X POST "$API_BASE/auth/login" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "username=$ADMIN_EMAIL&password=$ADMIN_PASSWORD" | jq -r '.access_token')
    
    [[ -n "$TOKEN" && "$TOKEN" != "null" ]]
}

# Health checks
test_health_live() {
    curl -sf "$FRONTEND_URL/health/live" | jq -e '.status == "ok"' > /dev/null
}

test_health_ready() {
    curl -sf "$API_BASE/../health/ready" | jq -e '.database == "healthy" and .redis == "healthy" and .minio == "healthy"' > /dev/null
}

test_api_health() {
    curl -sf "$API_BASE/utils/health-check/" | jq -e '.status == "ok"' > /dev/null
}

# Version check
test_version() {
    VERSION=$(curl -sf "$API_BASE/utils/health-check/" | jq -r '.version')
    [[ -n "$VERSION" && "$VERSION" != "null" && "$VERSION" != "dev" ]]
}

# Auth
test_login() {
    get_token
}

test_protected_endpoint() {
    [[ -n "$TOKEN" ]] && curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/users/me" | jq -e '.email' > /dev/null
}

# Core API functionality
test_workspace_crud() {
    [[ -z "$TOKEN" ]] && return 1
    
    WS_ID=$(curl -sf -X POST "$API_BASE/workspaces" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d '{"name":"Validation Test","description":"Post-upgrade validation"}' | jq -r '.id')
    
    [[ -n "$WS_ID" && "$WS_ID" != "null" ]] || return 1
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces/$WS_ID" | jq -e '.name == "Validation Test"' > /dev/null || return 1
    
    curl -sf -X DELETE -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces/$WS_ID" > /dev/null
}

test_project_crud() {
    [[ -z "$TOKEN" ]] && return 1
    
    WS_ID=$(curl -sf -X POST "$API_BASE/workspaces" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d '{"name":"Validation WS","description":"Temp"}' | jq -r '.id')
    
    PROJ_ID=$(curl -sf -X POST "$API_BASE/projects" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d "{\"workspace_id\":\"$WS_ID\",\"name\":\"Validation Project\"}" | jq -r '.id')
    
    curl -sf -X DELETE -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces/$WS_ID" > /dev/null
    
    [[ -n "$PROJ_ID" && "$PROJ_ID" != "null" ]]
}

test_conversation_flow() {
    [[ -z "$TOKEN" || -z "$PROJ_ID" ]] && return 1
    
    CONV_ID=$(curl -sf -X POST "$API_BASE/conversations" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d "{\"project_id\":\"$PROJ_ID\",\"title\":\"Validation Conversation\"}" | jq -r '.id')
    
    [[ -n "$CONV_ID" && "$CONV_ID" != "null" ]] || return 1
    
    curl -sf -X POST "$API_BASE/conversations/$CONV_ID/messages" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d '{"content":"Validation message","role":"user"}' | jq -e '.id' > /dev/null
}

# AI endpoints
test_ai_endpoints() {
    [[ -z "$TOKEN" ]] && return 1
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/ai/providers" | jq -e 'type == "array"' > /dev/null
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/ai/models" | jq -e 'type == "array"' > /dev/null
}

# File endpoints
test_file_endpoints() {
    [[ -z "$TOKEN" ]] && return 1
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/files" | jq -e 'type == "array"' > /dev/null
}

# Admin endpoints
test_admin_endpoints() {
    [[ -z "$TOKEN" ]] && return 1
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/admin/stats" | jq -e '.total_users' > /dev/null
}

# Prometheus metrics
test_prometheus_targets() {
    curl -sf "$PROMETHEUS_URL/api/v1/targets" | jq -e '.data.activeTargets[] | select(.health=="up")' > /dev/null
}

test_prometheus_backend_metrics() {
    curl -sf "$PROMETHEUS_URL/api/v1/query?query=up{job=\"backend\"}" | jq -e '.data.result[0].value[1] == "1"' > /dev/null
}

test_prometheus_database_metrics() {
    curl -sf "$PROMETHEUS_URL/api/v1/query?query=up{job=\"postgresql\"}" | jq -e '.data.result[0].value[1] == "1"' > /dev/null
}

test_prometheus_redis_metrics() {
    curl -sf "$PROMETHEUS_URL/api/v1/query?query=up{job=\"redis\"}" | jq -e '.data.result[0].value[1] == "1"' > /dev/null
}

# Error rate check
test_error_rate() {
    ERROR_RATE=$(curl -sf "$PROMETHEUS_URL/api/v1/query?query=sum(rate(http_requests_total{job=\"backend\",status=~\"5..\"}[5m]))/sum(rate(http_requests_total{job=\"backend\"}[5m]))" | jq -r '.data.result[0].value[1]')
    
    if [[ -n "$ERROR_RATE" && "$ERROR_RATE" != "null" ]]; then
        awk -v rate="$ERROR_RATE" 'BEGIN { exit (rate > 0.01) }'
    else
        return 1
    fi
}

# Latency check
test_latency() {
    LATENCY=$(curl -sf "$PROMETHEUS_URL/api/v1/query?query=histogram_quantile(0.95,sum(rate(http_request_duration_seconds_bucket{job=\"backend\"}[5m]))by(le))" | jq -r '.data.result[0].value[1]')
    
    if [[ -n "$LATENCY" && "$LATENCY" != "null" ]]; then
        awk -v lat="$LATENCY" 'BEGIN { exit (lat > 1.0) }'
    else
        return 1
    fi
}

# Database checks
test_database_connections() {
    CONN_PCT=$(curl -sf "$PROMETHEUS_URL/api/v1/query?query=pg_stat_activity_count{state=\"active\"}/pg_settings_max_connections*100" | jq -r '.data.result[0].value[1]')
    
    if [[ -n "$CONN_PCT" && "$CONN_PCT" != "null" ]]; then
        awk -v pct="$CONN_PCT" 'BEGIN { exit (pct > 80) }'
    else
        return 1
    fi
}

# Redis checks
test_redis_memory() {
    MEM_PCT=$(curl -sf "$PROMETHEUS_URL/api/v1/query?query=redis_memory_used_bytes/redis_memory_max_bytes*100" | jq -r '.data.result[0].value[1]')
    
    if [[ -n "$MEM_PCT" && "$MEM_PCT" != "null" ]]; then
        awk -v pct="$MEM_PCT" 'BEGIN { exit (pct > 85) }'
    else
        return 1
    fi
}

# MinIO checks
test_minio_disk() {
    DISK_PCT=$(curl -sf "$PROMETHEUS_URL/api/v1/query?query=minio_cluster_usage_total_bytes/minio_cluster_capacity_total_bytes*100" | jq -r '.data.result[0].value[1]')
    
    if [[ -n "$DISK_PCT" && "$DISK_PCT" != "null" ]]; then
        awk -v pct="$DISK_PCT" 'BEGIN { exit (pct > 85) }'
    else
        return 1
    fi
}

# Frontend
test_frontend_loads() {
    curl -sf "$FRONTEND_URL" | grep -q "NexaAI\|Workspace"
}

test_frontend_assets() {
    curl -sf "$FRONTEND_URL" | grep -q '\.js\|\.css'
}

# SSL/TLS
test_ssl_certificate() {
    curl -sfI "$FRONTEND_URL" 2>&1 | grep -qi "strict-transport-security"
}

test_tls_version() {
    # Check TLS 1.2 or higher
    curl -sf --tlsv1.2 "$FRONTEND_URL" > /dev/null
}

# Security headers
test_security_headers() {
    HEADERS=$(curl -sfI "$FRONTEND_URL")
    echo "$HEADERS" | grep -qi "x-frame-options"
    echo "$HEADERS" | grep -qi "x-content-type-options"
    echo "$HEADERS" | grep -qi "content-security-policy"
}

# Docker health
test_docker_services_healthy() {
    UNHEALTHY=$(docker compose -f docker-compose.prod.yml ps --format json | jq -r 'select(.Health != "healthy") | .Name' | wc -l)
    [[ $UNHEALTHY -eq 0 ]]
}

main() {
    echo "=== Post-Upgrade Validation ==="
    echo "API: $API_BASE"
    echo "Frontend: $FRONTEND_URL"
    echo "Prometheus: $PROMETHEUS_URL"
    echo ""
    
    # Health checks
    info "Running health checks..."
    run_test "Health Live" test_health_live
    run_test "Health Ready" test_health_ready
    run_test "API Health Check" test_api_health
    run_test "Version Check" test_version
    
    # Auth
    info "Running authentication tests..."
    run_test "Admin Login" test_login
    run_test "Protected Endpoint" test_protected_endpoint
    
    # Core functionality
    info "Running core functionality tests..."
    run_test "Workspace CRUD" test_workspace_crud
    run_test "Project CRUD" test_project_crud
    run_test "Conversation Flow" test_conversation_flow
    run_test "AI Endpoints" test_ai_endpoints
    run_test "File Endpoints" test_file_endpoints
    run_test "Admin Endpoints" test_admin_endpoints
    
    # Prometheus metrics
    info "Checking Prometheus metrics..."
    run_test "Prometheus Targets Up" test_prometheus_targets
    run_test "Backend Metrics" test_prometheus_backend_metrics
    run_test "Database Metrics" test_prometheus_database_metrics
    run_test "Redis Metrics" test_prometheus_redis_metrics
    
    # Performance
    info "Checking performance metrics..."
    run_test "Error Rate < 1%" test_error_rate
    run_test "Latency P95 < 1s" test_latency
    
    # Infrastructure
    info "Checking infrastructure..."
    run_test "Database Connections < 80%" test_database_connections
    run_test "Redis Memory < 85%" test_redis_memory
    run_test "MinIO Disk < 85%" test_minio_disk
    
    # Frontend
    info "Checking frontend..."
    run_test "Frontend Loads" test_frontend_loads
    run_test "Frontend Assets" test_frontend_assets
    
    # Security
    info "Checking security..."
    run_test "SSL Certificate" test_ssl_certificate
    run_test "TLS 1.2+" test_tls_version
    run_test "Security Headers" test_security_headers
    
    # Docker
    info "Checking Docker services..."
    run_test "All Services Healthy" test_docker_services_healthy
    
    # Summary
    echo ""
    echo "=== Validation Summary ==="
    echo -e "Passed: ${GREEN}$TESTS_PASSED${NC}"
    echo -e "Failed: ${RED}$TESTS_FAILED${NC}"
    
    if [[ $TESTS_FAILED -gt 0 ]]; then
        echo ""
        error "Validation failed!"
        exit 1
    else
        echo ""
        log "All validations passed!"
        exit 0
    fi
}

main "$@"