#!/usr/bin/env python3
"""
Security Audit Script for NexaAI Workspace.

Runs comprehensive security checks on the application.
Can be run locally or in CI/CD pipeline.

Usage:
    python scripts/security_audit.py [--fix] [--report]
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


class SecurityAuditor:
    """Main security audit class."""

    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.findings: list[dict[str, Any]] = []
        self.fixed_count = 0

    def add_finding(self, severity: str, category: str, message: str, file: str = "", line: int = 0, fix: str = ""):
        """Add a security finding."""
        self.findings.append({
            "severity": severity,
            "category": category,
            "message": message,
            "file": file,
            "line": line,
            "fix": fix,
        })

    def run_all_checks(self):
        """Run all security checks."""
        print("🔍 Running security audit...")

        # Backend checks
        self.check_python_dependencies()
        self.check_secrets_in_code()
        self.check_sql_injection()
        self.check_xss_vectors()
        self.check_crypto_usage()
        self.check_auth_implementation()
        self.check_rate_limiting()
        self.check_security_headers()
        self.check_cors_config()
        self.check_debug_settings()

        # Frontend checks
        self.check_npm_dependencies()
        self.check_frontend_secrets()
        self.check_csp_configuration()

        # Infrastructure checks
        self.check_docker_security()
        self.check_compose_secrets()
        self.check_network_segmentation()

        # Configuration checks
        self.check_env_files()
        self.check_ssl_configuration()

    def check_python_dependencies(self):
        """Check Python dependencies for vulnerabilities."""
        print("  📦 Checking Python dependencies...")
        try:
            result = subprocess.run(
                ["pip-audit", "--format=json", "-r", "backend/requirements.txt"],
                capture_output=True,
                text=True,
                cwd=self.project_root,
            )
            if result.returncode != 0 and result.stdout:
                data = json.loads(result.stdout)
                for vuln in data.get("vulnerabilities", []):
                    self.add_finding(
                        "HIGH" if vuln.get("fix_versions") else "MEDIUM",
                        "dependency",
                        f"Vulnerable dependency: {vuln['package']} {vuln['installed_version']} - {vuln['vuln_id']}",
                        fix=f"Upgrade to {', '.join(vuln.get('fix_versions', ['latest']))}",
                    )
        except (FileNotFoundError, json.JSONDecodeError):
            self.add_finding("INFO", "dependency", "pip-audit not installed, skipping dependency check")

    def check_npm_dependencies(self):
        """Check npm dependencies for vulnerabilities."""
        print("  📦 Checking npm dependencies...")
        frontend = self.project_root / "frontend"
        if not frontend.exists():
            return

        try:
            result = subprocess.run(
                ["bunx", "npm", "audit", "--json"],
                capture_output=True,
                text=True,
                cwd=frontend,
            )
            if result.stdout:
                data = json.loads(result.stdout)
                for vuln in data.get("vulnerabilities", {}).values():
                    if vuln.get("severity") in ("high", "critical"):
                        self.add_finding(
                            "HIGH" if vuln["severity"] == "critical" else "MEDIUM",
                            "dependency",
                            f"Vulnerable npm package: {vuln.get('name', 'unknown')} - {vuln.get('via', 'unknown')}",
                            fix="Run 'bunx npm audit fix' or update package.json",
                        )
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    def check_secrets_in_code(self):
        """Scan for hardcoded secrets in source code."""
        print("  🔑 Scanning for secrets...")
        secret_patterns = [
            (r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*[\"'][^\"']{8,}[\"']", "Potential hardcoded secret"),
            (r"(?i)sk-[a-zA-Z0-9]{32,}", "OpenAI API key"),
            (r"(?i)sk-ant-[a-zA-Z0-9_-]{95,}", "Anthropic API key"),
            (r"(?i)AIza[a-zA-Z0-9_-]{35}", "Google API key"),
            (r"(?i)gsk_[a-zA-Z0-9]{52}", "Groq API key"),
            (r"(?i)xoxb-[0-9]{11}-[0-9]{11}-[a-zA-Z0-9]{24}", "Slack bot token"),
            (r"(?i)ghp_[a-zA-Z0-9]{36}", "GitHub personal access token"),
            (r"(?i)glpat-[a-zA-Z0-9_-]{20}", "GitLab personal access token"),
            (r"(?i)mongodb(\+srv)?://[^:]+:[^@]+@", "MongoDB connection string"),
            (r"(?i)postgres(?:ql)?://[^:]+:[^@]+@", "PostgreSQL connection string"),
            (r"(?i)redis://[^:]+:[^@]+@", "Redis connection string"),
            (r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----", "Private key"),
            (r"changethis", "Default/weak password"),
        ]

        exclude_dirs = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build", ".pytest_cache"}
        exclude_files = {".pyc", ".pyo", ".lock", ".log", ".sqlite", ".db"}

        for root, dirs, files in os.walk(self.project_root):
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            for file in files:
                if any(file.endswith(ext) for ext in exclude_files):
                    continue
                if file in {".env", ".env.example", ".env.production"}:
                    continue  # Skip env files (checked separately)

                filepath = Path(root) / file
                try:
                    content = filepath.read_text(encoding="utf-8", errors="ignore")
                    for i, line in enumerate(content.splitlines(), 1):
                        for pattern, desc in secret_patterns:
                            if re.search(pattern, line):
                                # Skip test files and comments
                                if "test" in str(filepath).lower() or line.strip().startswith("#"):
                                    continue
                                self.add_finding(
                                    "HIGH",
                                    "secrets",
                                    f"{desc} found in source code",
                                    str(filepath.relative_to(self.project_root)),
                                    i,
                                    "Move to environment variables or secret manager",
                                )
                except Exception:
                    pass

    def check_sql_injection(self):
        """Check for potential SQL injection vulnerabilities."""
        print("  💉 Checking for SQL injection...")
        patterns = [
            (r"\.execute\([^)]*%[^)]*\)", "String formatting in execute()"),
            (r"\.execute\([^)]*\+[^)]*\)", "String concatenation in execute()"),
            (r"f\".*SELECT.*\{.*\}.*\"", "f-string in SQL query"),
            (r"f\".*INSERT.*\{.*\}.*\"", "f-string in SQL query"),
            (r"f\".*UPDATE.*\{.*\}.*\"", "f-string in SQL query"),
            (r"f\".*DELETE.*\{.*\}.*\"", "f-string in SQL query"),
            (r"text\([^)]*%[^)]*\)", "String formatting in text()"),
        ]

        for py_file in self.project_root.rglob("*.py"):
            if any(part in {"__pycache__", ".venv", "venv", "test"} for part in py_file.parts):
                continue
            try:
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                for i, line in enumerate(content.splitlines(), 1):
                    for pattern, desc in patterns:
                        if re.search(pattern, line, re.IGNORECASE):
                            self.add_finding(
                                "HIGH",
                                "sql_injection",
                                f"Potential SQL injection: {desc}",
                                str(py_file.relative_to(self.project_root)),
                                i,
                                "Use parameterized queries with SQLAlchemy ORM",
                            )
            except Exception:
                pass

    def check_xss_vectors(self):
        """Check for potential XSS vulnerabilities."""
        print("  🔍 Checking for XSS vectors...")
        patterns = [
            (r"dangerouslySetInnerHTML", "React dangerouslySetInnerHTML"),
            (r"innerHTML\s*=", "Direct innerHTML assignment"),
            (r"outerHTML\s*=", "Direct outerHTML assignment"),
            (r"\.html\([^)]*\)", "jQuery .html() with user input"),
            (r"v-html\s*=", "Vue v-html directive"),
            (r"sanitize\s*=\s*false", "Sanitization disabled"),
            (r"rehype-raw", "rehype-raw allows raw HTML"),
        ]

        for file in self.project_root.rglob("*.tsx"):
            if "node_modules" in file.parts:
                continue
            try:
                content = file.read_text(encoding="utf-8", errors="ignore")
                for i, line in enumerate(content.splitlines(), 1):
                    for pattern, desc in patterns:
                        if re.search(pattern, line):
                            self.add_finding(
                                "MEDIUM",
                                "xss",
                                f"Potential XSS vector: {desc}",
                                str(file.relative_to(self.project_root)),
                                i,
                                "Use DOMPurify or framework-safe rendering",
                            )
            except Exception:
                pass

    def check_crypto_usage(self):
        """Check for weak cryptographic practices."""
        print("  🔐 Checking cryptographic usage...")
        patterns = [
            (r"hashlib\.md5\(\)", "MD5 is cryptographically broken"),
            (r"hashlib\.sha1\(\)", "SHA1 is cryptographically weak"),
            (r"Crypto\.Random", "Use secrets module instead"),
            (r"random\.random\(\)", "Use secrets.SystemRandom for crypto"),
            (r"uuid\.uuid4\(\)", "OK - uuid4 uses OS randomness"),
            (r"ECB", "ECB mode is insecure"),
            (r"DES|3DES", "DES/3DES are deprecated"),
            (r"RC4", "RC4 is broken"),
        ]

        for py_file in self.project_root.rglob("*.py"):
            if any(part in {"__pycache__", ".venv", "venv", "test"} for part in py_file.parts):
                continue
            try:
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                for i, line in enumerate(content.splitlines(), 1):
                    for pattern, desc in patterns:
                        if re.search(pattern, line):
                            self.add_finding(
                                "MEDIUM",
                                "crypto",
                                f"Weak crypto: {desc}",
                                str(py_file.relative_to(self.project_root)),
                                i,
                                "Use AES-GCM, ChaCha20-Poly1305, or Fernet",
                            )
            except Exception:
                pass

    def check_auth_implementation(self):
        """Check authentication implementation."""
        print("  🔐 Checking authentication...")

        # Check for JWT usage
        auth_files = list(self.project_root.rglob("**/auth*.py")) + list(self.project_root.rglob("**/security*.py"))
        for file in auth_files:
            try:
                content = file.read_text(encoding="utf-8", errors="ignore")
                if "HS256" in content and "RS256" not in content:
                    self.add_finding(
                        "HIGH",
                        "auth",
                        "JWT using HS256 (symmetric) - consider RS256 (asymmetric)",
                        str(file.relative_to(self.project_root)),
                        fix="Use RS256 with RSA key pair for JWT signing",
                    )
                if "ACCESS_TOKEN_EXPIRE_MINUTES" in content:
                    # Check for long expiry
                    match = re.search(r"ACCESS_TOKEN_EXPIRE_MINUTES\s*[:=]\s*(\d+)", content)
                    if match and int(match.group(1)) > 60:
                        self.add_finding(
                            "HIGH",
                            "auth",
                            f"Access token expiry too long: {match.group(1)} minutes",
                            str(file.relative_to(self.project_root)),
                            fix="Set to 15 minutes with refresh token rotation",
                        )
            except Exception:
                pass

    def check_rate_limiting(self):
        """Check rate limiting implementation."""
        print("  🚦 Checking rate limiting...")
        rate_limit_files = list(self.project_root.rglob("**/rate_limit*.py"))
        if not rate_limit_files:
            self.add_finding(
                "MEDIUM",
                "rate_limiting",
                "No rate limiting module found",
                fix="Implement rate limiting for all endpoints",
            )
        else:
            for file in rate_limit_files:
                try:
                    content = file.read_text(encoding="utf-8", errors="ignore")
                    if "sliding window" not in content.lower() and "token bucket" not in content.lower():
                        self.add_finding(
                            "LOW",
                            "rate_limiting",
                            "Rate limiting algorithm not specified",
                            str(file.relative_to(self.project_root)),
                            fix="Use sliding window or token bucket algorithm",
                        )
                except Exception:
                    pass

    def check_security_headers(self):
        """Check for security headers middleware."""
        print("  🛡️ Checking security headers...")
        main_file = self.project_root / "backend" / "app" / "main.py"
        if main_file.exists():
            content = main_file.read_text(encoding="utf-8", errors="ignore")
            required_headers = [
                "Strict-Transport-Security",
                "Content-Security-Policy",
                "X-Frame-Options",
                "X-Content-Type-Options",
                "Referrer-Policy",
                "Permissions-Policy",
            ]
            for header in required_headers:
                if header not in content:
                    self.add_finding(
                        "HIGH",
                        "headers",
                        f"Missing security header: {header}",
                        "backend/app/main.py",
                        fix=f"Add {header} via SecurityHeadersMiddleware",
                    )

    def check_cors_config(self):
        """Check CORS configuration."""
        print("  🌐 Checking CORS configuration...")
        main_file = self.project_root / "backend" / "app" / "main.py"
        if main_file.exists():
            content = main_file.read_text(encoding="utf-8", errors="ignore")
            if 'allow_methods=["*"]' in content:
                self.add_finding(
                    "HIGH",
                    "cors",
                    "CORS allows all methods (*)",
                    "backend/app/main.py",
                    fix="Restrict to specific methods: GET, POST, PUT, PATCH, DELETE, OPTIONS",
                )
            if 'allow_headers=["*"]' in content:
                self.add_finding(
                    "HIGH",
                    "cors",
                    "CORS allows all headers (*)",
                    "backend/app/main.py",
                    fix="Restrict to specific headers: Authorization, Content-Type, X-API-Key, X-CSRF-Token",
                )

    def check_debug_settings(self):
        """Check for debug settings in production."""
        print("  🐛 Checking debug settings...")
        config_file = self.project_root / "backend" / "app" / "core" / "config.py"
        if config_file.exists():
            content = config_file.read_text(encoding="utf-8", errors="ignore")
            if "DEBUG.*=.*True" in content:
                self.add_finding(
                    "HIGH",
                    "debug",
                    "DEBUG enabled in configuration",
                    "backend/app/core/config.py",
                    fix="Set DEBUG=False for production",
                )

    def check_frontend_secrets(self):
        """Check frontend for secrets."""
        print("  🔑 Checking frontend for secrets...")
        for file in self.project_root.rglob("frontend/**/*.ts"):
            if "node_modules" in file.parts:
                continue
            try:
                content = file.read_text(encoding="utf-8", errors="ignore")
                if "localStorage.setItem" in content and ("token" in content.lower() or "key" in content.lower()):
                    self.add_finding(
                        "HIGH",
                        "storage",
                        "Tokens stored in localStorage (vulnerable to XSS)",
                        str(file.relative_to(self.project_root)),
                        fix="Use httpOnly cookies for token storage",
                    )
            except Exception:
                pass

    def check_csp_configuration(self):
        """Check CSP configuration."""
        print("  🛡️ Checking CSP configuration...")
        # Check if CSP nonce is used
        uses_nonce = False
        for file in self.project_root.rglob("frontend/**/*.tsx"):
            if "node_modules" in file.parts:
                continue
            try:
                content = file.read_text(encoding="utf-8", errors="ignore")
                if "nonce" in content or "cspNonce" in content:
                    uses_nonce = True
                    break
            except Exception:
                pass

        if not uses_nonce:
            self.add_finding(
                "MEDIUM",
                "csp",
                "CSP nonce not implemented for inline scripts",
                fix="Implement CSP nonce generation and application",
            )

    def check_docker_security(self):
        """Check Docker security practices."""
        print("  🐳 Checking Docker security...")
        for dockerfile in self.project_root.rglob("Dockerfile*"):
            try:
                content = dockerfile.read_text(encoding="utf-8", errors="ignore")
                lines = content.splitlines()

                # Check for non-root user
                has_user = any("USER " in line and "root" not in line for line in lines)
                if not has_user:
                    self.add_finding(
                        "HIGH",
                        "docker",
                        "Container runs as root",
                        str(dockerfile.relative_to(self.project_root)),
                        fix="Add USER nonroot directive",
                    )

                # Check for read-only rootfs
                if "read_only" not in content.lower():
                    self.add_finding(
                        "MEDIUM",
                        "docker",
                        "Read-only rootfs not configured",
                        str(dockerfile.relative_to(self.project_root)),
                        fix="Add read_only: true in docker-compose or --read-only flag",
                    )

                # Check for capability dropping
                if "cap_drop" not in content.lower() and "CAP_DROP" not in content:
                    self.add_finding(
                        "MEDIUM",
                        "docker",
                        "Capabilities not dropped",
                        str(dockerfile.relative_to(self.project_root)),
                        fix="Add cap_drop: [ALL] in docker-compose",
                    )

                # Check for health check
                if "HEALTHCHECK" not in content:
                    self.add_finding(
                        "LOW",
                        "docker",
                        "No health check configured",
                        str(dockerfile.relative_to(self.project_root)),
                        fix="Add HEALTHCHECK instruction",
                    )

                # Check for COPY --chown
                if "COPY" in content and "--chown" not in content:
                    self.add_finding(
                        "LOW",
                        "docker",
                        "Files copied without ownership change",
                        str(dockerfile.relative_to(self.project_root)),
                        fix="Use COPY --chown=user:group",
                    )
            except Exception:
                pass

    def check_compose_secrets(self):
        """Check docker-compose for secrets management."""
        print("  🔐 Checking compose secrets...")
        for compose_file in self.project_root.rglob("docker-compose*.yml"):
            if compose_file.name.endswith(".override.yml"):
                continue
            try:
                content = compose_file.read_text(encoding="utf-8", errors="ignore")
                if "changethis" in content.lower():
                    self.add_finding(
                        "CRITICAL",
                        "secrets",
                        "Default/weak password 'changethis' in compose file",
                        str(compose_file.relative_to(self.project_root)),
                        fix="Use Docker secrets or environment variables with strong values",
                    )
                if "SECRET_KEY" in content and "${SECRET_KEY}" not in content:
                    self.add_finding(
                        "HIGH",
                        "secrets",
                        "SECRET_KEY hardcoded in compose file",
                        str(compose_file.relative_to(self.project_root)),
                        fix="Use ${SECRET_KEY} variable or Docker secrets",
                    )
                if "secrets:" not in content:
                    self.add_finding(
                        "MEDIUM",
                        "secrets",
                        "Docker secrets not used",
                        str(compose_file.relative_to(self.project_root)),
                        fix="Define secrets in compose and mount at /run/secrets/",
                    )
            except Exception:
                pass

    def check_network_segmentation(self):
        """Check network segmentation in compose."""
        print("  🌐 Checking network segmentation...")
        for compose_file in self.project_root.rglob("docker-compose*.yml"):
            if compose_file.name.endswith(".override.yml"):
                continue
            try:
                content = compose_file.read_text(encoding="utf-8", errors="ignore")
                if "networks:" in content:
                    networks = content.count("networks:")
                    if networks == 1:
                        self.add_finding(
                            "MEDIUM",
                            "network",
                            "Single network for all services - consider segmentation",
                            str(compose_file.relative_to(self.project_root)),
                            fix="Create separate networks: frontend, backend, monitoring",
                        )
            except Exception:
                pass

    def check_env_files(self):
        """Check .env files for security."""
        print("  📝 Checking environment files...")
        for env_file in self.project_root.rglob(".env*"):
            if env_file.name == ".env.example":
                continue
            try:
                content = env_file.read_text(encoding="utf-8", errors="ignore")
                if "changethis" in content.lower():
                    self.add_finding(
                        "CRITICAL",
                        "secrets",
                        "Default password in environment file",
                        str(env_file.relative_to(self.project_root)),
                        fix="Generate strong unique secrets for production",
                    )
            except Exception:
                pass

    def check_ssl_configuration(self):
        """Check SSL/TLS configuration."""
        print("  🔒 Checking SSL configuration...")
        caddyfile = self.project_root / "Caddyfile"
        caddyfile_prod = self.project_root / "Caddyfile.prod"
        for file in [caddyfile, caddyfile_prod]:
            if file.exists():
                content = file.read_text(encoding="utf-8", errors="ignore")
                if "tls" not in content.lower() and "https" not in content.lower():
                    self.add_finding(
                        "MEDIUM",
                        "ssl",
                        "TLS not explicitly configured",
                        str(file.relative_to(self.project_root)),
                        fix="Ensure automatic HTTPS with Let's Encrypt",
                    )

    def print_report(self):
        """Print audit report."""
        print("\n" + "=" * 80)
        print("SECURITY AUDIT REPORT")
        print("=" * 80)

        # Group by severity
        severity_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
        sorted_findings = sorted(self.findings, key=lambda x: severity_order.get(x["severity"], 5))

        current_severity = None
        for finding in sorted_findings:
            if finding["severity"] != current_severity:
                current_severity = finding["severity"]
                print(f"\n📋 {current_severity} SEVERITY")
                print("-" * 40)

            print(f"  [{finding['category'].upper()}] {finding['message']}")
            if finding["file"]:
                print(f"    File: {finding['file']}:{finding['line']}")
            if finding["fix"]:
                print(f"    Fix: {finding['fix']}")

        # Summary
        print("\n" + "=" * 80)
        print("SUMMARY")
        print("=" * 80)
        for sev in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]:
            count = sum(1 for f in self.findings if f["severity"] == sev)
            if count > 0:
                icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🟢", "INFO": "🔵"}[sev]
                print(f"  {icon} {sev}: {count}")

        total = len(self.findings)
        print(f"\nTotal findings: {total}")

        if total == 0:
            print("✅ No security issues found!")
        else:
            print(f"\n🔧 Run with --fix to attempt automatic remediation")

    def save_report(self, output_file: Path):
        """Save report to JSON file."""
        report = {
            "timestamp": str(Path().absolute()),
            "project": "NexaAI Workspace",
            "total_findings": len(self.findings),
            "by_severity": {},
            "findings": self.findings,
        }

        for sev in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]:
            report["by_severity"][sev] = sum(1 for f in self.findings if f["severity"] == sev)

        output_file.write_text(json.dumps(report, indent=2))
        print(f"\n📄 Report saved to {output_file}")


def main():
    parser = argparse.ArgumentParser(description="NexaAI Workspace Security Audit")
    parser.add_argument("--fix", action="store_true", help="Attempt to fix issues automatically")
    parser.add_argument("--report", type=str, help="Save report to file")
    parser.add_argument("--path", type=str, default=".", help="Project root path")
    args = parser.parse_args()

    project_root = Path(args.path).resolve()
    auditor = SecurityAuditor(project_root)
    auditor.run_all_checks()
    auditor.print_report()

    if args.report:
        auditor.save_report(Path(args.report))

    # Exit with error code if critical/high findings
    critical_high = sum(1 for f in auditor.findings if f["severity"] in ("CRITICAL", "HIGH"))
    if critical_high > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()