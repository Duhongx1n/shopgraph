# ShopGraph

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12+-3776AB.svg)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.4+-1C3C3C.svg)](https://github.com/langchain-ai/langgraph)
[![Next.js 16](https://img.shields.io/badge/Next.js-16-000000.svg)](https://nextjs.org)
[![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL-pgvector-336791.svg)](https://github.com/pgvector/pgvector)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED.svg)](https://docs.docker.com/compose/)

**ShopGraph** (`Duhongx1n/shopgraph`) is a modern **LangGraph multi-agent e-commerce platform** built with Python (FastAPI + LangGraph), Next.js, PostgreSQL (`pgvector`), and Redis.

It delivers an end-to-end storefront and staff operations workspace powered by a customer support orchestrator and **5+1 specialist agents** covering:

- **Buyer shopping & discovery** — hybrid semantic + keyword search (`pgvector` RRF), review sentiment summaries, price/promo comparisons, real-time inventory checks, and in-chat cart & checkout.
- **Order management** — order status, shipment tracking, delivery addresses, and structured generative UI cards.
- **After-sales return & replace approval (HITL)** — policy-gated return/replacement workflows using LangGraph `interrupt()` / `Command(resume=...)` backed by PostgreSQL checkpoints (`langgraph-checkpoint-postgres`) and an outbox worker for manager approval flows.
- **Orchestration Lab (`/lab`)** — live staff workspace to inspect every agent/tool step, visualize the workflow graph, and run **side-by-side dual-mode comparisons** with token and USD cost aggregation.

---

## Architecture

ShopGraph runs as a consolidated **6-container Docker Compose topology** (plus a one-shot `seeder` container under `--profile seed` that runs migrations and seeds data, then exits):

```text
┌───────────────────────────────────────────────────────────────────────────┐
│  frontend (:3000) — Next.js Storefront, Approvals Inbox & /lab            │
└───────────────────────────────┬───────────────────────────────────────────┘
                                │ HTTP / SSE
┌───────────────────────────────▼───────────────────────────────────────────┐
│  orchestrator (:8080) — LangGraph Customer Support Orchestrator           │
│  5 modes: tool | handoff | group-chat | pre-purchase | return-replace     │
└───────────────────────────────┬───────────────────────────────────────────┘
                                │ A2A 1.0 (/a2a/v1) + OAuth 2.1 Bearer JWT
┌───────────────────────────────▼───────────────────────────────────────────┐
│  agent-services (consolidated Python runtime)                             │
│  ├─ 5+1 Specialist Agents (:8081–:8086)                                   │
│  ├─ OAuth 2.1 / JWKS Auth Server (:8090)                                  │
│  ├─ MCP 2.x Streamable HTTP Servers: mcp-product (:9000),                 │
│  │  mcp-inventory (:9001)                                                 │
│  └─ Outbox Worker (async workflow & HITL event processor)                 │
└───────────┬──────────────────────────┬────────────────────────┬───────────┘
            │                          │                        │ OTLP (:18889)
┌───────────▼──────────┐   ┌───────────▼──────────┐   ┌─────────▼───────────┐
│  db (:5432)          │   │  redis (:6379)       │   │  aspire (:18888)    │
│  PostgreSQL 16 +     │   │  Redis 8             │   │  OpenTelemetry      │
│  pgvector            │   │  (rate limit / cache)│   │  Aspire Dashboard   │
└──────────────────────┘   └──────────────────────┘   └─────────────────────┘
```

### 6-Container Topology

| # | Container | Port(s) | Role |
|---|---|---|---|
| 1 | `db` | `5432` | PostgreSQL 16 + `pgvector` (catalog, orders, embeddings, LangGraph checkpoints, outbox) |
| 2 | `redis` | `6379` | Redis 8 (caching and rate limiting) |
| 3 | `aspire` | `18888` (UI), `18890->18889` (OTLP) | OpenTelemetry Aspire Dashboard for distributed traces, logs, and metrics |
| 4 | `agent-services` | `8081–8086`, `8090`, `9000–9001` | Consolidated Python service hosting all 5+1 specialists, OAuth 2.1 auth server, 2 MCP 2.x servers, and the background outbox worker |
| 5 | `orchestrator` | `8080` | LangGraph Customer Support Orchestrator exposing chat SSE, `/api/orchestration/modes`, and `/api/orchestration/compare` |
| 6 | `frontend` | `3000` | Next.js 16 storefront, buyer chat, manager approvals inbox, and `/lab` |

*One-shot utility:* `seeder` (`--profile seed`) executes `scripts.migrate` and `scripts.seed`, then exits.

### 5+1 Specialist Agents

All specialists run inside `agent-services` and communicate over **A2A 1.0** (`a2a-sdk==1.3.1`, enabled by default via `A2A_TRANSPORT=a2a`):

| Agent | Port | Responsibility |
|---|---|---|
| `product-discovery` | `8081` | Hybrid `pgvector` semantic + keyword product search and recommendations (uses `mcp-product`) |
| `order-management` | `8082` | Order lookup, shipment tracking, returns/replacements, and HITL approval initiation |
| `pricing-promotions` | `8083` | Price history, discount/coupon evaluation, and deal analysis |
| `review-sentiment` | `8084` | Customer review aggregation, pros/cons, and sentiment breakdown |
| `inventory-fulfillment` | `8085` | Real-time stock availability, warehouse inventory, and shipping estimates (uses `mcp-inventory`) |
| `merchant-ops` *(+1)* | `8086` | Merchant operations and internal store analytics/ops support |

### 5 LangGraph Orchestration Modes

Switch modes dynamically from the API (`ORCHESTRATION_MODE`) or compare any two side by side in `/lab`:

1. `tool` — Supervisor orchestrator invoking specialist agents as LangGraph tools (default).
2. `handoff` — Autonomous agent-to-agent handoffs transferring conversation control across specialists.
3. `group-chat` — Multi-specialist collaborative round-robin / manager-moderated discussion.
4. `workflow:pre-purchase` — Deterministic LangGraph fan-out/fan-in workflow running reviews, inventory, and price history in parallel before shipping synthesis.
5. `workflow:return-replace` — Deterministic after-sales workflow with policy evaluation and human-in-the-loop (`interrupt()` / `Command(resume=...)`) manager approval for orders exceeding `RETURN_HITL_THRESHOLD`.

### Default Protocols & Observability

- **A2A 1.0 (`A2A_TRANSPORT=a2a`)** — Orchestrator-to-specialist communication uses the A2A 1.0 HTTP/JSON-RPC protocol with signed identity tokens (`A2A_IDENTITY=token`).
- **MCP 2.x + OAuth 2.1 JWKS (`MCP_ENABLED=true`, `MCP_AUTH_ENABLED=true`)** — `mcp-product` (`:9000/mcp`) and `mcp-inventory` (`:9001/mcp`) expose Streamable HTTP MCP servers protected by OAuth 2.1 bearer tokens validated against the local auth server's JWKS endpoint (`http://agent-services:8090/.well-known/jwks.json`).
- **OpenTelemetry -> Aspire Dashboard (`OTEL_ENABLED=true`)** — End-to-end distributed traces (`frontend` -> `orchestrator` -> `agent-services` -> A2A / MCP / PostgreSQL) plus LLM token and USD cost metrics (`ecommerce.llm.tokens`, `ecommerce.llm.cost.usd`) stream via OTLP to `http://localhost:18888`.

---

## Quick Start

### Prerequisites

- Docker Desktop / Docker Engine with Docker Compose v2

### Option 1: Zero API Key (Replay Mode)

Run the full 6-container stack with recorded deterministic model responses — no LLM API key required:

```bash
./scripts/dev.sh --no-key
```

### Option 2: Live LLM with `OPENAI_API_KEY`

Create `.env` from the minimal template, set your key, and start the stack:

```bash
cp .env.minimal .env
# Edit .env and set OPENAI_API_KEY=sk-...
./scripts/dev.sh
```

To wipe volumes and rebuild cleanly from scratch:

```bash
./scripts/dev.sh --clean
```

> Other providers (Anthropic, Azure OpenAI, or local OpenAI-compatible endpoints like Ollama) are supported via `.env` or `--profile NAME` (see `./scripts/dev.sh --help`).

### Endpoints & Demo Accounts

Once the stack is healthy:

- **Storefront**: `http://localhost:3000`
- **Orchestration Lab**: `http://localhost:3000/lab`
- **Aspire Dashboard (OTel)**: `http://localhost:18888`
- **Orchestrator API**: `http://localhost:8080`

Demo accounts seeded automatically:

- **Tour**: `tour@example.com` / `tour123`
- **Customer**: `alice.johnson@gmail.com` / `customer123`
- **Staff / Admin (for `/lab` & Approvals Inbox)**: `admin.demo@gmail.com` / `admin123`

---

## Verification & Testing

See [PHASE4_VERIFICATION.md](PHASE4_VERIFICATION.md) for the full LangGraph + 6-container verification report, test results, and end-to-end acceptance commands.

Quick local checks:

```bash
# Python lint & unit tests
cd agents/python
uv run --no-project ruff check .
uv run --no-project pytest -m "not integration"

# Full Python suite (requires Docker for testcontainers Postgres)
uv run --no-project pytest

# Frontend unit & Playwright E2E tests (Node >= 26)
cd web
npm ci
npm test
npx playwright test
```

---

## Repository Layout

- `agents/python/` — LangGraph orchestrator, 5+1 specialist agents, A2A 1.0 server/client, MCP 2.x servers, OAuth 2.1 auth server, outbox worker, and pytest suite.
- `web/` — Next.js 16 storefront, generative UI cards, approvals inbox, `/lab` comparison workbench, and Playwright E2E tests.
- `docker/` — PostgreSQL initialization scripts and container configuration.
- `scripts/` — `dev.sh`, database migrations/seeding, workflow graph checks, and verification utilities.
- `docs/` — Architecture, configuration, orchestration patterns, and MCP guides.
- `PHASE4_VERIFICATION.md` — Verification report for the LangGraph + 6-container architecture.

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
