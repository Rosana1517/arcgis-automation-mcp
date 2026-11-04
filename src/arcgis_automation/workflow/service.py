# -*- coding: utf-8 -*-
"""工作流服務層：把「組環境→開 store→組 adapter→跑 DAG」收離 GUI。

2026-10-30 拍板（審查 FINDING-001）：GUI_BACKEND_CONTRACTS §3-6「GUI 兼任
Orchestrator」的整治採**方案 B（行程內服務層）**——編排職責（偵測環境、開
jobs store、組 mcp_tools、建 job、執行 DAG）收進本模組，呼叫端只呼叫單一入口。

> 2026-11-04（D-ROADMAP-01）：原 tkinter 桌面 GUI（gui_workflow.py 等）已全數
> 移除，連帶 tests/test_gui_redlines.py 與其紅線欠帳一併移除。本服務層設計上就
> GUI-agnostic，續由網頁測控台橋接層與其他呼叫端（visible_qgis_project、各測試）
> 使用，介面與部署模型不變。以下段落為當時（tkinter 時期）的歷史整治說明。

本模組同時收編當時 GUI 側的直連行為，關閉紅線欠帳：WorkflowStore 的
save／load／delete／list_all（R4：呼叫端不直碰 store）、離線示範專案的副檔名
偵測（R5：呼叫端不自行 detect_environment）。
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any, Callable

from arcgis_automation import composition_root, jobs_store
from arcgis_automation.workflow.executor import ProgressCallback, WorkflowExecutionResult
from arcgis_automation.runtime_lane import QueuePriority
from arcgis_automation.workflow.models import Workflow
from arcgis_automation.workflow.run_guard import execute_workflow
from arcgis_automation.workflow.store import WorkflowStore

__all__ = [
    "delete_user_workflow",
    "demo_project_extension",
    "list_user_workflows",
    "load_user_workflow",
    "ordered_node_plan",
    "run_workflow",
    "save_user_workflow",
    "visible_engine_status",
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


def visible_engine_status() -> dict:
    """回報「看得到引擎視窗」這個模式現在能不能用——給 GUI 勾選框顯示。

    只做**靜態**檢查（不啟動 QGIS）：真正的能力判定是 `QgisVisibleSession.start()`
    的握手，那一步要 14–21 秒，不能卡在勾選框上。這裡只擋掉「必然失敗」的情況，
    讓使用者早點看到原因，而不是按了執行才等一分鐘拿一個錯誤。
    """
    from arcgis_automation.engine_selection import detect_qgis
    from arcgis_automation.visible_qgis import VisibleQgisError, find_gui_exe

    root = detect_qgis()
    if not root:
        return {"available": False, "qgis_root": None,
                "reason": "找不到 QGIS 安裝（可見模式需要 QGIS Desktop）"}
    try:
        exe = find_gui_exe(root)
    except VisibleQgisError as exc:
        return {"available": False, "qgis_root": root, "reason": str(exc)}
    if not os.path.isfile(os.path.join(root, "bin", "o4w_env.bat")):
        return {"available": False, "qgis_root": root,
                "reason": "缺少 bin\\o4w_env.bat：QGIS 的 Python 支援不會載入，"
                          "--code 會靜默失效（GUI 正常但指令不執行）"}
    return {"available": True, "qgis_root": root, "exe": exe, "reason": ""}


StatusCallback = Callable[[str], None]


def _notify(callback: StatusCallback | None, message: str) -> None:
    """狀態提示是「順便告訴使用者」——回呼拋錯不得讓啟動失敗。"""
    if callback is None:
        return
    try:
        callback(message)
    except Exception:  # noqa: BLE001
        pass


def _tick_wait(on_status: StatusCallback, stop: threading.Event) -> None:
    """握手期間每 5 秒補一次「還在等」，避免使用者以為程式卡住。"""
    started = time.monotonic()
    while not stop.wait(5.0):
        _notify(on_status, "QGIS 仍在啟動…已等待 %.0f 秒"
                % (time.monotonic() - started))


def _open_visible_session(on_status: StatusCallback | None = None,
                          project_path: str = "",
                          save_project: bool = False) -> Any:
    """啟動 QGIS 視窗並回傳 session；失敗拋 VisibleQgisError（訊息可直接顯示）。

    握手實測 14–21 秒。這段期間 GUI 收不到任何事件，使用者會看到第一列卡在
    「執行中」而沒有任何訊息——先報預期時間、再定期補心跳，才不會被當成當掉。
    """
    from arcgis_automation.visible_qgis import QgisVisibleSession, VisibleQgisError
    from arcgis_automation.visible_qgis_project import resolve_project_path

    status = visible_engine_status()
    if not status["available"]:
        raise VisibleQgisError(status["reason"])
    project = resolve_project_path(project_path)
    session = QgisVisibleSession(status["qgis_root"], project_path=project,
                                 save_project=bool(save_project and project))
    _notify(on_status, "正在啟動 QGIS Desktop 視窗…首次啟動可能需要 1 分鐘以上，請稍候。")
    if project:
        _notify(on_status, "會在該視窗載入你的專案：%s（%s）。"
                % (os.path.basename(project),
                   "執行後會存回並先備份原檔" if save_project
                   else "執行期間的變更不會存回"))
    stop = threading.Event()
    if on_status is not None:
        threading.Thread(target=_tick_wait, args=(on_status, stop),
                         daemon=True).start()
    try:
        session.start()
    finally:
        stop.set()
    _notify(on_status, "QGIS 視窗已就緒，開始執行工作流。")
    return session


def _close_visible_session(session: Any, on_status: StatusCallback | None) -> None:
    """關窗並回報存檔結果——寫不寫、備份在哪、有沒有變更被丟棄，都不能靜默。"""
    from arcgis_automation.visible_qgis_project import shutdown_notice

    try:
        notice = shutdown_notice(session.close() or {})
    except Exception as exc:  # noqa: BLE001 — 不蓋掉執行結果，但也不能靜默（視窗可能還開著）
        _notify(on_status, "QGIS 視窗關不掉（%s）；可能有變更沒存回，請手動確認。" % exc)
        return
    if notice:
        _notify(on_status, notice)


def run_workflow(
    workflow: Workflow,
    project_path: str,
    *,
    real: bool = True,
    visible: bool = False,
    progress_callback: ProgressCallback | None = None,
    status_callback: StatusCallback | None = None,
    save_project: bool = False,
) -> WorkflowExecutionResult:
    """執行整條工作流——GUI 的唯一執行入口。

    real=True（正式執行）：偵測環境→開 job store→組 mcp_tools→建 job→
    跑 DAG，全程在本模組內完成；audit 事件回寫 store。需要 ArcGIS 授權
    與種子 .mxd，缺了會拋例外（由呼叫端轉成友善訊息）。

    visible=True（可見模式）：先開一個 QGIS Desktop 視窗，QGIS 節點改在
    那個視窗的進程內跑 `processing`，結果圖層即時掛進它的「圖層」面板與
    畫布——使用者看得到一層層出現。參數與背景模式完全相同，只是換執行核心。
    整條工作流共用同一個視窗，結束後關閉。
    **目前只支援 QGIS**：ArcMap 的授權簽章在本機無效（114 個 FEATURE 共用
    同一個 SIGN，lmgrd9.log 記 `inconsistent authentication code`），
    ArcMap 根本起不來，所以沒有可看的視窗。

    real=False（離線示範）：依賴全換 mock，跑一遍流程碼但不碰 ArcGIS、
    不呼叫 LLM、不消耗 API token——讓沒有 ArcGIS 的新手也能看到
    「輸入→分析→規劃→執行」每一步。
    """
    if not real:
        # 離線示範全 mock、不碰共享資源：不取鎖，否則「兩份示範不能同時跑」。
        return execute_workflow(workflow, _demo_mcp(), project_path,
                                lock_project=False,
                                progress_callback=progress_callback)
    env, adapter = composition_root.resolve_run_engine(visible)
    store = jobs_store.open_or_restore(log=lambda *_a, **_k: None)
    # 可見模式：project_path 是**要給 QGIS 開的專案**（.qgs／.qgz），不是 ArcGIS
    # 的 .mxd。留空＝空白專案，job 記錄要如實寫成空白，不能假裝有專案。
    job_project = project_path or ""
    if visible and not job_project:
        job_project = "<可見模式：QGIS 空白專案>"
    # **先建 job 再開視窗**：開視窗要 14–21 秒且可能失敗，失敗時 job 已經存在，
    # 才有地方留下「為什麼沒開起來」——最需要追查的情境不能沒有紀錄。
    job_id = store.create_job(job_project, adapter, {})
    # 只有「真的要求了可見模式」才留記錄——沒要求就沒有需要事後解釋的東西，
    # 每輪都寫一筆 requested=False 只是噪音（且會打破既有 run 的 audit 契約）。
    session = None
    if visible:
        store.record_agent_audit(job_id, {
            "kind": "visible_mode_requested", "requested": True,
            "effective": None, "engine": "qgis", "project": job_project})
        try:
            session = _open_visible_session(status_callback, project_path,
                                            save_project)
        except Exception as exc:
            store.record_agent_audit(job_id, {
                "kind": "visible_mode_failed", "requested": True,
                "effective": False, "reason": str(exc)})
            raise
        store.record_agent_audit(job_id, {
            "kind": "visible_mode_effective", "requested": True,
            "effective": True, "degraded_reason": None,
            "session_dir": getattr(session, "session_dir", None),
            "pid": getattr(session, "pid", None)})
    try:
        mcp = composition_root.build_mcp_tools(store=store,
                                               detect_environment=lambda: env,
                                               visible_session=session)
        # executor 節點以 job_id（非原始路徑）取狀態，故先建 job 再丟 job_id（2026-09-28
        # 真跑抓到）。§24：runtime=adapter 同引擎排隊序列化；可見模式給最高優先序。
        def _record_audit(audit: dict) -> None:
            store.record_agent_audit(job_id, audit)

        priority = QueuePriority.VISIBLE if visible else QueuePriority.NORMAL
        return execute_workflow(workflow, mcp.for_job(job_id), project_path,
                                runtime=str(adapter or ""), priority=priority,
                                progress_callback=progress_callback,
                                audit_callback=_record_audit)
    finally:
        if session is not None:
            _close_visible_session(session, status_callback)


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
