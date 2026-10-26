"""受控 Tool Execution Service 的第一個 Buffer 垂直切片入口。"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

from arcgis_automation.application_contracts import ApplicationCommand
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

    def _validate_command(self, command: ApplicationCommand, require_approval: bool) -> list[str]:
        """accept/preview 共用的驗證譜系；回傳 registry 錯誤清單（空=通過）。

        require_approval=False（preview）時不檢查 approved_by／preview_digest——
        預覽還沒有核准；其餘結構檢查（command_type、tool_id、arguments 形態、
        registry 合約與 profile 就緒）完全一致。
        """
        if command.command_type != "ExecuteToolCommand":
            raise ExecutionValidationError("command must be ExecuteToolCommand")
        payload = command.payload
        if not payload.get("tool_id"):
            raise ExecutionValidationError("tool_id is required")
        if require_approval and (not payload.get("approved_by") or not payload.get("preview_digest")):
            raise ExecutionValidationError("tool execution requires approved_by and preview_digest")
        arguments = payload.get("arguments")
        if not isinstance(arguments, dict):
            raise ExecutionValidationError("arguments must be an object")
        mode = "execute" if require_approval else "preview"
        request = ToolRequest(payload["tool_id"], arguments, command.command_id, execution_mode=mode)
        return self._registry.validate_tool_call(request, self._profile)

    def accept(self, command: ApplicationCommand) -> ExecutionPlan:
        """核准閘通過 → 建立 durable run（狀態 accepted），回傳執行計畫。

        這裡**不預寫 RunAccepted 事件**：worker 的 ACCEPTED 會由 supervisor 映射成
        RunAccepted（sequence 1），是該 run 唯一的登記事件。舊寫法兩邊各寫一筆，
        日誌會出現兩條同名 RunAccepted（QA S8），也讓「啟動耗時」從錯誤的起點計算。
        run 本身在 create_run 時即為 accepted，GUI 不依賴事件就能看到它。
        """
        errors = self._validate_command(command, require_approval=True)
        if errors:
            raise ExecutionValidationError("; ".join(errors))
        payload = command.payload
        digest = command_digest(command)
        if payload["preview_digest"] != digest:
            raise ExecutionValidationError("preview_digest does not match immutable command")
        runtime_id = payload.get("runtime_id") or self._profile.backend
        run_id = self._run_store.create_run(command.project_id, digest, runtime_id)
        return ExecutionPlan(run_id, payload["tool_id"], "1.0", payload["arguments"], runtime_id, digest)

    def preview(self, command: ApplicationCommand) -> dict:
        """與 accept 相同的驗證譜系，但不建 run、不寫事件（零副作用）。"""
        errors = self._validate_command(command, require_approval=False)
        return {"digest": command_digest(command), "errors": errors}


def command_digest(command: ApplicationCommand) -> str:
    """command 的不可變指紋（不含核准欄位）。

    preview_digest 與 approved_by 都是核准面欄位，不參與指紋：預覽時還沒有
    核准者，執行時才補上——兩者必須算出同一個指紋，否則 preview→execute 鏈
    永遠無法通過 digest 閘。其餘欄位（command_id、issued_at、actor、
    project_id、tool_id、arguments、runtime_id）任一變動都會改指紋。
    """
    payload = command.to_dict().copy()
    payload["payload"] = dict(payload["payload"])
    payload["payload"].pop("preview_digest", None)
    payload["payload"].pop("approved_by", None)
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
