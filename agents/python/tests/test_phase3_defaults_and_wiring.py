"""Phase 3 verification — modern protocol defaults (A2A 1.0 + MCP 2.x) and 6-container service wiring."""

from __future__ import annotations

import urllib.error
import urllib.request
from pathlib import Path

import pytest
import yaml

from agent_services_entrypoint import build_service_specs, run_healthcheck
from shared.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_modern_protocol_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("A2A_TRANSPORT", "A2A_IDENTITY", "MCP_ENABLED"):
        monkeypatch.delenv(var, raising=False)
    cfg = Settings(_env_file=None)
    assert cfg.A2A_TRANSPORT == "a2a"
    assert cfg.A2A_IDENTITY == "token"
    assert cfg.MCP_ENABLED is True


def test_compose_has_six_persistent_containers_and_modern_defaults() -> None:
    compose = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    persistent = {name for name, svc in services.items() if "profiles" not in svc}
    assert persistent == {"db", "redis", "aspire", "agent-services", "orchestrator", "frontend"}

    orch_env = services["orchestrator"]["environment"]
    svc_env = services["agent-services"]["environment"]

    # Modern protocol defaults in compose
    assert orch_env["A2A_TRANSPORT"] == "${A2A_TRANSPORT:-a2a}"
    assert orch_env["A2A_IDENTITY"] == "${A2A_IDENTITY:-token}"
    assert svc_env["MCP_ENABLED"] == "${MCP_ENABLED:-true}"
    assert svc_env["MCP_AUTH_ENABLED"] == "${MCP_AUTH_ENABLED:-true}"

    # Supporting services wired in agent-services & orchestrator
    assert svc_env["AUTH_SERVER_ENABLED"] == "${AUTH_SERVER_ENABLED:-true}"
    assert svc_env["MERCHANT_OPS_SERVICE_ENABLED"] == "${MERCHANT_OPS_SERVICE_ENABLED:-true}"
    assert svc_env["MCP_SERVERS_ENABLED"] == "${MCP_SERVERS_ENABLED:-true}"
    assert svc_env["OUTBOX_WORKER_SERVICE_ENABLED"] == "${OUTBOX_WORKER_SERVICE_ENABLED:-true}"
    assert svc_env["OUTBOX_WORKER_ENABLED"] == "${OUTBOX_WORKER_ENABLED:-true}"
    assert "merchant-ops" in orch_env["AGENT_REGISTRY"]

    # OpenTelemetry -> Aspire Dashboard
    assert orch_env["OTEL_ENABLED"] == "true"
    assert orch_env["OTEL_EXPORTER_OTLP_ENDPOINT"] == "http://aspire:18889"
    assert svc_env["OTEL_ENABLED"] == "true"
    assert svc_env["OTEL_EXPORTER_OTLP_ENDPOINT"] == "http://aspire:18889"
    aspire_ports = services["aspire"]["ports"]
    assert any("18888:18888" in p for p in aspire_ports)
    assert any("18890:18889" in p for p in aspire_ports)


def test_nokey_overlay_pins_replay_compatible_flags() -> None:
    nokey = yaml.safe_load((REPO_ROOT / "docker-compose.nokey.yml").read_text(encoding="utf-8"))
    orch_env = nokey["services"]["orchestrator"]["environment"]
    svc_env = nokey["services"]["agent-services"]["environment"]

    assert orch_env["LLM_PROVIDER"] == "replay"
    assert orch_env["A2A_TRANSPORT"] == "a2a"
    assert svc_env["MCP_ENABLED"] == "false"
    assert svc_env["MCP_AUTH_ENABLED"] == "false"


def test_agent_services_entrypoint_wires_all_supporting_services(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_AUTH_ENABLED", "true")
    specs = {s.name: s for s in build_service_specs()}
    assert set(specs) == {
        "auth-server",
        "product-discovery",
        "order-management",
        "pricing-promotions",
        "review-sentiment",
        "inventory-fulfillment",
        "merchant-ops",
        "mcp-product",
        "mcp-inventory",
        "outbox-worker",
    }
    assert specs["auth-server"].health_url == "http://127.0.0.1:8090/health"
    assert specs["mcp-product"].health_url == "http://127.0.0.1:9000/.well-known/oauth-protected-resource/mcp"
    assert specs["mcp-inventory"].health_url == "http://127.0.0.1:9001/.well-known/oauth-protected-resource/mcp"
    assert specs["outbox-worker"].heartbeat_file is not None
    assert all("OTEL_SERVICE_NAME" in s.env_overrides for s in specs.values())


def test_healthcheck_accepts_406_for_mcp_without_auth_and_rejects_500(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    heartbeat = tmp_path / "outbox-worker.heartbeat"
    heartbeat.write_text("ok", encoding="utf-8")
    monkeypatch.setenv("MCP_AUTH_ENABLED", "false")
    monkeypatch.setenv("OUTBOX_WORKER_HEARTBEAT_FILE", str(heartbeat))

    class _OkResp:
        status = 200

        def __enter__(self) -> _OkResp:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    def _make_urlopen(mcp_status: int):
        def _fake_urlopen(url: str, timeout: float = 3.0) -> _OkResp:
            if url.endswith("/mcp"):
                raise urllib.error.HTTPError(url, mcp_status, "err", hdrs=None, fp=None)  # type: ignore[arg-type]
            return _OkResp()

        return _fake_urlopen

    monkeypatch.setattr(urllib.request, "urlopen", _make_urlopen(406))
    assert run_healthcheck() == 0

    monkeypatch.setattr(urllib.request, "urlopen", _make_urlopen(500))
    assert run_healthcheck() == 1
