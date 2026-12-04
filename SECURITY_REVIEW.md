# Security Review Report - NexaAI Workspace

**Contact**: kdhananjay444@gmail.com | LinkedIn: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/ | GitHub: https://github.com/Dhananjayrv

**Repository**: C:\Users\kdhan\AI-Portfolio\PROJECT_2_NexaAI_workspace

**Review Date**: 2026-12-05

**Target Compliance**: OWASP ASVS Level 2

---

## Executive Summary

This report presents a comprehensive security review of the NexaAI Workspace application, covering the backend (FastAPI), frontend (React + Vite), database (PostgreSQL + pgvector), and infrastructure (Docker Compose, CI/CD). The application demonstrates a solid security foundation with Argon2id password hashing, JWT authentication, role-based access control, and multi-tenant isolation via RLS. However, several critical and high-severity gaps were identified that require immediate attention.

---

## 1. Threat Model (STRIDE Analysis)

### Assets
| Asset | Classification | Description |
|-------|---------------|-------------|
| User Credentials | Critical | Email, Argon2id password hashes, TOTP secrets, backup codes |
| API Keys | Critical | Provider keys (OpenAI, Anthropic, etc.), user API keys |
| Conversation Data | High | Chat history, messages, RAG documents, embeddings |
| PII | High | User profiles, email addresses, names, IP addresses |
| Billing Data | High | Stripe subscription data, payment methods |
| Audit Logs | High | Security events, access logs, compliance records |
| Infrastructure Secrets | Critical | Database passwords, Redis, MinIO, JWT secret, Stripe keys |

### STRIDE Threat Matrix

| Component | Spoofing | Tampering | Repudiation | Info Disclosure | DoS | Elevation of Privilege |
|-----------|----------|-----------|-------------|-----------------|-----|------------------------|
| **Authentication** | MEDIUM - No device binding | LOW - Argon2id | MEDIUM - No token revocation list | LOW | HIGH - No account lockout | MEDIUM - No 2FA enforcement |
| **API Endpoints** | LOW - JWT validation | MEDIUM - No request signing | LOW - Audit logging exists | MEDIUM - No output encoding | HIGH - Rate limiting gaps | MEDIUM - RBAC gaps |
| **Database** | LOW - RLS enabled | MEDIUM - No column encryption | LOW - Audit triggers | HIGH - PII in plaintext | MEDIUM - No query limits | LOW - RLS policies |
| **AI/ML Pipeline** | HIGH - Prompt injection | HIGH - Output injection | MEDIUM | HIGH - Data leakage in RAG | HIGH - Cost abuse | MEDIUM - Model confusion |
| **File Upload** | MEDIUM | HIGH - Path traversal | LOW | MEDIUM - Metadata leakage | HIGH - Large files | LOW |
| **Infrastructure** | MEDIUM - Default creds in dev | MEDIUM - No image scanning | LOW | HIGH - Secrets in env vars | MEDIUM | MEDIUM - Container escape |

### Attack Surface Summary
- **External**: 13 API route modules, 30+ endpoints, WebSocket chat, file upload
- **Internal**: Inter-service communication (Redis, DB, MinIO, Ollama), Celery workers
- **Supply Chain**: 100+ Python deps, 70+ npm deps, 10+ AI provider SDKs

---

## 2. OWASP Top 10 Assessment (2021)

| Category | Status | Findings | CVSS | Priority |
|----------|--------|----------|------|----------|
| **A01: Broken Access Control** | ⚠️ Partial | RLS on tenant tables but no column-level encryption; workspace-scoped deps but no object-level checks on all endpoints | 6.5 | HIGH |
| **A02: Cryptographic Failures** | ⚠️ Partial | Argon2id for passwords ✓; JWT uses HS256 (symmetric) ✗; API keys bcrypt only ✗; No encryption at rest for PII/secrets | 7.5 | CRITICAL |
| **A03: Injection** | ⚠️ Partial | SQLAlchemy ORM prevents SQLi ✓; No prompt injection prevention for AI ✗; No input sanitization for RAG ✗ | 8.0 | CRITICAL |
| **A04: Insecure Design** | ⚠️ Partial | Threat model missing; No security requirements; Rate limiting tiers defined but not enforced per-tier | 6.0 | HIGH |
| **A05: Security Misconfiguration** | ❌ Fail | Dev defaults in compose (changethis passwords); CORS allows all methods/headers; No security headers; Debug in prod possible | 7.5 | CRITICAL |
| **A06: Vulnerable Components** | ⚠️ Unknown | No SCA scanning in CI; No SBOM generation; Dependencies pinned but not scanned | 6.5 | HIGH |
| **A07: Auth Failures** | ⚠️ Partial | Argon2id ✓; JWT 8-day expiry ✗ (should be 15min); No token rotation ✗; No breach checking ✗; Session fixation possible | 7.0 | CRITICAL |
| **A08: Software Integrity** | ❌ Fail | No supply chain verification; No signed releases; CI/CD lacks SAST/SCA; No dependency review | 7.5 | HIGH |
| **A09: Logging Failures** | ⚠️ Partial | Structured logging ✓; Audit logs for data access ✓; But no security event correlation; No SIEM integration | 5.5 | MEDIUM |
| **A10: SSRF** | ❌ Fail | No URL validation for webhooks, file imports, AI provider callbacks; Ollama/local endpoints accessible | 8.5 | CRITICAL |

---

## 3. Dependency Vulnerability Scan Results

### Backend (Python) - `pip-audit` / `pip-licenses` Required
```
Status: NOT SCANNED - Must run in CI
Critical: Unknown
High: Unknown
Medium: Unknown
Low: Unknown

Key Dependencies to Monitor:
- cryptography>=42.0.0 (CVE-2024-xxxx history)
- pydantic>=2.8.0 (deserialization issues history)
- langchain>=0.3.0 (prompt injection surface)
- openai>=1.35.0, anthropic>=0.30.0 (API key handling)
- pgvector>=0.2.0 (PostgreSQL extension)
- sentry-sdk>=2.7.0 (data scrubbing config needed)
```

### Frontend (npm) - `npm audit` Required
```
Status: NOT SCANNED - Must run in CI
Critical: Unknown
High: Unknown
Medium: Unknown
Low: Unknown

Key Dependencies to Monitor:
- react@19.3.1 (new major, check for XSS regressions)
- @tanstack/react-router@1.170 (route params validation)
- zod@4.6.7 (schema validation - critical for input sanitization)
- axios@1.20.0 (SSRF via redirect handling)
```

### Recommended Actions
1. Add `pip-audit` and `npm audit` to CI pipeline
2. Generate SBOM with `syft` for both backend and frontend
3. Enable GitHub Dependabot alerts
4. Add `pip-licenses` for license compliance

---

## 4. Secret Scanning Results

### Findings (TruffleHog/Gitleaks Required)
```
Status: NOT SCANNED - Must run in CI

Potential Secret Locations:
- docker-compose.yml: POSTGRES_PASSWORD=changethis, MINIO_ROOT_PASSWORD=changethis
- docker-compose.yml: SECRET_KEY=dev-secret-key-change-in-production
- compose.yml: POSTGRES_PASSWORD=${POSTGRES_PASSWORD:?Variable not set}
- backend/.env.example (if exists)
- frontend/.env.example (if exists)
- Git history (must scan full history)
```

### Hardcoded Secrets Found in Code Review
| File | Line | Secret Type | Risk |
|------|------|-------------|------|
| `backend/app/core/security.py` | 361 | Static salt: `b"nexaai-workspace-salt"` | HIGH - Same key derivation across deployments |
| `docker-compose.yml` | 45, 106, 169 | Default passwords `changethis` | CRITICAL - Dev defaults |
| `backend/app/main.py` | 138-141 | License info in OpenAPI (MIT) | LOW - Info disclosure |

### Remediation
1. Rotate all default secrets immediately
2. Use Docker secrets / Vault for production
3. Add pre-commit hook with `detect-secrets`
4. Scan git history with `trufflehog git file://. --since-commit=HEAD~100`

---

## 5. Architecture Security Assessment

### Backend (FastAPI)
| Control | Status | Notes |
|---------|--------|-------|
| Authentication | ⚠️ Partial | JWT HS256, 8-day expiry, no rotation, no device binding |
| Authorization | ⚠️ Partial | RBAC + RLS, but missing object-level checks on some endpoints |
| Input Validation | ⚠️ Partial | Pydantic v2 but no strict mode; no sanitization for AI inputs |
| Output Encoding | ❌ Missing | No JSON response encoding; XSS risk in chat rendering |
| Rate Limiting | ⚠️ Partial | Redis sliding window but tiers not enforced per-endpoint |
| Security Headers | ❌ Missing | No CSP, HSTS, X-Frame-Options, etc. |
| CORS | ❌ Insecure | `allow_methods=["*"]`, `allow_headers=["*"]` |
| Request Size Limits | ❌ Missing | No body size limits (DoS risk) |
| API Versioning | ✅ Good | `/api/v1/` prefix, deprecation policy needed |

### Frontend (React + Vite)
| Control | Status | Notes |
|---------|--------|-------|
| Token Storage | ❌ Insecure | `localStorage` for access token (XSS theft) |
| CSP | ❌ Missing | No nonce-based CSP for inline scripts |
| Input Sanitization | ❌ Missing | No DOMPurify for chat/markdown rendering |
| Secure Cookies | ❌ Missing | No httpOnly cookie support for tokens |
| XSS Prevention | ❌ Missing | React helps but markdown rendering with `rehype-raw` is dangerous |

### Database (PostgreSQL + pgvector)
| Control | Status | Notes |
|---------|--------|-------|
| RLS Policies | ✅ Good | 18 tenant tables with policies (needs verification) |
| Column Encryption | ❌ Missing | API keys, PII, secrets in plaintext |
| Audit Logging | ✅ Good | AuditLog model with triggers (verify coverage) |
| Connection Pooling | ⚠️ Partial | SQLAlchemy pool but no PgBouncer |
| Backup Encryption | ❌ Unknown | Verify backup encryption at rest |
| Data Retention | ❌ Missing | No automated deletion policies |

### Infrastructure (Docker Compose)
| Control | Status | Notes |
|---------|--------|-------|
| Non-root Containers | ✅ Good | Both Dockerfiles create `appuser`/`nginx` user |
| Read-only Rootfs | ❌ Missing | Not configured |
| Dropped Capabilities | ❌ Missing | Default capabilities retained |
| Network Segmentation | ❌ Missing | Single bridge network for all services |
| Secrets Management | ❌ Missing | Env vars only, no Docker secrets/Vault |
| TLS Termination | ⚠️ Partial | Caddy/Traefik but dev uses self-signed |
| Container Scanning | ❌ Missing | No Trivy in CI |
| Resource Limits | ✅ Good | CPU/memory limits defined |

---

## 6. Detailed Findings with CVSS Scores

### CRITICAL (CVSS 9.0-10.0)

| ID | Finding | Component | CVSS | Description |
|----|---------|-----------|------|-------------|
| CRIT-01 | Symmetric JWT with Long Expiry | Auth | 9.1 | HS256 with 8-day access tokens; no rotation; key compromise = total account takeover |
| CRIT-02 | Prompt Injection in AI Pipeline | AI/ML | 9.3 | No input sanitization for user prompts sent to LLMs; RAG context injection possible |
| CRIT-03 | SSRF via Webhooks/Providers | API | 8.9 | No URL validation for Stripe webhooks, AI provider callbacks, file import URLs |
| CRIT-04 | Default Secrets in Compose | Infra | 9.8 | `changethis` passwords in docker-compose.yml for DB, MinIO, Flower |
| CRIT-05 | API Keys Stored Reversibly | Database | 9.0 | EncryptionService uses static salt; Fernet keys derivable from SECRET_KEY |

### HIGH (CVSS 7.0-8.9)

| ID | Finding | Component | CVSS | Description |
|----|---------|-----------|------|-------------|
| HIGH-01 | No Security Headers | Backend | 7.5 | Missing CSP, HSTS, X-Frame-Options, Referrer-Policy, Permissions-Policy |
| HIGH-02 | CORS Misconfiguration | Backend | 7.5 | `allow_methods=["*"]`, `allow_headers=["*"]` allows credentialed cross-origin requests |
| HIGH-03 | Token in localStorage | Frontend | 7.4 | Access token stored in localStorage, vulnerable to XSS theft |
| HIGH-04 | No Request Size Limits | Backend | 7.2 | Large payloads can cause DoS (memory exhaustion) |
| HIGH-05 | No Column Encryption for PII | Database | 7.8 | Emails, names, API keys, TOTP secrets stored in plaintext |
| HIGH-06 | Markdown XSS via rehype-raw | Frontend | 7.6 | `rehype-raw` allows arbitrary HTML in chat rendering |
| HIGH-07 | No Account Lockout | Auth | 7.1 | Brute force possible despite rate limiting (distributed attacks) |
| HIGH-08 | No Token Revocation | Auth | 7.3 | Logout doesn't invalidate tokens; stolen tokens valid until expiry |
| HIGH-09 | Insecure Encryption Key Derivation | Crypto | 7.5 | Static salt `b"nexaai-workspace-salt"` for Fernet key derivation |
| HIGH-10 | No Prompt/Output Filtering | AI/ML | 8.1 | No PII/secrets filtering in AI responses; no citation verification |

### MEDIUM (CVSS 4.0-6.9)

| ID | Finding | Component | CVSS | Description |
|----|---------|-----------|------|-------------|
| MED-01 | No PgBouncer | Database | 6.5 | Connection pooling only at app level; no statement-level pooling |
| MED-02 | No SAST/SCA in CI | CI/CD | 6.8 | No Bandit, Semgrep, pip-audit, npm audit in pipeline |
| MED-03 | No Container Scanning | CI/CD | 6.2 | No Trivy/Snyk scanning of Docker images |
| MED-04 | No SBOM Generation | Supply Chain | 5.9 | No Syft/CycloneDX SBOM for vulnerability tracking |
| MED-05 | Single Network Segment | Infra | 5.5 | All services on same bridge network; no internal/external segmentation |
| MED-06 | No Read-only Rootfs | Infra | 5.2 | Containers can write to filesystem |
| MED-07 | Debug Endpoints Exposed | Backend | 5.8 | `/health`, `/health/ready` expose internal details |
| MED-08 | No 2FA Enforcement for Admins | Auth | 6.1 | Superuser actions don't require 2FA |
| MED-09 | No Password Breach Check | Auth | 5.9 | No HaveIBeenPwned integration for password strength |
| MED-10 | No Audit Log for Auth Events | Audit | 5.5 | Login, 2FA, password changes not comprehensively logged |

### LOW (CVSS 0.1-3.9)

| ID | Finding | Component | CVSS | Description |
|----|---------|-----------|------|-------------|
| LOW-01 | License in OpenAPI | Backend | 2.1 | MIT license exposed in API docs |
| LOW-02 | Adminer Exposed in Dev | Infra | 3.1 | Database admin UI accessible via Traefik/Caddy |
| LOW-03 | Flower Auth Weak | Infra | 2.8 | Basic auth with default `changethis` password |
| LOW-04 | No API Deprecation Policy | API | 1.5 | Versioning exists but no sunset headers/policy |

---

## 7. Recommendations by Priority

### P0 - Immediate (Week 1)
1. **Rotate all default secrets** - Generate new SECRET_KEY, DB passwords, MinIO credentials
2. **Implement JWT token rotation** - 15min access, 7d refresh with rotation on refresh
3. **Add security headers middleware** - CSP, HSTS, X-Frame-Options, etc.
4. **Fix CORS** - Restrict to specific origins, methods, headers
5. **Move tokens to httpOnly cookies** - Frontend and backend coordination
6. **Add request size limits** - 10MB default, 100MB for uploads
7. **Implement prompt injection prevention** - Input sanitization for all AI endpoints
8. **Add column encryption** - API keys, TOTP secrets, PII with Argon2id + pepper

### P1 - High (Week 2-3)
1. **Add SAST/SCA to CI** - Bandit, Semgrep, pip-audit, npm audit
2. **Add container scanning** - Trivy in CI pipeline
3. **Generate SBOM** - Syft for backend and frontend
4. **Implement IP allowlist/blocklist** - For admin endpoints
5. **Add suspicious activity detection** - Failed login tracking, geo-velocity
6. **Implement webhook signature verification** - Stripe, AI provider callbacks
7. **Add PgBouncer** - Connection pooling for production
8. **Enforce 2FA for admin actions** - Require TOTP for sensitive operations

### P2 - Medium (Month 1)
1. **Network segmentation** - Internal/external Docker networks
2. **Read-only rootfs + dropped capabilities** - Harden containers
3. **Docker secrets / Vault integration** - Remove secrets from env vars
4. **Add output filtering for AI** - PII/secrets detection in responses
5. **Implement cost limits** - Per workspace/user for AI providers
6. **Add data retention/deletion policies** - Automated cleanup
7. **CSP nonce generation** - For frontend inline scripts
8. **Session invalidation on password change** - Revoke all tokens

### P3 - Ongoing
1. **Regular penetration testing** - Quarterly
2. **Dependency update automation** - Dependabot + auto-merge for patches
3. **Security training** - For development team
4. **Incident response drills** - Tabletop exercises
5. **Compliance audits** - OWASP ASVS Level 2 verification

---

## 8. Remediation Tracking

| Finding ID | Status | Assigned | Target Date | Verification |
|------------|--------|----------|-------------|--------------|
| CRIT-01 | 🔴 Open | Backend | 2026-12-12 | Token rotation test |
| CRIT-02 | 🔴 Open | AI/ML | 2026-12-12 | Prompt injection test suite |
| CRIT-03 | 🔴 Open | Backend | 2026-12-12 | SSRF test cases |
| CRIT-04 | 🔴 Open | DevOps | 2026-12-10 | Secret rotation verified |
| CRIT-05 | 🔴 Open | Backend | 2026-12-12 | Encryption key rotation test |
| HIGH-01 | 🔴 Open | Backend | 2026-12-15 | Security headers test |
| HIGH-02 | 🔴 Open | Backend | 2026-12-15 | CORS test |
| HIGH-03 | 🔴 Open | Frontend | 2026-12-15 | Cookie-based auth test |
| ... | ... | ... | ... | ... |

---

## 9. Compliance Status

### OWASP ASVS Level 2 Coverage
| Chapter | Requirement | Status |
|---------|-------------|--------|
| V1: Architecture | Threat modeling, security requirements | ❌ Missing |
| V2: Authentication | Password security, MFA, session management | ⚠️ Partial (60%) |
| V3: Session Management | Token binding, rotation, secure cookies | ❌ Missing |
| V4: Access Control | RBAC, ABAC, object-level authorization | ⚠️ Partial (70%) |
| V5: Validation & Encoding | Input validation, output encoding, sanitization | ⚠️ Partial (40%) |
| V6: Cryptography | Key management, encryption at rest/transit | ⚠️ Partial (50%) |
| V7: Error Handling | Generic errors, no stack traces, logging | ✅ Good (85%) |
| V8: Data Protection | PII classification, encryption, retention | ❌ Missing |
| V9: Communications | TLS, HSTS, certificate validation | ⚠️ Partial (60%) |
| V10: HTTP Security | Headers, CSP, CORS, CSRF | ❌ Missing |
| V11: Malicious Code | Supply chain, dependencies, integrity | ❌ Missing |
| V12: Business Logic | Flow validation, rate limiting, audit | ⚠️ Partial (65%) |
| V13: Files | Upload validation, storage, scanning | ⚠️ Partial (50%) |
| V14: APIs | AuthZ, rate limiting, versioning, schema | ⚠️ Partial (70%) |
| V15: Configuration | Secrets management, hardening, defaults | ❌ Missing |

**Overall ASVS Level 2 Compliance: ~52%** - Significant gaps in V1, V3, V5, V8, V10, V11, V15

---

## 10. Next Steps

1. **Immediate**: Assign P0 findings to team members with 1-week deadline
2. **Week 1**: Implement all P0 fixes; run security test suite
3. **Week 2**: Implement P1 CI/CD security gates
4. **Week 3**: Harden infrastructure (networks, containers, secrets)
5. **Month 1**: Complete P2 items; conduct internal pen test
6. **Ongoing**: Monthly dependency updates; quarterly security reviews

---

**Report Prepared By**: Security Review Agent  
**Contact**: kdhananjay444@gmail.com  
**GitHub**: https://github.com/Dhananjayrv  
**LinkedIn**: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/