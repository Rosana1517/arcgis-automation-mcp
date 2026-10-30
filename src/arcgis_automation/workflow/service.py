# -*- coding: utf-8 -*-
"""工作流服務層：把「組環境→開 store→組 adapter→跑 DAG」收離 GUI。

2026-10-30 主理人拍板（審查 FINDING-001）：GUI_BACKEND_CONTRACTS §3-6
「GUI 兼任 Orchestrator」的整治採**方案 B（行程內服務層）**——編排職責
（偵測環境、開 jobs store、組 mcp_tools、建 job、執行 DAG）從
gui_workflow.py 的背景執行緒搬進本模組，tkinter GUI 只呼叫本模組的
單一入口。部署模型不變：GUI 仍可單獨啟動，不依賴橋接行程。

本模組同時收編三個 GUI 側的直連行為，讓紅線掃描器
（tests/test_gui_redlines.py）登記的對應欠帳同步關閉：

- WorkflowStore 的 save／load／delete／list_all —— R4：GUI 不直碰 store；
- 離線示範專案的副檔名偵測 —— R5：GUI 不自行呼叫 detect_environment()。

GUI 不得 import executor／store／jobs_store（紅線 R4/R6），但可以 import
本模組——邊界由掃描器的禁用清單機械保證。
"""
from __future__ import annotations

from typing import Any

from arcgis_automation import composition_root, jobs_store
from arcgis_automation.workflow.executor import (
    ProgressCallback,
    WorkflowExecutionResult,
    execute_workflow,
)
from arcgis_automation.workflow.models import Workflow
from arcgis_automation.workflow.store import WorkflowStore

__all__ = [
    "delete_user_workflow",
    "demo_project_extension",
    "list_user_workflows",
    "load_user_workflow",
    "ordered_node_plan",
    "run_workflow",
    "save_user_workflow",
]


def ordered_node_plan(workflow: Workflow) -> list[dict]:
    """回傳**執行順序**的節點描述，供 GUI 在開跑前預填「執行監控」表。

    順序必須與 `execute_workflow` 的 progress_callback 索引完全一致，否則
    GUI 會把結果標到錯的列上。所以這裡直接複用 executor 的排序（含
    「停用節點排到最後」的規則），不另外寫一套——兩套排序一定會分歧。

    回傳 [{"id","type","label"}...]；type 用類別中文名（顯示用），
    找不到類別時退回原始節點型別。
    """
    from arcgis_automation.workflow.executor import _topological_sort
    from arcgis_automation.workflow.node_types import NODE_TYPE_INFO

    ordered = sorted(workflow.nodes, key=lambda n: not n.enabled)
    out: list[dict] = []
    for node in _topological_sort(ordered, workflow.edges):
        cat = NODE_TYPE_INFO.get(node.type, {}).get("category", "")
        out.append({"id": node.id,
                    "type": _CATEGORY_LABEL.get(cat, cat or node.type),
                    "label": node.label or node.type})
    return out


_CATEGORY_LABEL = {
    "llm": "AI 規劃", "data_input": "資料匯入", "geoprocessing": "地理處理",
    "editing": "編輯操作", "display": "圖層顯示", "layout": "版面輸出",
    "utility": "工具節點", "agent": "專家驗證",
}


def run_workflow(
    workflow: Workflow,
    project_path: str,
    *,
    real: bool = True,
    progress_callback: ProgressCallback | None = None,
) -> WorkflowExecutionResult:
    """執行整條工作流——GUI 的唯一執行入口。

    real=True（正式執行）：偵測環境→開 job store→組 mcp_tools→建 job→
    跑 DAG，全程在本模組內完成；audit 事件回寫 store。需要 ArcGIS 授權
    與種子 .mxd，缺了會拋例外（由呼叫端轉成友善訊息）。

    real=False（離線示範）：依賴全換 mock，跑一遍流程碼但不碰 ArcGIS、
    不呼叫 LLM、不消耗 API token——讓沒有 ArcGIS 的新手也能看到
    「輸入→分析→規劃→執行」每一步。
    """
    if not real:
        return execute_workflow(workflow, _demo_mcp(), project_path,
                                progress_callback=progress_callback)
    env = composition_root.engine_router.detect_environment()
    store = jobs_store.open_or_restore(log=lambda *_a, **_k: None)
    mcp = composition_root.build_mcp_tools(store=store,
                                           detect_environment=lambda: env)
    # executor 的節點以 job_id 取狀態，不是原始路徑——必須先替這個專案建 job，
    # 再把 job_id 丟給 execute_workflow（否則每個節點都會報「job_id 不存在」，
    # 2026-09-28 真跑實測抓到）。工作流節點是明確步驟、不走 LLM 規劃，
    # spec 給空即可。
    job_id = store.create_job(project_path, env.adapter_used, {})

    def _record_audit(audit: dict) -> None:
        store.record_agent_audit(job_id, audit)

    return execute_workflow(workflow, mcp.for_job(job_id), project_path,
                            progress_callback=progress_callback,
                            audit_callback=_record_audit)


def _demo_mcp() -> Any:
    """離線示範用的 mock MCP（對齊 tests/test_agent_collaboration_e2e.py
    的 _make_mock_mcp：read_state 空圖層、propose/confirm 全成功、findings 空）。"""
    from unittest import mock

    mcp = mock.Mock()
    mcp._is_mock = True
    mcp.read_state.return_value = {"layers": [], "supported_actions": []}
    mcp.propose_change.return_value = {"change_token": "test-token",
                                       "preview_path": None, "diff_summary": "test"}
    mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}
    # 測試模式：掛「無問題」的 mock LLM client，讓 agent 節點能真正跑完。
    llm = mock.Mock()
    llm.chat_json.return_value = {"issues": [], "findings": []}
    mcp.llm_client = llm
    return mcp


def demo_project_extension() -> str:
    """離線示範專案的副檔名——跟本機實際偵測到的引擎一致
    （.mxd 給 ArcMap、.aprx 給 Pro），偵測失敗退回 .mxd：
    這個專案的部署目標是 ArcMap 10.4.1。"""
    try:
        env = composition_root.engine_router.detect_environment()
        if "pro" in str(env.adapter_used).lower():
            return ".aprx"
    except Exception:  # noqa: BLE001 — 偵測失敗不該擋住示範按鈕，退回預設即可
        pass
    return ".mxd"


# ── WorkflowStore 門面：GUI 不直碰 store（紅線 R4）───────────────────────────


def list_user_workflows() -> list[Workflow]:
    """列出使用者自存的工作流（不含內建手冊）。"""
    return WorkflowStore().list_all()


def save_user_workflow(workflow: Workflow) -> Workflow:
    """儲存工作流；結構不合法時拋 ValueError（由 GUI 轉成錯誤對話框）。"""
    return WorkflowStore().save(workflow)


def load_user_workflow(workflow_id: str) -> Workflow | None:
    """載入單一工作流；不存在回 None。"""
    return WorkflowStore().load(workflow_id)


def delete_user_workflow(workflow_id: str) -> bool:
    """刪除工作流；成功回 True。"""
    return WorkflowStore().delete(workflow_id)
