"""No module under ``agents/python`` may import from ``agent_framework`` (MAF has been replaced by LangGraph)."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SKIP_DIRS = {".venv", "node_modules", "__pycache__", ".git"}


def _python_files() -> list[Path]:
    return [p for p in ROOT.rglob("*.py") if not _SKIP_DIRS.intersection(p.relative_to(ROOT).parts)]


def find_maf_imports(source: str) -> list[tuple[int, str, str]]:
    """Return ``(lineno, module, name)`` for any ``agent_framework*`` import in *source*."""
    found: list[tuple[int, str, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            if node.module.split(".")[0].startswith("agent_framework"):
                found.extend((node.lineno, node.module, a.name) for a in node.names)
        elif isinstance(node, ast.Import):
            found.extend(
                (node.lineno, a.name, "")
                for a in node.names
                if a.name.split(".")[0].startswith("agent_framework")
            )
    return found


def test_scan_detects_maf_import_forms() -> None:
    src = (
        "from agent_framework._middleware import ChatContext\n"
        "from agent_framework import Agent\n"
        "import agent_framework_orchestrations\n"
        "from shared.lg import Agent as LGAgent\n"
    )
    assert [m for _, m, _ in find_maf_imports(src)] == [
        "agent_framework._middleware",
        "agent_framework",
        "agent_framework_orchestrations",
    ]


def test_no_maf_imports_remain() -> None:
    offenders: list[str] = []
    for path in _python_files():
        for lineno, module, name in find_maf_imports(path.read_text(encoding="utf-8")):
            offenders.append(f"{path.relative_to(ROOT)}:{lineno}: {module} {name}".strip())
    assert not offenders, "MAF has been replaced by LangGraph (shared.lg); remove:\n" + "\n".join(offenders)
