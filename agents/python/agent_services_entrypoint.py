"""Consolidated supervisor and healthcheck for the ``agent-services`` container.

Runs all backend specialist agents, MCP servers, the self-hosted OAuth2
authorization server, and the outbox worker inside a single container on their
expected internal ports so ``orchestrator`` communicates with them over real
cross-container HTTP (A2A 1.0 / MCP 2.x / OAuth 2.1):

  - auth-server            :8090  (auth_server.main:app)
  - product-discovery      :8081  (product_discovery.main:app)
  - order-management       :8082  (order_management.main:app)
  - pricing-promotions     :8083  (pricing_promotions.main:app)
  - review-sentiment       :8084  (review_sentiment.main:app)
  - inventory-fulfillment  :8085  (inventory_fulfillment.main:app)
  - merchant-ops           :8086  (merchant_ops.main:app)
  - mcp-product            :9000  (ecommerce_mcp_product.server:app)
  - mcp-inventory          :9001  (ecommerce_mcp_inventory.server:app)
  - outbox-worker          (no port, python -m worker.main, heartbeat file)

Usage:
  python /app/agent_services_entrypoint.py
  python /app/agent_services_entrypoint.py --healthcheck
"""

from __future__ import annotations

import argparse
import dataclasses
import logging
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s [agent-services] %(message)s",
)
logger = logging.getLogger("agent-services")


def _env_flag(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclasses.dataclass(frozen=True)
class ServiceSpec:
    name: str
    cmd: tuple[str, ...]
    env_overrides: dict[str, str]
    health_url: str | None = None
    heartbeat_file: str | None = None
    enabled_env: str | None = None
    accepted_statuses: frozenset[int] = frozenset()


def build_service_specs() -> list[ServiceSpec]:
    py = sys.executable
    mcp_auth = _env_flag("MCP_AUTH_ENABLED", default=False)
    mcp_probe_path = "/.well-known/oauth-protected-resource/mcp" if mcp_auth else "/mcp"
    mcp_accepted_statuses = frozenset() if mcp_auth else frozenset({405, 406})
    heartbeat_path = os.environ.get("OUTBOX_WORKER_HEARTBEAT_FILE", "/tmp/outbox-worker.heartbeat")

    specs = [
        ServiceSpec(
            name="auth-server",
            cmd=(py, "-m", "uvicorn", "auth_server.main:app", "--host", "0.0.0.0", "--port", "8090"),
            env_overrides={"OTEL_SERVICE_NAME": "ecommerce.auth-server"},
            health_url="http://127.0.0.1:8090/health",
            enabled_env="AUTH_SERVER_ENABLED",
        ),
        ServiceSpec(
            name="product-discovery",
            cmd=(py, "-m", "uvicorn", "product_discovery.main:app", "--host", "0.0.0.0", "--port", "8081"),
            env_overrides={
                "OTEL_SERVICE_NAME": "ecommerce.product-discovery",
                "OAUTH_CLIENT_ID": "product-discovery",
            },
            health_url="http://127.0.0.1:8081/ready",
        ),
        ServiceSpec(
            name="order-management",
            cmd=(py, "-m", "uvicorn", "order_management.main:app", "--host", "0.0.0.0", "--port", "8082"),
            env_overrides={
                "OTEL_SERVICE_NAME": "ecommerce.order-management",
                "OAUTH_CLIENT_ID": "order-management",
            },
            health_url="http://127.0.0.1:8082/ready",
        ),
        ServiceSpec(
            name="pricing-promotions",
            cmd=(py, "-m", "uvicorn", "pricing_promotions.main:app", "--host", "0.0.0.0", "--port", "8083"),
            env_overrides={
                "OTEL_SERVICE_NAME": "ecommerce.pricing-promotions",
                "OAUTH_CLIENT_ID": "pricing-promotions",
            },
            health_url="http://127.0.0.1:8083/ready",
        ),
        ServiceSpec(
            name="review-sentiment",
            cmd=(py, "-m", "uvicorn", "review_sentiment.main:app", "--host", "0.0.0.0", "--port", "8084"),
            env_overrides={
                "OTEL_SERVICE_NAME": "ecommerce.review-sentiment",
                "OAUTH_CLIENT_ID": "review-sentiment",
            },
            health_url="http://127.0.0.1:8084/ready",
        ),
        ServiceSpec(
            name="inventory-fulfillment",
            cmd=(py, "-m", "uvicorn", "inventory_fulfillment.main:app", "--host", "0.0.0.0", "--port", "8085"),
            env_overrides={
                "OTEL_SERVICE_NAME": "ecommerce.inventory-fulfillment",
                "OAUTH_CLIENT_ID": "inventory-fulfillment",
            },
            health_url="http://127.0.0.1:8085/ready",
        ),
        ServiceSpec(
            name="merchant-ops",
            cmd=(py, "-m", "uvicorn", "merchant_ops.main:app", "--host", "0.0.0.0", "--port", "8086"),
            env_overrides={
                "OTEL_SERVICE_NAME": "ecommerce.merchant-ops",
                "OAUTH_CLIENT_ID": "merchant-ops",
            },
            health_url="http://127.0.0.1:8086/ready",
            enabled_env="MERCHANT_OPS_SERVICE_ENABLED",
        ),
        ServiceSpec(
            name="mcp-product",
            cmd=(py, "-m", "uvicorn", "ecommerce_mcp_product.server:app", "--host", "0.0.0.0", "--port", "9000"),
            env_overrides={"OTEL_SERVICE_NAME": "ecommerce.mcp-product"},
            health_url=f"http://127.0.0.1:9000{mcp_probe_path}",
            enabled_env="MCP_SERVERS_ENABLED",
            accepted_statuses=mcp_accepted_statuses,
        ),
        ServiceSpec(
            name="mcp-inventory",
            cmd=(py, "-m", "uvicorn", "ecommerce_mcp_inventory.server:app", "--host", "0.0.0.0", "--port", "9001"),
            env_overrides={"OTEL_SERVICE_NAME": "ecommerce.mcp-inventory"},
            health_url=f"http://127.0.0.1:9001{mcp_probe_path}",
            enabled_env="MCP_SERVERS_ENABLED",
            accepted_statuses=mcp_accepted_statuses,
        ),
        ServiceSpec(
            name="outbox-worker",
            cmd=(py, "-m", "worker.main"),
            env_overrides={"OTEL_SERVICE_NAME": "ecommerce.outbox-worker"},
            heartbeat_file=heartbeat_path,
            enabled_env="OUTBOX_WORKER_SERVICE_ENABLED",
        ),
    ]

    return [s for s in specs if s.enabled_env is None or _env_flag(s.enabled_env, default=True)]


def run_healthcheck() -> int:
    """Verify every enabled sub-service is ready (HTTP 2xx or fresh heartbeat)."""
    specs = build_service_specs()
    failures: list[str] = []

    for spec in specs:
        if spec.health_url:
            try:
                with urllib.request.urlopen(spec.health_url, timeout=3.0) as resp:
                    if not (200 <= resp.status < 300):
                        failures.append(f"{spec.name}: HTTP {resp.status} ({spec.health_url})")
            except urllib.error.HTTPError as exc:
                if exc.code not in spec.accepted_statuses:
                    failures.append(f"{spec.name}: {exc} ({spec.health_url})")
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                failures.append(f"{spec.name}: {exc} ({spec.health_url})")
        elif spec.heartbeat_file:
            hb = Path(spec.heartbeat_file)
            if not hb.is_file():
                failures.append(f"{spec.name}: missing heartbeat {hb}")
            else:
                age = time.time() - hb.stat().st_mtime
                if age > 120:
                    failures.append(f"{spec.name}: stale heartbeat ({age:.0f}s > 120s)")

    if failures:
        for msg in failures:
            print(f"UNHEALTHY: {msg}", file=sys.stderr)
        return 1
    return 0


def run_supervisor() -> int:
    specs = build_service_specs()
    procs: dict[str, subprocess.Popen[bytes]] = {}
    stopping = False

    def _terminate_all(signum: int, _frame: object) -> None:
        nonlocal stopping
        if stopping:
            return
        stopping = True
        logger.info("Received signal %s; shutting down %d services...", signum, len(procs))
        for name, proc in procs.items():
            if proc.poll() is None:
                logger.info("Sending SIGTERM to %s (pid=%d)", name, proc.pid)
                proc.terminate()

    signal.signal(signal.SIGTERM, _terminate_all)
    signal.signal(signal.SIGINT, _terminate_all)

    for spec in specs:
        env = os.environ.copy()
        env.update(spec.env_overrides)
        proc = subprocess.Popen(spec.cmd, env=env)
        procs[spec.name] = proc
        logger.info("Started %s (pid=%d)", spec.name, proc.pid)

    exit_code = 0
    try:
        while not stopping:
            for name, proc in list(procs.items()):
                rc = proc.poll()
                if rc is not None:
                    logger.error("Service %s exited unexpectedly with code %d; stopping container", name, rc)
                    exit_code = rc if rc != 0 else 1
                    stopping = True
                    for other_name, other in procs.items():
                        if other_name != name and other.poll() is None:
                            other.terminate()
                    break
            if not stopping:
                time.sleep(0.5)
    finally:
        deadline = time.monotonic() + 10.0
        for name, proc in procs.items():
            if proc.poll() is None:
                remaining = max(0.1, deadline - time.monotonic())
                try:
                    proc.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    logger.warning("Service %s did not exit in time; sending SIGKILL", name)
                    proc.kill()
                    proc.wait()
        logger.info("All services stopped (exit_code=%d)", exit_code)

    return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="agent-services container supervisor")
    parser.add_argument("--healthcheck", action="store_true", help="Probe all enabled sub-services and exit")
    args = parser.parse_args(argv)
    if args.healthcheck:
        return run_healthcheck()
    return run_supervisor()


if __name__ == "__main__":
    raise SystemExit(main())
