"""需求輸入層：對話式文字/圖面解析 + 續改指令翻譯。

spec: arcgis-automation-v1-spec.md Child Issue #6。
只協調 jobs_store／engine_router／mcp_tools／llm_client，不直接碰 arcpy（見 ARCH.md 分層原則）。
"""
from __future__ import annotations

from typing import Any, Callable

from arcgis_automation.engine_selection import select_engine
from arcgis_automation.jobs_store import JobsStore
from arcgis_automation.llm_client import LLMClient
from arcgis_automation.mcp_tools import MCPTools


class RequirementIntake:
    def __init__(
        self,
        store: JobsStore,
        llm: LLMClient,
        mcp_tools: MCPTools,
        # 雙棲：依專案路徑選引擎（.qgs→qgis、.mxd→arcpy…）。可注入替身；無參呼叫
        # 相容舊行為（退回自動偵測）。
        detect_adapter: Callable[..., str] = select_engine,
    ) -> None:
        self._store = store
        self._llm = llm
        self._mcp_tools = mcp_tools
        self._detect_adapter = detect_adapter

    def analyze_requirement(
        self,
        text_input: str | None = None,
        reference_image_path: str | None = None,
    ) -> dict[str, Any]:
        if text_input is None and reference_image_path is None:
            raise ValueError("text_input 與 reference_image_path 至少要提供一個。")

        spec = self._llm.analyze_requirement(text_input, reference_image_path)
        spec["source"] = {"text": text_input, "image": reference_image_path}
        return spec

    def start_new_job(self, requirement_spec: dict[str, Any], target_project_path: str) -> str:
        """依專案路徑選引擎（雙棲）：.qgs→qgis、.mxd→arcpy 家族，呼叫端不需手動指定。"""
        adapter_used = self._detect_adapter(target_project_path)
        return self._store.create_job(target_project_path, adapter_used, requirement_spec)

    def translate_revision(self, job_id: str, instruction: str) -> dict[str, Any]:
        """把既有 job 上的自然語言續改指令，轉成可直接餵給 propose_change 的 change_spec。"""
        current_state = self._mcp_tools.read_state(job_id)
        return self._llm.translate_revision(instruction, current_state)

    def plan_operations(self, job_id: str, requirement_spec: dict[str, Any]) -> list[dict[str, Any]]:
        """依 job 目前狀態 + 需求 spec，規劃出一串可依序執行的 change_spec（ArcGIS 操作步驟）。

        跟 translate_revision 的差異：這裡是「從需求生出完整操作計畫」（通常在 job 剛建立、
        專案還是空的時候用），translate_revision 是「單一自然語言指令轉單一 change_spec」
        （用在已經有內容的 job 上做續改）。兩者共用同一個 LLM 客戶端，各自對應不同的 Prompt。
        """
        current_state = self._mcp_tools.read_state(job_id)
        return self._llm.plan_operations(requirement_spec, current_state)
