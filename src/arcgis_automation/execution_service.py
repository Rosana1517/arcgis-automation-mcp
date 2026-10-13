"""受控 Tool Execution Service 的第一個 Buffer 垂直切片入口。"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from uuid import uuid4

from arcgis_automation.application_contracts import ApplicationCommand, ApplicationEvent, utc_now
from arcgis_automation.contracts import CapabilityProfile, ToolRequest
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.tool_registry import ToolRegistry


@dataclass(frozen=True)
class ExecutionPlan:
    run_id: str
    tool_id: str
    tool_version: str
    arguments: dict
    runtime_id: str
    plan_digest: str

    def to_dict(self) -> dict:
        return asdict(self)


class ExecutionValidationError(ValueError):
    pass


class ToolExecutionService:
    """只負責 validation、approval gate、plan 和 durable acceptance；不執行 ArcPy。"""

    def __init__(self, registry: ToolRegistry, run_store: RunStoreRepository, profile: CapabilityProfile) -> None:
        self._registry = registry
        self._run_store = run_store
        self._profile = profile

    def accept(self, command: ApplicationCommand) -> ExecutionPlan:
        if command.command_type != "ExecuteToolCommand":
            raise ExecutionValidationError("command must be ExecuteToolCommand")
        payload = command.payload
        if payload.get("tool_id") != "buffer":
            raise ExecutionValidationError("first vertical slice only accepts buffer")
        if not payload.get("approved_by") or not payload.get("preview_digest"):
            raise ExecutionValidationError("buffer execution requires approved_by and preview_digest")
        arguments = payload.get("arguments")
        if not isinstance(arguments, dict):
            raise ExecutionValidationError("arguments must be an object")
        request = ToolRequest("buffer", arguments, command.command_id, execution_mode="execute")
        errors = self._registry.validate_tool_call(request, self._profile)
        if errors:
            raise ExecutionValidationError("; ".join(errors))
        digest = _digest(command)
        if payload["preview_digest"] != digest:
            raise ExecutionValidationError("preview_digest does not match immutable command")
        runtime_id = payload.get("runtime_id") or self._profile.backend
        run_id = self._run_store.create_run(command.project_id, digest, runtime_id)
        event = ApplicationEvent(str(uuid4()), run_id, "RunAccepted", utc_now(), {"tool_id": "buffer"}, 1, run_id)
        self._run_store.append_event(event)
        return ExecutionPlan(run_id, "buffer", "1.0", arguments, runtime_id, digest)


def _digest(command: ApplicationCommand) -> str:
    payload = command.to_dict().copy()
    payload["payload"] = dict(payload["payload"])
    payload["payload"].pop("preview_digest", None)
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
