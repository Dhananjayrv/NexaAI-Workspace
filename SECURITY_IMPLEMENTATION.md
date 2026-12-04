# Security Implementation Guide - NexaAI Workspace

**Contact**: kdhananjay444@gmail.com | LinkedIn: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/ | GitHub: https://github.com/Dhananjayrv

This document describes the security hardening implementation for the NexaAI Workspace application.

---

## Overview

The security implementation follows a defense-in-depth approach with multiple layers:

1. **Application Layer**: Input validation, output encoding, authentication, authorization
2. **Middleware Layer**: Security headers, request validation, IP filtering, suspicious activity detection
3. **Data Layer**: Encryption at rest, RLS policies, audit logging
4. **Infrastructure Layer**: Container hardening, network segmentation, secrets management
5. **CI/CD Layer**: SAST, SCA, secret scanning, container scanning, SBOM generation

---

## Backend Security Components

### 1. Enhanced Security Module (`backend/app/core/security.py`)

**Key Features:**
- **JWT with Token Rotation**: 15min access tokens, 7d refresh tokens with rotation
- **Device Fingerprinting**: Tokens bound to device characteristics
- **Token Family Tracking**: Revocation of entire token families on logout/password change
- **Argon2id Password Hashing**: Memory-hard hashing with configurable parameters
- **API Key Hashing with Pepper**: Argon2id + secret pepper for API keys
- **Encryption at Rest**: Fernet (AES-256-GCM) with per-field salts
- **CSRF Protection**: Double-submit cookie pattern
- **Secure Cookies**: HttpOnly, Secure, SameSite=Strict
- **Rate Limiting Tiers**: Per-endpoint tiered limits
- **Request Size Limits**: Configurable per endpoint
- **Password Strength Validation**: Configurable requirements + breach checking (HaveIBeenPwned)
- **Security Event Logging**: Structured audit trail

**Usage:**
```python
from app.core.security import (
    create_token_pair,
    rotate_refresh_token,
    verify_password,
    hash_api_key,
    encryption_service,
    log_security_event,
    SecurityEventType,
)

# Login - creates token pair with device binding
token_pair = create_token_pair(
    subject=user.id,
    request=request,
    workspace_id=workspace_id,
    requires_2fa=user.totp_enabled,
)

# Token rotation on refresh
new_tokens = rotate_refresh_token(refresh_token, request)

# Encrypt sensitive data
encrypted = encryption_service.encrypt(api_key)
decrypted = encryption_service.decrypt(encrypted)
```

### 2. Security Middleware (`backend/app/core/middleware/`)

#### SecurityHeadersMiddleware
Adds comprehensive security headers:
- CSP with nonce support
- HSTS (production only)
- X-Frame-Options: DENY
- X-Content-Type-Options: nosniff
- Referrer-Policy: strict-origin-when-cross-origin
- Permissions-Policy
- COOP, CORP, COEP

#### RequestValidationMiddleware
- Request size limits per endpoint tier
- Content-Type validation
- Input sanitization (HTML/JS encoding)
- Attack pattern detection (SQLi, XSS, path traversal, command injection)

#### IPFilterMiddleware
- CIDR-based allowlist/blocklist
- Per-endpoint rules (admin, API, health checks)
- Redis-backed dynamic lists (optional)
- Audit logging

#### SuspiciousActivityMiddleware
- Brute force detection
- Credential stuffing detection
- Token replay detection
- Device fingerprint anomalies
- Geographic velocity checks
- Automated blocking with exponential backoff

#### APIKeyValidationMiddleware
- API key extraction from header/query
- Secure verification (Argon2id + pepper)
- Per-key rate limiting
- Scope-based authorization
- Usage tracking

#### WebhookSignatureMiddleware
- Stripe, GitHub, generic HMAC verification
- Constant-time comparison
- Timestamp validation (replay prevention)
- Audit logging

### 3. Database Security

#### Encrypted Fields (`backend/app/models/encrypted_fields.py`)
```python
from app.models.encrypted_fields import (
    EncryptedString,
    EncryptedText,
    EncryptedDict,
    EncryptedAPIKey,
    EncryptedSecret,
    EncryptedPII,
    EncryptedTOTPSecret,
)

class User(Base):
    # Encrypted sensitive fields
    totp_secret = mapped_column(EncryptedTOTPSecret)
    backup_codes = mapped_column(EncryptedDict)
    api_key = mapped_column(EncryptedAPIKey)
```

#### RLS Policies (`backend/alembic/versions/001_rls_policies.py`)
Row Level Security on all 18 tenant tables:
- Users, Workspaces, WorkspaceMembers
- Projects, Conversations, Messages
- AIProviders, Files, Documents, DocumentChunks
- UsageRecords, APIKeys
- Plans, Subscriptions, BillingEvents
- AuditLogs, Invitations, Teams

Policies enforce workspace-scoped access with role-based permissions.

#### Audit Service (`backend/app/services/audit_service.py`)
- Tamper-evident hash chaining
- Automatic CRUD logging via SQLAlchemy events
- Compliance reporting (JSON/CSV export)
- Integrity verification
- Retention management

### 4. Configuration (`backend/app/core/config.py`)

Security-related settings:
```python
# JWT
ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
REFRESH_TOKEN_EXPIRE_DAYS: int = 7
ALGORITHM: str = "RS256"

# Password Hashing
PASSWORD_HASH_MEMORY_COST: int = 65536
PASSWORD_HASH_TIME_COST: int = 3
PASSWORD_HASH_PARALLELISM: int = 4

# Rate Limiting
RATE_LIMIT_ENABLED: bool = True
RATE_LIMIT_DEFAULT: str = "100/minute"
RATE_LIMIT_LOGIN: str = "10/minute"
RATE_LIMIT_CHAT: str = "30/minute"
RATE_LIMIT_FILE_UPLOAD: str = "5/minute"

# Security
SECRET_KEY: str  # Required, no default
API_KEY_PEPPER: str | None = None  # For API key hashing
ENCRYPTION_PEPPER: str | None = None  # For encryption at rest
CSP_REPORT_URI: str | None = None

# IP Filtering
IP_ALLOWLIST: list[str] | None = None
IP_BLOCKLIST: list[str] | None = None
IP_ADMIN_ALLOWLIST: list[str] | None = None
```

---

## Frontend Security Components

### Security Library (`frontend/src/lib/security.ts`)

**Key Features:**
- **CSP Nonce Generation**: For inline script safety
- **XSS Prevention**: HTML/JS/URL encoding, DOMPurify sanitization
- **Secure Token Storage**: httpOnly cookies (preferred) with memory fallback
- **Input Sanitization**: Filename, URL, email, slug sanitization
- **CSP Violation Reporting**: Automatic reporting to backend
- **Secure Auth Flows**: Login, logout, token refresh with CSRF
- **Secure Fetch Wrapper**: Auto-auth, CSRF, token refresh
- **Session Monitoring**: Inactivity timeout

**Usage:**
```typescript
import { securityUtils } from '@/lib/security';

// Sanitize user input
const safeHtml = securityUtils.sanitizeHtml(userInput);

// Secure API call
const response = await securityUtils.secureFetch('/api/v1/chat', {
  method: 'POST',
  body: JSON.stringify({ message: 'Hello' }),
});

// Login with secure cookies
await securityUtils.secureLogin(email, password, totpCode);

// Generate CSP nonce
const nonce = securityUtils.generateCspNonce();
```

---

## Infrastructure Security

### Docker Hardening (`backend/Dockerfile`, `frontend/Dockerfile`)

**Production Images:**
- Non-root users (appuser, nginx)
- Read-only root filesystem
- Dropped capabilities (CAP_DROP_ALL)
- No-new-privileges
- Minimal base images (python:slim, nginx:alpine)
- Multi-stage builds
- Health checks
- Security labels

### Production Docker Compose (`docker-compose.prod.yml`)

**Security Features:**
- Docker secrets for all credentials
- Network segmentation (frontend, backend, monitoring)
- Resource limits and reservations
- Read-only containers with tmpfs
- PgBouncer for connection pooling
- Caddy with automatic HTTPS
- Internal networks for backend services
- Monitoring stack (Prometheus, Grafana, Loki, Alertmanager)

### Network Architecture
```
Internet
    ↓
Caddy (TLS termination, security headers)
    ↓
┌─────────────┬─────────────┐
│  Frontend   │    API      │  (nexaai-frontend network)
│  (nginx)    │  (backend)  │
└─────────────┴─────────────┘
    ↓              ↓
(nexaai-backend network - internal only)
    ↓
┌─────────────┬─────────────┬─────────────┐
│    DB       │   Redis     │   MinIO     │
│  (PgBouncer)│             │             │
└─────────────┴─────────────┴─────────────┘
    ↓
(nexaai-monitoring network - internal only)
    ↓
┌─────────────┬─────────────┬─────────────┐
│ Prometheus  │  Grafana    │   Loki      │
└─────────────┴─────────────┴─────────────┘
```

---

## CI/CD Security Pipeline

### GitHub Actions Workflows

1. **CI Pipeline** (`.github/workflows/ci.yml`):
   - Linting (Ruff, MyPy, Biome)
   - Testing (Pytest, Playwright)
   - SAST (Semgrep)
   - SCA (pip-audit, npm audit)
   - Secret Scanning (Gitleaks)
   - Container Scanning (Trivy)
   - SBOM Generation (Syft)
   - Dependency Review
   - Docker Build & Push

2. **Security Pipeline** (`.github/workflows/security.yml`):
   - Dedicated security scans
   - IaC Scanning (Checkov)
   - License Compliance
   - Security Gate aggregation

### Pre-commit Hooks (`.pre-commit-config.yaml`)
- Ruff (linting + formatting)
- MyPy (type checking)
- Bandit (security linting)
- pip-audit (dependency vulnerabilities)
- detect-secrets
- Gitleaks
- Checkov (IaC)
- Hadolint (Dockerfile)
- Biome (frontend)
- Commitlint (commit messages)

---

## Compliance Documentation

### OWASP ASVS Level 2 (`COMPLIANCE.md`)
Complete checklist mapping implementation to ASVS requirements.

### Data Handling
- Classification: Public, Internal, Confidential, Restricted
- Retention policies with automated cleanup
- GDPR/CCPA compliance procedures
- Cross-border transfer safeguards

### Incident Response
- 5-phase response (Detection → Containment → Eradication → Recovery → Post-Incident)
- Severity classification (SEV-1 to SEV-4)
- Communication plans
- Runbooks for common scenarios

### Privacy by Design
- Data minimization
- Purpose limitation
- Consent management
- DPIA for high-risk processing
- User rights (access, rectification, erasure, portability)

---

## Deployment Checklist

### Pre-Deployment
- [ ] All secrets in Docker secrets / Vault
- [ ] TLS 1.3 only, HSTS enabled
- [ ] CSP with nonces configured
- [ ] CORS restricted to production domains
- [ ] Rate limiting enabled on all endpoints
- [ ] Request size limits configured
- [ ] RLS policies active on all tenant tables
- [ ] Encryption at rest for sensitive columns
- [ ] Audit logging with hash chaining
- [ ] Non-root containers, read-only rootfs
- [ ] Dropped capabilities, no-new-privileges
- [ ] Network segmentation configured
- [ ] PgBouncer configured
- [ ] Backup encryption verified
- [ ] Disaster recovery tested
- [ ] Incident response runbooks current

### Post-Deployment
- [ ] Security headers verified via scanner
- [ ] Penetration test scheduled
- [ ] Vulnerability scanning enabled
- [ ] Log monitoring configured
- [ ] Alerting rules active
- [ ] Team contacts updated

---

## Key Rotation Schedule

| Key Type | Period | Process |
|----------|--------|---------|
| JWT Signing Key | 90 days | Blue-green, 24h overlap |
| Encryption Master Key | 180 days | Batch re-encryption |
| API Key Pepper | 180 days | Re-hash on use |
| Database Password | 90 days | Rolling via Vault |
| TLS Certificates | 90 days | Auto via Let's Encrypt |
| MinIO Credentials | 90 days | Rolling update |
| Redis Password | 90 days | Rolling update |

---

## Monitoring & Alerting

### Security Metrics
- Failed login rate (alert > 10/min)
- Token refresh anomalies
- API key abuse detection
- CSP violation reports
- Audit log integrity failures
- Suspicious activity blocks

### Dashboards
- Grafana: Security overview, auth metrics, API usage
- Loki: Log aggregation, security event search
- Alertmanager: PagerDuty/Slack/Email notifications

---

## Testing Security Features

### Unit Tests
```bash
# Backend
cd backend && uv run pytest tests/unit/test_security.py -v

# Frontend
cd frontend && bun test --project=unit
```

### Integration Tests
```bash
# Test auth flows, rate limiting, middleware
cd backend && uv run pytest tests/integration/test_auth_flow.py -v
```

### Penetration Testing
```bash
# Run security audit script
python scripts/security_audit.py --report security-report.json

# Run bandit
cd backend && uv run bandit -r app -f json -o bandit-report.json

# Run semgrep
semgrep scan --config=auto --config=p/secrets backend/app
```

---

## Troubleshooting

### Common Issues

**CSP Violations:**
- Check browser console for blocked resources
- Add nonces to inline scripts
- Adjust CSP policy for legitimate external resources

**Rate Limiting False Positives:**
- Check Redis connectivity
- Verify tier configuration matches endpoint patterns
- Adjust limits for legitimate high-traffic endpoints

**Token Rotation Failures:**
- Verify device fingerprint consistency
- Check clock synchronization (NTP)
- Ensure refresh token not already used

**Audit Log Integrity Errors:**
- Verify encryption key hasn't changed
- Check for manual database modifications
- Re-verify from last known good hash

---

## References

- [OWASP ASVS 4.0](https://owasp.org/www-project-application-security-verification-standard/)
- [OWASP Top 10 2021](https://owasp.org/www-project-top-ten/)
- [NIST Cybersecurity Framework](https://www.nist.gov/cyberframework)
- [GDPR Guidelines](https://gdpr.eu/)
- [CIS Docker Benchmark](https://www.cisecurity.org/benchmark/docker)
- [Caddy Documentation](https://caddyserver.com/docs/)
- [FastAPI Security](https://fastapi.tiangolo.com/tutorial/security/)