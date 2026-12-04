# ==============================================================================
# Backend Dockerfile - Multi-stage build for NexaAI Workspace (Hardened)
# ==============================================================================
# Build args:
#   BUILD_VERSION - Application version (e.g., 1.0.0)
#   BUILD_COMMIT  - Git commit SHA
#   PYTHON_VERSION - Python version (default: 3.12)
# ==============================================================================

ARG PYTHON_VERSION=3.12
ARG UV_VERSION=0.5.0

# -----------------------------------------------------------------------------
# Base Stage - Common dependencies
# -----------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS base

# Build arguments
ARG BUILD_VERSION=dev
ARG BUILD_COMMIT=unknown

# Security labels
LABEL org.opencontainers.image.title="NexaAI Workspace Backend" \
      org.opencontainers.image.description="FastAPI backend for NexaAI Workspace" \
      org.opencontainers.image.version="${BUILD_VERSION}" \
      org.opencontainers.image.revision="${BUILD_COMMIT}" \
      org.opencontainers.image.source="https://github.com/Dhananjayrv/NexaAI-Workspace" \
      org.opencontainers.image.licenses="MIT" \
      maintainer="Dhananjay Kumar Singh <kdhananjay444@gmail.com>" \
      security.hardened="true"

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_VERSION=${UV_VERSION} \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/root/.local/bin:${PATH}"

# Install system dependencies with security updates
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    gcc \
    libpq-dev \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*

# Install uv
RUN curl -LsSf https://astral.sh/uv/${UV_VERSION}/install.sh | sh

WORKDIR /app

# -----------------------------------------------------------------------------
# Dependencies Stage - Install Python dependencies
# -----------------------------------------------------------------------------
FROM base AS dependencies

# Copy workspace dependency files
COPY pyproject.toml uv.lock ./
COPY backend/pyproject.toml ./backend/
COPY backend/uv.lock ./backend/ 2>/dev/null || true

# Install workspace dependencies (production only)
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --workspace --frozen --no-dev --no-install-workspace --package app

# -----------------------------------------------------------------------------
# Development Stage - Hot reload, dev tools
# -----------------------------------------------------------------------------
FROM dependencies AS development

# Install dev dependencies
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --workspace --frozen --no-install-workspace --package app

# Copy source code
COPY backend ./backend
COPY packages ./packages

# Create non-root user
RUN groupadd -r appuser && useradd -r -g appuser appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Health check for development
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/utils/health-check/ || exit 1

CMD ["uv", "run", "fastapi", "dev", "--host", "0.0.0.0", "--port", "8000", "backend/app/main.py"]

# -----------------------------------------------------------------------------
# Builder Stage - For production build (compile bytecode, etc.)
# -----------------------------------------------------------------------------
FROM dependencies AS builder

# Copy source code
COPY backend ./backend
COPY packages ./packages

# Sync the project (compile bytecode)
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --workspace --frozen --no-dev --package app

# -----------------------------------------------------------------------------
# Production Stage - Optimized, minimal, hardened
# -----------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS production

# Build arguments
ARG BUILD_VERSION=dev
ARG BUILD_COMMIT=unknown

# Security labels
LABEL org.opencontainers.image.title="NexaAI Workspace Backend" \
      org.opencontainers.image.description="FastAPI backend for NexaAI Workspace" \
      org.opencontainers.image.version="${BUILD_VERSION}" \
      org.opencontainers.image.revision="${BUILD_COMMIT}" \
      org.opencontainers.image.source="https://github.com/Dhananjayrv/NexaAI-Workspace" \
      org.opencontainers.image.licenses="MIT" \
      maintainer="Dhananjay Kumar Singh <kdhananjay444@gmail.com>" \
      security.hardened="true"

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FASTAPI_ENV=production \
    PATH="/app/.venv/bin:${PATH}" \
    PYTHONPATH=/app

# Install runtime dependencies only (no build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    ca-certificates \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

WORKDIR /app

# Copy installed packages from builder stage
COPY --from=builder /app/.venv /app/.venv

# Copy application code
COPY --from=builder /app/backend ./backend
COPY --from=builder /app/packages ./packages

# Create non-root user with minimal privileges
RUN groupadd -r appuser && useradd -r -g appuser -s /sbin/nologin -d /app appuser \
    && chown -R appuser:appuser /app \
    && chmod -R 750 /app

# Switch to non-root user
USER appuser

# Security: Read-only root filesystem (except /tmp, /var/cache, /app/.venv)
# Note: This requires runtime configuration in docker-compose/k8s

EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/utils/health-check/ || exit 1

# Run with uvicorn (4 workers for production)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]