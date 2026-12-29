"""Outbox worker wiring in the 6-container ``agent-services`` topology."""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def _agent_services() -> dict:
    return yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text())["services"]["agent-services"]


def test_agent_services_runs_outbox_worker_via_supervisor() -> None:
    service = _agent_services()
    cmd = " ".join(service["command"]) if isinstance(service["command"], list) else service["command"]
    assert "agent_services_entrypoint.py" in cmd
    assert service["depends_on"]["db"]["condition"] == "service_healthy"
    assert "seeder" in service["depends_on"]
    assert service["environment"]["OUTBOX_WORKER_ENABLED"] == "${OUTBOX_WORKER_ENABLED:-true}"
    assert "--healthcheck" in " ".join(service["healthcheck"]["test"])

    entrypoint = (REPO_ROOT / "agents/python/agent_services_entrypoint.py").read_text()
    assert "worker.main" in entrypoint
    assert "outbox-worker.heartbeat" in entrypoint


def test_unified_dockerfile_includes_worker_and_orchestrator() -> None:
    dockerfile = (REPO_ROOT / "agents/python/Dockerfile").read_text()
    assert (REPO_ROOT / "agents/python/worker/main.py").is_file()
    assert "COPY worker/ worker/" in dockerfile
    assert "COPY orchestrator/ orchestrator/" in dockerfile
    assert "COPY agent_services_entrypoint.py ./" in dockerfile


def test_worker_image_file_set_can_import_the_timeout_path(tmp_path: Path) -> None:
    """Rebuild the shared image's file set from the Dockerfile's COPY lines and import the lazy chain in it."""
    import shutil
    import subprocess
    import sys

    dockerfile = (REPO_ROOT / "agents/python/Dockerfile").read_text()
    copied = [
        line.split()[1].rstrip("/")
        for line in dockerfile.splitlines()
        if line.startswith("COPY ") and "--from" not in line and "${" not in line and line.split()[1].endswith("/")
    ]
    assert "orchestrator" in copied and "worker" in copied
    src = REPO_ROOT / "agents/python"
    for name in copied:
        shutil.copytree(src / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
    code = "import worker.main, orchestrator.approvals_service, orchestrator.modes.workflow_mode"
    env = {
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": str(tmp_path),
        "ENVIRONMENT": "test",
        "JWT_SECRET": "x" * 32,
        "AGENT_SHARED_SECRET": "y" * 32,
        "DATABASE_URL": "postgresql://d:d@localhost/d",
        "OPENAI_API_KEY": "sk-test",
        "OTEL_ENABLED": "false",
        "AGENT_REGISTRY": "{}",
    }
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
