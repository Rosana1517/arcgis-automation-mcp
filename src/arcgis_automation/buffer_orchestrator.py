# -*- coding: utf-8 -*-
"""v2.5 契約層的 Buffer 垂直切片編排入口（D-015 / KF-012）。

架構位置（如實記錄）：這是 v2.5 切片「受控執行」鏈的應用層編排入口——
ToolRegistry 驗證 → ToolExecutionService 的核准閘與 durable RunAccepted →
ExecutionRuntime 把 worker 事件灌進 RunStore。application_service 的
preview_tool／commit_tool 是舊 GUI 的平行入口（仍走 MCPTools 舊棧），
待 GUI 依設計鏈重建後收斂；兩邊共用同一份 registry／contracts。

preview→execute 的 digest 鏈：digest 指紋涵蓋 command 的身份欄位
（command_id、issued_at、actor、project_id 等），重新 construct 一個新
command 永遠算不出同一個 digest——所以 preview 建出的 command 以 digest
為鍵暫存於記憶體，execute 從同一份 command 衍生（只補核准欄位）。正式
產品會把 preview 記錄持久化（對齊 application_service 的 PreviewRecord）；
切片階段先放記憶體並設上限，避免無界成長。
"""
from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

from arcgis_automation.application_contracts import ApplicationCommand, utc_now
from arcgis_automation.application_service import ToolValidationError
from arcgis_automation.contracts import CapabilityProfile, ToolRequest
from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_service import ExecutionValidationError, ToolExecutionService
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.tool_registry import ToolRegistry

# ApplicationCommand.__post_init__ 要求 project_id 是 UUID；垂直切片用固定的
# 切片專案 id（不是自由字串「buffer-slice」——過不了 UUID 校驗）。
BUFFER_SLICE_PROJECT_ID = "6f1d55c2-1b7a-4f6a-9b2f-2f0a7d51c001"

# 編排器自己是 command 的簽發者；核准者是 payload 的 approved_by（人）。
ORCHESTRATOR_ACTOR = "buffer-orchestrator"

_MAX_PENDING_PREVIEWS = 32


class BufferOrchestrator:
    """純組裝、不做邏輯：把契約層零件接成 preview／execute／cancel 三個入口。

    tool_id 標明本編排器服務的工具（預設 "buffer" 維持垂直切片相容）；
    registry 仍是唯一合約權威——未註冊的 tool_id 在 preview 即被拒。
    """

    def __init__(
        self,
        registry: ToolRegistry,
        profile: CapabilityProfile,
        service: ToolExecutionService,
        runtime: ExecutionRuntime,
        run_store: RunStoreRepository,
        tool_id: str = "buffer",
    ) -> None:
        self._registry = registry
        self._profile = profile
        self._service = service
        self._runtime = runtime
        self._run_store = run_store
        self._tool_id = tool_id
        self._pending: dict[str, ApplicationCommand] = {}

    def preview(self, arguments: dict) -> dict:
        """零副作用驗證；回傳 {"digest", "arguments"}。

        不建 run、不寫事件。registry 或 service 任一回報錯誤 → ToolValidationError
        （沿用 application_service 的錯誤語言）。
        """
        request = ToolRequest(self._tool_id, arguments, str(uuid4()), execution_mode="preview")
        errors = self._registry.validate_tool_call(request, self._profile)
        if errors:
            raise ToolValidationError("; ".join(errors))
        command = self._build_command(arguments)
        result = self._service.preview(command)
        if result["errors"]:
            raise ToolValidationError("; ".join(result["errors"]))
        self._remember(command, result["digest"])
        return {"digest": result["digest"], "arguments": arguments}

    def execute(self, arguments: dict, approved_by: str, preview_digest: str) -> dict:
        """核准閘通過後執行：accept → runtime.execute → 讀 durable run 狀態。

        preview_digest 必須是同一 orchestrator 實例先前 preview 過且尚未
        執行的指紋（否則 ExecutionValidationError——沒預覽過就不能執行）。
        閘門失敗（digest 不符／approved_by 空）讓 ExecutionValidationError
        自然拋出。
        """
        submitted = self.submit(arguments, approved_by, preview_digest)
        return self.run_plan(submitted["plan"])

    def submit(self, arguments: dict, approved_by: str, preview_digest: str) -> dict:
        """preview 後的 accept：同步建立 durable run（狀態 accepted）並回傳 plan。

        與 execute() 的差別只在「不立刻跑 runtime」——讓呼叫端可以先建 run、
        再排隊執行，使 run 在排隊期間即可被 RunState 查到（GUI 佇列可見性，
        QA S1）。回傳 {"run_id", "plan"}；plan 交給 run_plan() 執行。
        """
        command = self._pending.get(preview_digest)
        if command is None:
            raise ExecutionValidationError("preview_digest does not match any pending preview")
        if arguments != command.payload["arguments"]:
            raise ExecutionValidationError("arguments do not match the previewed command")
        payload = {**command.payload, "approved_by": approved_by, "preview_digest": preview_digest}
        plan = self._service.accept(replace(command, payload=payload))
        self._pending.pop(preview_digest, None)
        return {"run_id": plan.run_id, "plan": plan}

    def has_pending(self, digest: str) -> bool:
        """這個編排器是否還持有該 digest 的預覽（跨引擎診斷用，B-5）。"""
        return digest in self._pending

    def run_plan(self, plan) -> dict:
        """執行已 accept 的 plan（阻塞到 worker 收尾）；回傳終態摘要。"""
        event_count = self._runtime.execute(plan)
        run = self._run_store.get_run(plan.run_id)
        status = run["status"] if run else "unknown"
        return {"run_id": plan.run_id, "status": status, "event_count": event_count, "terminal": status}

    def cancel(self, run_id: str, grace_seconds: int = 30) -> str:
        """委派 ExecutionRuntime.cancel_run（四種語義見其 docstring）。"""
        return self._runtime.cancel_run(run_id, grace_seconds)

    def _build_command(self, arguments: dict) -> ApplicationCommand:
        return ApplicationCommand(
            str(uuid4()), "ExecuteToolCommand", utc_now(), ORCHESTRATOR_ACTOR,
            BUFFER_SLICE_PROJECT_ID,
            {"tool_id": self._tool_id, "arguments": arguments, "runtime_id": self._profile.backend},
        )

    def _remember(self, command: ApplicationCommand, digest: str) -> None:
        self._pending[digest] = command
        while len(self._pending) > _MAX_PENDING_PREVIEWS:
            self._pending.pop(next(iter(self._pending)))
