"""Compose wiring for ``/ready`` and the 6-container startup order.

The order is db/redis -> agent-services -> orchestrator -> frontend, each edge ``service_healthy``.
"""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
EXPECTED_PERSISTENT_SERVICES = {"db", "redis", "aspire", "agent-services", "orchestrator", "frontend"}


def _services() -> dict:
    return yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text())["services"]


def test_six_persistent_containers_without_profiles() -> None:
    services = _services()
    persistent = {name for name, cfg in services.items() if not cfg.get("profiles")}
    assert persistent == EXPECTED_PERSISTENT_SERVICES


def test_orchestrator_healthchecks_ready() -> None:
    probe = " ".join(_services()["orchestrator"]["healthcheck"]["test"])
    assert "http://localhost:8080/ready" in probe


def test_agent_services_healthcheck_probes_all_specialists_and_worker() -> None:
    probe = " ".join(_services()["agent-services"]["healthcheck"]["test"])
    assert "agent_services_entrypoint.py" in probe and "--healthcheck" in probe

    import agent_services_entrypoint as ep

    specs = {s.name: s for s in ep.build_service_specs()}
    for name, port in (
        ("product-discovery", 8081),
        ("order-management", 8082),
        ("pricing-promotions", 8083),
        ("review-sentiment", 8084),
        ("inventory-fulfillment", 8085),
        ("merchant-ops", 8086),
    ):
        assert specs[name].health_url == f"http://127.0.0.1:{port}/ready"
    assert specs["auth-server"].health_url == "http://127.0.0.1:8090/health"
    assert specs["mcp-product"].health_url == "http://127.0.0.1:9000/mcp"
    assert specs["mcp-inventory"].health_url == "http://127.0.0.1:9001/mcp"
    assert specs["outbox-worker"].heartbeat_file is not None


def test_orchestrator_waits_for_healthy_agent_services() -> None:
    depends = _services()["orchestrator"]["depends_on"]
    assert depends["agent-services"]["condition"] == "service_healthy"


def test_frontend_waits_for_a_healthy_orchestrator() -> None:
    assert _services()["frontend"]["depends_on"]["orchestrator"]["condition"] == "service_healthy"


def test_seeder_runs_migrations_before_seeding() -> None:
    command = _services()["seeder"]["command"]
    assert command.index("scripts.migrate") < command.index("scripts.seed")
