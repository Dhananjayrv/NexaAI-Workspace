# ==============================================================================
# Frontend Dockerfile - Multi-stage build for NexaAI Workspace
# ==============================================================================
# Build args:
#   VITE_API_URL - API base URL for frontend
#   VITE_WS_URL  - WebSocket URL for frontend
#   BUILD_VERSION - Application version
#   BUILD_COMMIT  - Git commit SHA
#   NODE_VERSION  - Node.js version (default: 20)
# ==============================================================================

ARG NODE_VERSION=20
ARG BUN_VERSION=1.2

# -----------------------------------------------------------------------------
# Base Stage - Common dependencies
# -----------------------------------------------------------------------------
FROM oven/bun:${BUN_VERSION}-slim AS base

# Build arguments
ARG BUILD_VERSION=dev
ARG BUILD_COMMIT=unknown
ARG VITE_API_URL
ARG VITE_WS_URL

# Labels for image metadata
LABEL org.opencontainers.image.title="NexaAI Workspace Frontend" \
      org.opencontainers.image.description="React + Vite frontend for NexaAI Workspace" \
      org.opencontainers.image.version="${BUILD_VERSION}" \
      org.opencontainers.image.revision="${BUILD_COMMIT}" \
      org.opencontainers.image.source="https://github.com/Dhananjayrv/NexaAI-Workspace" \
      org.opencontainers.image.licenses="MIT" \
      maintainer="Dhananjay Kumar Singh <kdhananjay444@gmail.com>"

# Environment variables
ENV NODE_ENV=production \
    BUN_INSTALL_CACHE_DIR=/root/.bun/cache \
    VITE_API_URL=${VITE_API_URL} \
    VITE_WS_URL=${VITE_WS_URL}

WORKDIR /app

# -----------------------------------------------------------------------------
# Dependencies Stage - Install npm dependencies
# -----------------------------------------------------------------------------
FROM base AS dependencies

# Copy package files
COPY package.json bun.lock ./
COPY frontend/package.json ./frontend/
COPY frontend/bun.lock ./frontend/ 2>/dev/null || true

# Install workspace dependencies
RUN bun install --frozen-lockfile

# -----------------------------------------------------------------------------
# Development Stage - Hot reload with Vite
# -----------------------------------------------------------------------------
FROM dependencies AS development

# Install dev dependencies
RUN bun install --frozen-lockfile

# Copy source code
COPY frontend ./frontend
COPY packages ./packages

# Create non-root user
RUN groupadd -r appuser && useradd -r -g appuser appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 3000

# Health check for development
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost:3000/ || exit 1

CMD ["bun", "run", "--filter", "frontend", "dev", "--host", "0.0.0.0", "--port", "3000"]

# -----------------------------------------------------------------------------
# Builder Stage - Compile for production
# -----------------------------------------------------------------------------
FROM dependencies AS builder

# Build arguments
ARG BUILD_VERSION=dev
ARG BUILD_COMMIT=unknown
ARG VITE_API_URL
ARG VITE_WS_URL

ENV VITE_API_URL=${VITE_API_URL} \
    VITE_WS_URL=${VITE_WS_URL}

# Copy source code
COPY frontend ./frontend
COPY packages ./packages

# Build frontend
WORKDIR /app/frontend
RUN bun run build

# -----------------------------------------------------------------------------
# Production Stage - Nginx to serve static files
# -----------------------------------------------------------------------------
FROM nginx:alpine AS production

# Build arguments
ARG BUILD_VERSION=dev
ARG BUILD_COMMIT=unknown

# Labels for image metadata
LABEL org.opencontainers.image.title="NexaAI Workspace Frontend" \
      org.opencontainers.image.description="React + Vite frontend for NexaAI Workspace (Nginx)" \
      org.opencontainers.image.version="${BUILD_VERSION}" \
      org.opencontainers.image.revision="${BUILD_COMMIT}" \
      org.opencontainers.image.source="https://github.com/Dhananjayrv/NexaAI-Workspace" \
      org.opencontainers.image.licenses="MIT" \
      maintainer="Dhananjay Kumar Singh <kdhananjay444@gmail.com>"

# Copy nginx config
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy built assets
COPY --from=builder /app/frontend/dist /usr/share/nginx/html

# Create non-root user for nginx
RUN addgroup -g 101 -S nginx \
    && adduser -S -D -H -u 101 -h /var/cache/nginx -s /sbin/nologin -G nginx -g nginx nginx \
    && chown -R nginx:nginx /usr/share/nginx/html \
    && chown -R nginx:nginx /var/cache/nginx \
    && chown -R nginx:nginx /var/log/nginx \
    && chown -R nginx:nginx /etc/nginx/conf.d

# Switch to non-root user
USER nginx

EXPOSE 80

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost/ || exit 1

CMD ["nginx", "-g", "daemon off;"]