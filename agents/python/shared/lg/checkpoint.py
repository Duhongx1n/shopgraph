"""LangGraph Checkpointer integration (``AsyncPostgresSaver`` / ``MemorySaver``)
and durable ``WorkflowCheckpoint`` encoding/storage helpers.
"""

from __future__ import annotations

import dataclasses
import importlib
import json
import uuid
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

CheckpointID = str


class WorkflowCheckpointException(Exception):  # noqa: N818
    """Raised when a workflow checkpoint cannot be loaded or saved."""


# ─────────────────────── Dataclass-preserving JSON codec ───────────────────────

_DATACLASS_MARKER = "__lg_dataclass__"
_MODULE_KEY = "module"
_QUALNAME_KEY = "qualname"
_FIELDS_KEY = "fields"


def encode_checkpoint_value(value: Any) -> Any:
    """Recursively encode Python values (including dataclasses) into JSON-safe structures."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        cls = type(value)
        return {
            _DATACLASS_MARKER: True,
            _MODULE_KEY: cls.__module__,
            _QUALNAME_KEY: cls.__qualname__,
            _FIELDS_KEY: {f.name: encode_checkpoint_value(getattr(value, f.name)) for f in dataclasses.fields(value)},
        }
    if isinstance(value, dict):
        return {str(k): encode_checkpoint_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [encode_checkpoint_value(v) for v in value]
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def decode_checkpoint_value(value: Any) -> Any:
    """Reverse :func:`encode_checkpoint_value`, restoring dataclass instances."""
    if isinstance(value, list):
        return [decode_checkpoint_value(v) for v in value]
    if isinstance(value, dict):
        if value.get(_DATACLASS_MARKER) is True:
            mod_name = value[_MODULE_KEY]
            qualname = value[_QUALNAME_KEY]
            mod = importlib.import_module(mod_name)
            cls: Any = mod
            for part in qualname.split("."):
                cls = getattr(cls, part)
            decoded_fields = {k: decode_checkpoint_value(v) for k, v in (value.get(_FIELDS_KEY) or {}).items()}
            return cls(**decoded_fields)
        return {k: decode_checkpoint_value(v) for k, v in value.items()}
    return value


# ─────────────────────── WorkflowCheckpoint & Storage ───────────────────────


@dataclasses.dataclass
class WorkflowCheckpoint:
    workflow_name: str
    checkpoint_id: CheckpointID = dataclasses.field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = dataclasses.field(default_factory=lambda: datetime.now(UTC).isoformat())
    iteration_count: int = 0
    state: dict[str, Any] = dataclasses.field(default_factory=dict)
    pending_request_info_events: dict[str, Any] = dataclasses.field(default_factory=dict)
    metadata: dict[str, Any] = dataclasses.field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "checkpoint_id": self.checkpoint_id,
            "workflow_name": self.workflow_name,
            "timestamp": self.timestamp,
            "iteration_count": self.iteration_count,
            "state": encode_checkpoint_value(self.state),
            "pending_request_info_events": encode_checkpoint_value(self.pending_request_info_events),
            "metadata": encode_checkpoint_value(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkflowCheckpoint:
        return cls(
            checkpoint_id=str(data["checkpoint_id"]),
            workflow_name=str(data["workflow_name"]),
            timestamp=str(data.get("timestamp") or datetime.now(UTC).isoformat()),
            iteration_count=int(data.get("iteration_count") or 0),
            state=decode_checkpoint_value(data.get("state") or {}),
            pending_request_info_events=decode_checkpoint_value(data.get("pending_request_info_events") or {}),
            metadata=decode_checkpoint_value(data.get("metadata") or {}),
        )


class CheckpointStorage(ABC):
    @abstractmethod
    async def save(self, checkpoint: WorkflowCheckpoint) -> CheckpointID: ...

    @abstractmethod
    async def load(self, checkpoint_id: CheckpointID) -> WorkflowCheckpoint: ...

    @abstractmethod
    async def list_checkpoints(self, *, workflow_name: str) -> list[WorkflowCheckpoint]: ...

    @abstractmethod
    async def list_checkpoint_ids(self, *, workflow_name: str) -> list[CheckpointID]: ...

    @abstractmethod
    async def get_latest(self, *, workflow_name: str) -> WorkflowCheckpoint | None: ...

    @abstractmethod
    async def delete(self, checkpoint_id: CheckpointID) -> bool: ...


class InMemoryCheckpointStorage(CheckpointStorage):
    """In-memory checkpoint store for tests and ephemeral runs."""

    def __init__(self) -> None:
        self._store: dict[CheckpointID, dict[str, Any]] = {}

    async def save(self, checkpoint: WorkflowCheckpoint) -> CheckpointID:
        self._store[checkpoint.checkpoint_id] = encode_checkpoint_value(checkpoint.to_dict())
        return checkpoint.checkpoint_id

    async def load(self, checkpoint_id: CheckpointID) -> WorkflowCheckpoint:
        raw = self._store.get(checkpoint_id)
        if raw is None:
            raise WorkflowCheckpointException(f"No checkpoint found with ID {checkpoint_id}")
        return WorkflowCheckpoint.from_dict(decode_checkpoint_value(raw))

    async def list_checkpoints(self, *, workflow_name: str) -> list[WorkflowCheckpoint]:
        matches = [
            WorkflowCheckpoint.from_dict(decode_checkpoint_value(raw))
            for raw in self._store.values()
            if raw.get("workflow_name") == workflow_name
        ]
        matches.sort(key=lambda c: c.timestamp, reverse=True)
        return matches

    async def list_checkpoint_ids(self, *, workflow_name: str) -> list[CheckpointID]:
        return [c.checkpoint_id for c in await self.list_checkpoints(workflow_name=workflow_name)]

    async def get_latest(self, *, workflow_name: str) -> WorkflowCheckpoint | None:
        items = await self.list_checkpoints(workflow_name=workflow_name)
        return items[0] if items else None

    async def delete(self, checkpoint_id: CheckpointID) -> bool:
        return self._store.pop(checkpoint_id, None) is not None


class FileCheckpointStorage(CheckpointStorage):
    """JSON-file checkpoint store for local development."""

    def __init__(self, directory: str | Path) -> None:
        self._dir = Path(directory)
        self._dir.mkdir(parents=True, exist_ok=True)

    def _path(self, checkpoint_id: CheckpointID) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in checkpoint_id)
        return self._dir / f"{safe}.json"

    async def save(self, checkpoint: WorkflowCheckpoint) -> CheckpointID:
        payload = encode_checkpoint_value(checkpoint.to_dict())
        self._path(checkpoint.checkpoint_id).write_text(json.dumps(payload), encoding="utf-8")
        return checkpoint.checkpoint_id

    async def load(self, checkpoint_id: CheckpointID) -> WorkflowCheckpoint:
        path = self._path(checkpoint_id)
        if not path.is_file():
            raise WorkflowCheckpointException(f"No checkpoint found with ID {checkpoint_id}")
        return WorkflowCheckpoint.from_dict(decode_checkpoint_value(json.loads(path.read_text(encoding="utf-8"))))

    async def list_checkpoints(self, *, workflow_name: str) -> list[WorkflowCheckpoint]:
        out: list[WorkflowCheckpoint] = []
        for path in self._dir.glob("*.json"):
            data = decode_checkpoint_value(json.loads(path.read_text(encoding="utf-8")))
            if data.get("workflow_name") == workflow_name:
                out.append(WorkflowCheckpoint.from_dict(data))
        out.sort(key=lambda c: c.timestamp, reverse=True)
        return out

    async def list_checkpoint_ids(self, *, workflow_name: str) -> list[CheckpointID]:
        return [c.checkpoint_id for c in await self.list_checkpoints(workflow_name=workflow_name)]

    async def get_latest(self, *, workflow_name: str) -> WorkflowCheckpoint | None:
        items = await self.list_checkpoints(workflow_name=workflow_name)
        return items[0] if items else None

    async def delete(self, checkpoint_id: CheckpointID) -> bool:
        path = self._path(checkpoint_id)
        if path.is_file():
            path.unlink()
            return True
        return False


# ─────────────────────── Native LangGraph Checkpointer ───────────────────────


@asynccontextmanager
async def open_langgraph_checkpointer(
    *,
    backend: str = "memory",
    database_url: str | None = None,
) -> AsyncIterator[Any]:
    """Open a native LangGraph checkpointer (``AsyncPostgresSaver`` or ``MemorySaver``)."""
    if backend == "postgres" and database_url:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        async with AsyncPostgresSaver.from_conn_string(database_url) as saver:
            await saver.setup()
            yield saver
            return
    yield MemorySaver()


def get_memory_checkpointer() -> MemorySaver:
    """Return an in-process LangGraph ``MemorySaver`` checkpointer."""
    return MemorySaver()
