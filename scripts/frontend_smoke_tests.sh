#!/usr/bin/env bash
# ==============================================================================
# Frontend Smoke Tests for NexaAI Workspace
# ==============================================================================
# Runs Playwright tests against deployed frontend
# ==============================================================================

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

FRONTEND_URL="${FRONTEND_URL:-https://localhost}"
API_URL="${API_URL:-https://localhost/api/v1}"
HEADLESS="${HEADLESS:-true}"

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

# Check if we're in the frontend directory
if [[ ! -f "package.json" ]] || ! grep -q "nexai-frontend" package.json 2>/dev/null; then
    if [[ -d "frontend" ]]; then
        cd frontend
    else
        error "Not in project root or frontend directory"
        exit 1
    fi
fi

# Check if Playwright is installed
if ! command -v bunx &> /dev/null && ! command -v npx &> /dev/null; then
    error "Bun or Node.js not found"
    exit 1
fi

PLAYWRIGHT_CMD="${PLAYWRIGHT_CMD:-bunx playwright}"

# Install Playwright if needed
if ! $PLAYWRIGHT_CMD --version &> /dev/null; then
    info "Installing Playwright..."
    $PLAYWRIGHT_CMD install --with-deps chromium
fi

# Create test file
cat > /tmp/smoke-test.spec.ts << 'EOF'
import { test, expect } from '@playwright/test';

const FRONTEND_URL = process.env.FRONTEND_URL || 'https://localhost';
const API_URL = process.env.API_URL || 'https://localhost/api/v1';

test.describe('Frontend Smoke Tests', () => {
  test.beforeEach(async ({ page }) => {
    // Set longer timeout for CI
    test.setTimeout(60000);
  });

  test('Home page loads', async ({ page }) => {
    await page.goto(FRONTEND_URL, { waitUntil: 'networkidle' });
    await expect(page).toHaveTitle(/NexaAI|Workspace/);
  });

  test('Login page accessible', async ({ page }) => {
    await page.goto(`${FRONTEND_URL}/login`, { waitUntil: 'networkidle' });
    await expect(page.locator('input[type="email"]')).toBeVisible();
    await expect(page.locator('input[type="password"]')).toBeVisible();
    await expect(page.locator('button[type="submit"]')).toBeVisible();
  });

  test('Register page accessible', async ({ page }) => {
    await page.goto(`${FRONTEND_URL}/register`, { waitUntil: 'networkidle' });
    await expect(page.locator('input[type="email"]')).toBeVisible();
  });

  test('API health endpoint accessible', async ({ page }) => {
    const response = await page.request.get(`${API_URL}/../health/live`);
    expect(response.ok()).toBeTruthy();
    const data = await response.json();
    expect(data.status).toBe('ok');
  });

  test('API ready endpoint accessible', async ({ page }) => {
    const response = await page.request.get(`${API_URL}/../health/ready`);
    expect(response.ok()).toBeTruthy();
    const data = await response.json();
    expect(data.database).toBe('healthy');
    expect(data.redis).toBe('healthy');
  });

  test('Static assets load', async ({ page }) => {
    await page.goto(FRONTEND_URL, { waitUntil: 'networkidle' });
    
    // Check for JS and CSS
    const scripts = await page.locator('script[src]').count();
    const styles = await page.locator('link[rel="stylesheet"]').count();
    
    expect(scripts + styles).toBeGreaterThan(0);
  });

  test('No console errors on load', async ({ page }) => {
    const errors: string[] = [];
    page.on('console', msg => {
      if (msg.type() === 'error') {
        errors.push(msg.text());
      }
    });
    
    await page.goto(FRONTEND_URL, { waitUntil: 'networkidle' });
    await page.waitForTimeout(2000);
    
    // Filter out known benign errors
    const criticalErrors = errors.filter(e => 
      !e.includes('favicon') && 
      !e.includes('manifest') &&
      !e.includes('DevTools')
    );
    
    expect(criticalErrors.length).toBe(0);
  });

  test('Responsive design works', async ({ page }) => {
    // Mobile
    await page.setViewportSize({ width: 375, height: 667 });
    await page.goto(FRONTEND_URL, { waitUntil: 'networkidle' });
    await expect(page.locator('body')).toBeVisible();
    
    // Tablet
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.goto(FRONTEND_URL, { waitUntil: 'networkidle' });
    await expect(page.locator('body')).toBeVisible();
    
    // Desktop
    await page.setViewportSize({ width: 1920, height: 1080 });
    await page.goto(FRONTEND_URL, { waitUntil: 'networkidle' });
    await expect(page.locator('body')).toBeVisible();
  });

  test('Navigation works', async ({ page }) => {
    await page.goto(FRONTEND_URL, { waitUntil: 'networkidle' });
    
    // Check for navigation elements
    const nav = page.locator('nav, [role="navigation"], header');
    await expect(nav.first()).toBeVisible();
  });
});
EOF

# Run tests
info "Running frontend smoke tests..."
info "Frontend URL: $FRONTEND_URL"
info "API URL: $API_URL"

FRONTEND_URL="$FRONTEND_URL" API_URL="$API_URL" \
  $PLAYWRIGHT_CMD test /tmp/smoke-test.spec.ts \
  --project=chromium \
  --headed=$([[ "$HEADLESS" != "true" ]] && echo "true" || echo "false") \
  --reporter=line \
  --timeout=60000

EXIT_CODE=$?

# Cleanup
rm -f /tmp/smoke-test.spec.ts

if [[ $EXIT_CODE -eq 0 ]]; then
    log "Frontend smoke tests passed!"
else
    error "Frontend smoke tests failed!"
fi

exit $EXIT_CODE