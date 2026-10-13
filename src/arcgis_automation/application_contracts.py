"""SPEC v2.5 的 Application Project、Command 與 Event 資料契約。

本模組必須保持 JSON-safe，禁止 import ArcPy、GUI 或 persistence implementation。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import UUID


APPLICATION_SCHEMA_VERSION = "1.0"
_COMMAND_TYPES = {
    "OpenProjectCommand",
    "SaveProjectCommand",
    "ExecuteToolCommand",
    "ExecuteWorkflowCommand",
    "CancelRunCommand",
    "RetryRunCommand",
    "ResumeRunCommand",
    "ApproveAIPlanCommand",
    "RejectAIPlanCommand",
    "ChangeRuntimeCommand",
}


def _require_uuid(value: str, field_name: str) -> None:
    try:
        UUID(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s must be a UUID" % field_name) from exc


def _require_utc_timestamp(value: str, field_name: str) -> None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError("%s must be an ISO-8601 timestamp" % field_name) from exc
    if parsed.tzinfo is None:
        raise ValueError("%s must include a timezone" % field_name)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ResourceRef:
    """跨 runtime 的 GIS resource reference；不得存放 ArcPy object。"""

    resource_id: str
    resource_type: str
    path: str
    display_name: str
    fingerprint: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_uuid(self.resource_id, "resource_id")
        if not self.resource_type or not self.path:
            raise ValueError("resource_type and path are required")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ApplicationProject:
    """產品自己的 versioned project manifest，不等同於 .mxd 或 .aprx。"""

    project_id: str
    name: str
    created_at: str
    updated_at: str
    input_resources: tuple[ResourceRef, ...] = ()
    logical_layers: tuple[dict[str, Any], ...] = ()
    saved_workflows: tuple[dict[str, Any], ...] = ()
    workflow_versions: dict[str, str] = field(default_factory=dict)
    recent_runs: tuple[str, ...] = ()
    result_refs: tuple[ResourceRef, ...] = ()
    map_state: dict[str, Any] = field(default_factory=dict)
    ai_context_refs: tuple[str, ...] = ()
    runtime_preference: str = "auto"
    project_settings: dict[str, Any] = field(default_factory=dict)
    schema_version: str = APPLICATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_uuid(self.project_id, "project_id")
        _require_utc_timestamp(self.created_at, "created_at")
        _require_utc_timestamp(self.updated_at, "updated_at")
        if not self.name.strip():
            raise ValueError("name is required")
        if self.schema_version != APPLICATION_SCHEMA_VERSION:
            raise ValueError("unsupported project schema_version")
        for run_id in self.recent_runs:
            _require_uuid(run_id, "recent_runs item")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ApplicationCommand:
    command_id: str
    command_type: str
    issued_at: str
    actor: str
    project_id: str
    payload: dict[str, Any]
    schema_version: str = APPLICATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_uuid(self.command_id, "command_id")
        _require_uuid(self.project_id, "project_id")
        _require_utc_timestamp(self.issued_at, "issued_at")
        if self.command_type not in _COMMAND_TYPES:
            raise ValueError("unsupported command_type")
        if not self.actor.strip():
            raise ValueError("actor is required")
        if self.schema_version != APPLICATION_SCHEMA_VERSION:
            raise ValueError("unsupported command schema_version")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ApplicationEvent:
    event_id: str
    aggregate_id: str
    event_type: str
    timestamp: str
    payload: dict[str, Any]
    sequence: int
    run_id: str | None = None
    schema_version: str = APPLICATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_uuid(self.event_id, "event_id")
        _require_uuid(self.aggregate_id, "aggregate_id")
        if self.run_id is not None:
            _require_uuid(self.run_id, "run_id")
        _require_utc_timestamp(self.timestamp, "timestamp")
        if self.sequence < 1:
            raise ValueError("sequence must be positive")
        if not self.event_type.strip():
            raise ValueError("event_type is required")
        if self.schema_version != APPLICATION_SCHEMA_VERSION:
            raise ValueError("unsupported event schema_version")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EventSequenceError(ValueError):
    """Event sequence 有缺口或回退，呼叫端必須改向 Run Store replay。"""


class EventReducer:
    """僅追蹤 transport sequence，不持久化任何 application state。"""

    def __init__(self) -> None:
        self._seen_event_ids: set[str] = set()
        self._sequences: dict[str, int] = {}

    def accept(self, event: ApplicationEvent) -> bool:
        """接受下一筆 event；重複回傳 False，缺口/過時事件則拒絕。"""
        if event.event_id in self._seen_event_ids:
            return False
        expected = self._sequences.get(event.aggregate_id, 0) + 1
        if event.sequence != expected:
            raise EventSequenceError(
                "event sequence for %s expected %d, received %d"
                % (event.aggregate_id, expected, event.sequence)
            )
        self._seen_event_ids.add(event.event_id)
        self._sequences[event.aggregate_id] = event.sequence
        return True


__all__ = [
    "APPLICATION_SCHEMA_VERSION",
    "ApplicationCommand",
    "ApplicationEvent",
    "ApplicationProject",
    "EventReducer",
    "EventSequenceError",
    "ResourceRef",
    "utc_now",
]
