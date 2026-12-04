#!/usr/bin/env bash
# ==============================================================================
# Smoke Tests for NexaAI Workspace
# ==============================================================================
# Quick validation of critical user flows after deployment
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

# Test counter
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

# Health checks
test_health_live() {
    curl -sf "$FRONTEND_URL/health/live" > /dev/null
}

test_health_ready() {
    curl -sf "$API_BASE/../health/ready" | jq -e '.database == "healthy" and .redis == "healthy"' > /dev/null
}

test_api_health() {
    curl -sf "$API_BASE/utils/health-check/" | jq -e '.status == "ok"' > /dev/null
}

# Authentication tests
test_login() {
    if [[ -z "$ADMIN_PASSWORD" ]]; then
        warn "ADMIN_PASSWORD not set, skipping login test"
        return 0
    fi
    
    TOKEN=$(curl -sf -X POST "$API_BASE/auth/login" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "username=$ADMIN_EMAIL&password=$ADMIN_PASSWORD" | jq -r '.access_token')
    
    [[ -n "$TOKEN" && "$TOKEN" != "null" ]]
}

test_protected_endpoint() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/users/me" | jq -e '.email' > /dev/null
}

# Workspace CRUD
test_create_workspace() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    WORKSPACE_ID=$(curl -sf -X POST "$API_BASE/workspaces" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d '{"name":"Smoke Test Workspace","description":"Created by smoke test"}' | jq -r '.id')
    
    [[ -n "$WORKSPACE_ID" && "$WORKSPACE_ID" != "null" ]]
}

test_list_workspaces() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces" | jq -e 'length > 0' > /dev/null
}

test_get_workspace() {
    if [[ -z "$TOKEN" || -z "$WORKSPACE_ID" ]]; then
        return 1
    fi
    
    curl -sf -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces/$WORKSPACE_ID" | jq -e '.name == "Smoke Test Workspace"' > /dev/null
}

test_delete_workspace() {
    if [[ -z "$TOKEN" || -z "$WORKSPACE_ID" ]]; then
        return 1
    fi
    
    curl -sf -X DELETE -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces/$WORKSPACE_ID" > /dev/null
}

# Project CRUD
test_create_project() {
    if [[ -z "$TOKEN" ]]; then
        return 1
    fi
    
    # Create a workspace first
    WS_ID=$(curl -sf -X POST "$API_BASE/workspaces" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d '{"name":"Smoke Test WS for Project","description":"Temp"}' | jq -r '.id')
    
    PROJECT_ID=$(curl -sf -X POST "$API_BASE/projects" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d "{\"workspace_id\":\"$WS_ID\",\"name\":\"Smoke Test Project\",\"description\":\"Created by smoke test\"}" | jq -r '.id')
    
    # Cleanup workspace
    curl -sf -X DELETE -H "Authorization: Bearer $TOKEN" "$API_BASE/workspaces/$WS_ID" > /dev/null
    
    [[ -n "$PROJECT_ID" && "$PROJECT_ID" != "null" ]]
}

# Conversation tests
test_create_conversation() {
    if [[ -z "$TOKEN" || -z "$PROJECT_ID" ]]; then
        return 1
    fi
    
    CONV_ID=$(curl -sf -X POST "$API_BASE/conversations" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d "{\"project_id\":\"$PROJECT_ID\",\"title\":\"Smoke Test Conversation\"}" | jq -r '.id')
    
    [[ -n "$CONV_ID" && "$CONV_ID" != "null" ]]
}

test_send_message() {
    if [[ -z "$TOKEN" || -z "$CONV_ID" ]]; then
        return 1
    fi
    
    curl -sf -X POST "$API_BASE/conversations/$CONV_ID/messages" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d '{"content":"Hello from smoke test!","role":"user"}' | jq -e '.id' > /dev/null
}

# Frontend tests
test_frontend_loads() {
    curl -sf "$FRONTEND_URL" | grep -q "NexaAI\|Workspace\|React"
}

test_frontend_assets() {
    # Check that main JS/CSS loads
    curl -sf "$FRONTEND_URL" | grep -q '\.js\|\.css'
}

# Run all tests
main() {
    echo "=== NexaAI Workspace Smoke Tests ==="
    echo "API Base: $API_BASE"
    echo "Frontend: $FRONTEND_URL"
    echo ""
    
    # Health checks
    info "Running health checks..."
    run_test "Health Live" test_health_live
    run_test "Health Ready" test_health_ready
    run_test "API Health Check" test_api_health
    
    # Auth tests
    info "Running authentication tests..."
    run_test "Admin Login" test_login
    run_test "Protected Endpoint" test_protected_endpoint
    
    # Workspace tests
    info "Running workspace CRUD tests..."
    run_test "Create Workspace" test_create_workspace
    run_test "List Workspaces" test_list_workspaces
    run_test "Get Workspace" test_get_workspace
    run_test "Delete Workspace" test_delete_workspace
    
    # Project tests
    info "Running project CRUD tests..."
    run_test "Create Project" test_create_project
    
    # Conversation tests
    info "Running conversation tests..."
    run_test "Create Conversation" test_create_conversation
    run_test "Send Message" test_send_message
    
    # Frontend tests
    info "Running frontend tests..."
    run_test "Frontend Loads" test_frontend_loads
    run_test "Frontend Assets" test_frontend_assets
    
    # Summary
    echo ""
    echo "=== Test Summary ==="
    echo -e "Passed: ${GREEN}$TESTS_PASSED${NC}"
    echo -e "Failed: ${RED}$TESTS_FAILED${NC}"
    
    if [[ $TESTS_FAILED -gt 0 ]]; then
        echo ""
        error "Some tests failed!"
        exit 1
    else
        echo ""
        log "All tests passed!"
        exit 0
    fi
}

main "$@"