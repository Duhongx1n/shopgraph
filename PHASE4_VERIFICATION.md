# Phase 4 验证报告（LangGraph + 6 容器改造）

- **分支**：`refactor/langgraph-6-containers`
- **基线提交**：Phase 1 (`f975421e`) → Phase 2 (`186f4564`) → Phase 3 (`29fd06df`)
- **验证日期**：2026-12-29 (UTC+8)

---

## 1. 本机已验证通过项

| 检查项 | 命令 | 结果 |
|---|---|---|
| Python 静态检查 | `cd agents/python && uv run --no-project ruff check .` | **通过（0 errors）** |
| Python 全量单元测试 | `cd agents/python && uv run --no-project pytest -m "not integration"` | **2709 passed, 0 failed**（25 skipped；835 errors 为无 Docker 导致的 `testcontainers` Postgres fixture 报错，见第 2 节） |
| 专项核心回归（Replay / `/lab` 对比 / A2A 1.0 / MCP 2.x / LangGraph HITL / 零 MAF 导入） | `uv run --no-project pytest -q tests/test_demo_fixtures.py tests/test_fixture_drift.py tests/test_replay_miss.py tests/test_orchestration_routes.py tests/test_mode_usage.py tests/test_preview_data.py tests/test_orchestration_modes.py tests/test_return_decision_roundtrip.py tests/test_return_replace_workflow.py tests/test_workflow_modes.py tests/test_a2a_conformance.py tests/test_a2a_transport.py tests/test_mcp_client_tool.py tests/test_phase3_defaults_and_wiring.py tests/test_no_private_maf_imports.py` | **181 passed, 0 failed**（1 error 为 `testcontainers` Postgres 测试） |
| 无 Key 回放夹具漂移检查 | `cd agents/python && uv run --no-project python -m evals.fixture_drift` | **261/261 夹具零漂移（No drift）** |
| LangGraph 工作流图一致性检查 | `cd agents/python && uv run --no-project python ../../scripts/visualize_workflows.py --check` | **通过（pre-purchase / return-replace Mermaid & DOT 最新）** |
| README 徽章一致性检查 | `cd agents/python && uv run --no-project python ../../scripts/check_maf_badge.py --check` | **通过（LangGraph 徽章一致）** |
| Compose YAML 与启动脚本检查 | YAML 解析 `docker-compose.yml` / `docker-compose.nokey.yml` + `./scripts/dev.sh --help` | **通过**（6 常驻容器：`db`、`redis`、`aspire`、`agent-services`、`orchestrator`、`frontend` + 一次性 `seeder`） |

### `/lab` 双模式对比与前端 API 契约确认
- `tests/test_orchestration_routes.py`、`tests/test_mode_usage.py`、`tests/test_orchestration_modes.py`、`tests/test_preview_data.py` 全部通过，确认：
  - `GET /api/orchestration/modes` 返回全部 5 种模式（`tool`、`handoff`、`group-chat`、`workflow:pre-purchase`、`workflow:return-replace`）及能力声明，与 `web/src/lib/preview/preview-data.json` 完全一致。
  - `POST /api/orchestration/compare` 双模式并行对比及 Token/费用聚合契约完好。
  - SSE 事件流（`data` / `event: step` / `event: node` / `event: handoff` / `event: request_info` / `event: replay_miss` / `event: metadata`）与 Next.js 前端协议完全兼容。

---

## 2. 当前 VM 环境阻塞项（未伪造通过）

1. **无 Docker CLI / Docker Daemon**
   - 无法在本机执行 `docker compose config`、`docker compose up --build` 或 `./scripts/dev.sh --no-key` 真实容器启动。
   - 835 个依赖 `testcontainers`（`pgvector/pgvector:pg16`）的 Postgres 集成/DB 测试因缺少 `/var/run/docker.sock` 在 fixture setup 阶段报 `DockerException`。
2. **Playwright E2E 与前端容器联调未运行**
   - `web/node_modules` 未安装（且本机 Node 为 `v22.24.0`，而 `web/package.json` 要求 `node >= 26`），同时缺少运行中的 6 容器后端，因此 Playwright E2E（~133 用例）需在具备 Docker 与 Node 26 的环境执行。
3. **无真实 OpenAI API Key**
   - 真实大模型冒烟测试（5 种模式 + pgvector RRF 混合检索 + Aspire 实时 Trace）需在配置 `OPENAI_API_KEY` 的 Docker 主机上执行。

---

## 3. 在具备 Docker + Node 26 + OpenAI Key 的机器上完整验收命令

### A. 6 容器无 Key 回放验收（零 API Key）

```bash
./scripts/dev.sh --no-key
# 确认仅 6 个常驻容器运行且全部 healthy：
docker compose ps
# 打开前端 http://localhost:3000、/lab 对比台 http://localhost:3000/lab、Aspire 看板 http://localhost:18888
```

### B. 完整 Python 集成测试（含 `testcontainers` Postgres + A2A + MCP OAuth）

```bash
cd agents/python
uv run --no-project pytest
```

### C. 前端单测与 Playwright E2E

```bash
cd web
npm ci
npm test
npx playwright install --with-deps chromium
npx playwright test
```

### D. 真实 OpenAI API Key 全链路冒烟测试（A2A 1.0 + MCP 2.x + OAuth 2.1 + Aspire）

```bash
# 在 .env 中配置 OPENAI_API_KEY=sk-...
./scripts/dev.sh --clean
# 依次在 http://localhost:3000/lab 验证 5 种编排模式与双模式对比，
# 并在 http://localhost:18888 (Aspire Dashboard) 检查：
# - frontend -> orchestrator (langgraph.agent.run) -> agent-services (A2A /a2a/v1 + MCP /mcp + Postgres) 完整 Trace
# - ecommerce.llm.cost.usd / ecommerce.llm.tokens 指标
# - 超额退换货审批触发 interrupt() -> outbox-worker 处理 -> Command(resume=...) 恢复
```
