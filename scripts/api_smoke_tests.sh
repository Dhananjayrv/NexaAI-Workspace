#!/usr/bin/env bash
# ==============================================================================
# API Smoke Tests for NexaAI Workspace
# ==============================================================================
# Validates critical API endpoints after deployment
# ==============================================================================

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

API_BASE="${API_BASE:-https://localhost/api/v1}"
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

# Public endpoints
test_openapi_docs() {
    curl -sf "$API_BASE/../docs" | grep -q "swagger\|openapi"
}

test_openapi_json() {
    curl -sf "$API_BASE/../openapi.json" | jq -e '.openapi' > /dev/null
}

test_health_live() {
    curl -sf "$API_BASE/../health/live" | jq -e '.status == "ok"' > /dev/null
}

test_health_ready() {
    curl -sf "$API_BASE/../health/ready" | jq -e '.database == "healthy" and .redis == "healthy"' > /dev/null
}

# Auth endpoints
test_login() {
    get_token
}

test_refresh_token() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    REFRESH_TOKEN=$(curl -sf -X POST "$API_BASE/auth/login" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "username=$ADMIN_EMAIL&password=$ADMIN_PASSWORD" | jq -r '.refresh_token')
    
    [[ -n "$REFRESH_TOKEN" && "$REFRESH_TOKEN" != "null" ]]
}

test_token_refresh() {
    if [[ -z "$REFRESH_TOKEN" ]]; then
        return 1
    fi
    
    NEW_TOKEN=$(curl -sf -X POST "$API_BASE/auth/refresh" \
        -H "Content-Type: application/json" \
        -d "{\"refresh_token\":\"$REFRESH_TOKEN\"}" | jq -r '.access_token')
    
    [[ -n "$NEW_TOKEN" && "$NEW_TOKEN" != "null" ]]
}

# Protected endpoints
test_get_current_user() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/users/me" | jq -e '.email == "'"$ADMIN_EMAIL"'"' > /dev/null
}

test_get_users() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/users" | jq -e 'length >= 1' > /dev/null
}

# Workspace endpoints
test_list_workspaces() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces" | jq -e 'type == "array"' > /dev/null
}

test_create_workspace() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    WS_ID=$(curl -sf -X POST "$API_BASE/workspaces" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d '{"name":"API Smoke Test","description":"Test workspace"}' | jq -r '.id')
    
    [[ -n "$WS_ID" && "$WS_ID" != "null" ]]
}

test_get_workspace() {
    if [[ -z "$TOKEN" || -z "$WS_ID" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces/$WS_ID" | jq -e '.name == "API Smoke Test"' > /dev/null
}

test_update_workspace() {
    if [[ -z "$TOKEN" || -z "$WS_ID" ]]; then
        return 1
    fi
    
    curl -sf -X PATCH -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d '{"description":"Updated by smoke test"}' \
        "$API_BASE/workspaces/$WS_ID" | jq -e '.description == "Updated by smoke test"' > /dev/null
}

test_delete_workspace() {
    if [[ -z "$TOKEN" || -z "$WS_ID" ]]; then
        return 1
    fi
    
    curl -sf -X DELETE -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces/$WS_ID" > /dev/null
}

# Project endpoints
test_list_projects() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/projects" | jq -e 'type == "array"' > /dev/null
}

# Conversation endpoints
test_list_conversations() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/conversations" | jq -e 'type == "array"' > /dev/null
}

# AI endpoints
test_ai_providers() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/ai/providers" | jq -e 'type == "array"' > /dev/null
}

test_ai_models() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/ai/models" | jq -e 'type == "array"' > /dev/null
}

# File endpoints
test_list_files() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/files" | jq -e 'type == "array"' > /dev/null
}

# Admin endpoints (if superuser)
test_admin_stats() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/admin/stats" | jq -e '.total_users' > /dev/null
}

test_admin_users() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/admin/users" | jq -e 'length >= 1' > /dev/null
}

# Rate limiting check
test_rate_limit_headers() {
    # Make a request and check for rate limit headers
    curl -sf -I -H "Authorization: Bearer $TOKEN" "$API_BASE/users/me" | grep -qi "x-ratelimit"
}

# CORS check
test_cors_headers() {
    curl -sf -X OPTIONS -H "Origin: https://localhost" -H "Access-Control-Request-Method: GET" "$API_BASE/users/me" | grep -qi "access-control-allow"
}

main() {
    echo "=== API Smoke Tests ==="
    echo "API Base: $API_BASE"
    echo ""
    
    # Public endpoints
    info "Testing public endpoints..."
    run_test "OpenAPI Docs" test_openapi_docs
    run_test "OpenAPI JSON" test_openapi_json
    run_test "Health Live" test_health_live
    run_test "Health Ready" test_health_ready
    
    # Auth
    info "Testing authentication..."
    run_test "Login" test_login
    run_test "Refresh Token" test_refresh_token
    run_test "Token Refresh" test_token_refresh
    
    # Protected
    info "Testing protected endpoints..."
    run_test "Get Current User" test_get_current_user
    run_test "Get Users" test_get_users
    
    # Workspace CRUD
    info "Testing workspace CRUD..."
    run_test "List Workspaces" test_list_workspaces
    run_test "Create Workspace" test_create_workspace
    run_test "Get Workspace" test_get_workspace
    run_test "Update Workspace" test_update_workspace
    run_test "Delete Workspace" test_delete_workspace
    
    # Other endpoints
    info "Testing other endpoints..."
    run_test "List Projects" test_list_projects
    run_test "List Conversations" test_list_conversations
    run_test "AI Providers" test_ai_providers
    run_test "AI Models" test_ai_models
    run_test "List Files" test_list_files
    
    # Admin
    info "Testing admin endpoints..."
    run_test "Admin Stats" test_admin_stats
    run_test "Admin Users" test_admin_users
    
    # Security headers
    info "Testing security headers..."
    run_test "Rate Limit Headers" test_rate_limit_headers
    run_test "CORS Headers" test_cors_headers
    
    # Summary
    echo ""
    echo "=== Test Summary ==="
    echo -e "Passed: ${GREEN}$TESTS_PASSED${NC}"
    echo -e "Failed: ${RED}$TESTS_FAILED${NC}"
    
    if [[ $TESTS_FAILED -gt 0 ]]; then
        exit 1
    else
        exit 0
    fi
}

main "$@"