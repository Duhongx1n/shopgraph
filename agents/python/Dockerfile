# ============================================================
# E-Commerce Agents — Unified Python Agent & Services Dockerfile
# Build context: ./agents/python
#
# Shared by `orchestrator`, `agent-services`, and one-shot `seeder`.
# Installs the root project plus both workspace MCP packages
# (`packages/mcp-product`, `packages/mcp-inventory`) from the frozen lockfile
# so all Python services run from a single image build.
# ============================================================

FROM python:3.12-slim AS base

# System deps for asyncpg (libpq) and bcrypt (gcc)
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libpq-dev curl && \
    rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /uvx /bin/

# Create non-root user
RUN groupadd -r agent && useradd -r -g agent -d /app -s /sbin/nologin agent

WORKDIR /app

# Copy lockfile and workspace MCP packages before `uv sync` so hatchling builds
# editable wheels for both MCP servers cleanly from the committed lockfile.
COPY pyproject.toml uv.lock ./
COPY packages/ packages/
RUN uv sync --frozen --no-dev --no-install-project && \
    uv sync --frozen --no-dev --package ecommerce-mcp-product --package ecommerce-mcp-inventory --inexact

# Copy shared library, prompt/pricing configs, recorded replay fixtures, and workflows
COPY shared/ shared/
COPY config/ config/
COPY demo/ demo/
COPY workflows/ workflows/

# Copy all Python service packages (shared image for orchestrator + agent-services + seeder)
COPY orchestrator/ orchestrator/
COPY product_discovery/ product_discovery/
COPY order_management/ order_management/
COPY pricing_promotions/ pricing_promotions/
COPY review_sentiment/ review_sentiment/
COPY inventory_fulfillment/ inventory_fulfillment/
COPY merchant_ops/ merchant_ops/
COPY auth_server/ auth_server/
COPY worker/ worker/
COPY agent_services_entrypoint.py ./

# Give non-root user ownership of the app directory (for uv cache + runtime)
RUN chown -R agent:agent /app

ARG AGENT_NAME=orchestrator
ARG AGENT_PORT=8080

ENV AGENT_NAME=${AGENT_NAME}
ENV AGENT_PORT=${AGENT_PORT}
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1
ENV UV_CACHE_DIR=/app/.cache/uv

USER agent

EXPOSE 8080 8081 8082 8083 8084 8085 8086 8090 9000 9001

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -sf http://localhost:${AGENT_PORT}/ready > /dev/null || exit 1

CMD uv run --no-project uvicorn ${AGENT_NAME}.main:app --host 0.0.0.0 --port ${AGENT_PORT}
