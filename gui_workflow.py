# -*- coding: utf-8 -*-
"""工作流 Tab 統一匯出點：頁面切換與工作流執行事件流。

2026-10-30 第二次重設計：執行事件不再只寫純文字 log，而是同時餵給
`gui_exec_panel` 的節點執行表（`exec_enter` / `exec_mark`），讓「第幾個
節點正在跑、跑多久、哪一個失敗」在畫面上是結構化的一張表，不必讀文字。
原始文字仍完整寫進「原始日誌」分頁，稽核軌跡不減。
"""
from __future__ import annotations

from arcgis_automation.errors import WorkspaceBusyError
from arcgis_automation.gui_presets import TASKS
from gui_handlers import _set_progress
from gui_style import set_toggle_active
from gui_workflow_logic import (
    build_custom_tab,
    clear_custom_form,
    on_add_edge_clicked,
    on_load_custom_clicked,
    on_save_custom_clicked,
)
from gui_workflow_tabs import (
    build_handbook_tab,
    delete_user_workflow,
    get_workflow,
    load_workflow_cards,
    run_selected_workflow,
    select_workflow,
)


def attach_workflow_methods(cls) -> None:
    cls._build_handbook_tab     = build_handbook_tab
    cls._build_custom_tab       = build_custom_tab
    cls._load_workflow_cards    = load_workflow_cards
    cls._run_selected_workflow  = run_selected_workflow
    cls._on_add_edge_clicked    = on_add_edge_clicked
    cls._on_save_custom_clicked = on_save_custom_clicked
    cls._on_load_custom_clicked = on_load_custom_clicked
    cls._clear_custom_form      = clear_custom_form
    cls._get_workflow           = get_workflow
    cls._delete_user_workflow   = delete_user_workflow
    cls._select_workflow        = select_workflow
    cls._run_workflow_bg        = _run_workflow_bg
    cls._poll_wf_queue          = _poll_wf_queue
    cls._wf_finish              = _wf_finish
    cls._switch_tab             = _switch_tab


_PAGE_ATTR = {"task": "_task_page", "handbook": "_handbook_tab",
              "custom": "_custom_tab"}


def _switch_tab(self, tab_name: str) -> None:  # noqa: D401
    """切換主工作區頁面：只 pack／unpack，不重建（避免孤兒化與輸入遺失）。"""
    if tab_name not in _PAGE_ATTR:
        return
    self._current_tab = tab_name  # type: ignore[attr-defined]
    for attr in _PAGE_ATTR.values():
        frame = getattr(self, attr, None)
        if frame is not None:
            frame.pack_forget()
    frame = getattr(self, _PAGE_ATTR[tab_name], None)
    if frame is not None:
        frame.pack(fill="both", expand=True, padx=12, pady=(10, 0))
    for item in getattr(self, "_tab_btns", []):
        set_toggle_active(item["btn"], item["name"] == tab_name)
    if tab_name == "task" and not getattr(self, "_running", False):
        self._select_task(getattr(self, "_selected_task_id", None) or TASKS[0]["id"])
    elif tab_name == "handbook" and hasattr(self, "_load_workflow_cards"):
        self._load_workflow_cards()


def run_workflow_in_background(self, wf, project_path: str, real: bool = False,
                               visible: bool = False,
                               save_project: bool = False) -> None:  # noqa: D401
    """背景執行緒：透過服務層執行工作流（真跑或示範），把進度事件丟進
    self._wf_queue。編排職責（組環境→開 store→組 adapter→跑 DAG）已收進
    arcgis_automation.workflow.service——GUI 不再兼任 Orchestrator
    （GUI_BACKEND_CONTRACTS §3-6，2026-10-30 方案 B）。絕不從此執行緒直接
    碰 Tk 元件（tkinter 非執行緒安全）；UI 更新一律交給主執行緒的
    _poll_wf_queue。"""
    from arcgis_automation.workflow import service as workflow_service
    q = self._wf_queue
    total = len(wf.nodes)
    idx = [0]

    def _progress(done, total_n, label, result):
        idx[0] += 1
        q.put(("node", idx[0], total, label, result.get("success", False), result))

    def _status(message):
        # 開 QGIS 視窗的握手實測 14–21 秒，這段是唯一的使用者回饋；
        # 走佇列回主執行緒，絕不在此執行緒碰 Tk 元件。
        q.put(("status", message))

    try:
        result = workflow_service.run_workflow(wf, project_path, real=real,
                                               visible=visible,
                                               progress_callback=_progress,
                                               status_callback=_status,
                                               save_project=save_project)
        q.put(("done", result.all_succeeded, result.success_count, result.failure_count))
    except WorkspaceBusyError as exc:
        # 同一個專案檔已經有另一個執行在寫（§24 per-project 互斥鎖）。這不是
        # 錯誤設定，是正確的互斥行為——訊息原樣給使用者看，不要當成 [ERROR]。
        q.put(("busy", str(exc)))
    except Exception as exc:  # noqa: BLE001
        q.put(("error", str(exc)))


def _visible_project_note(project_path: str, save_project: bool = False) -> str:  # noqa: D401
    """執行前就講清楚「開哪個專案、變更會不會留下」——事後再解釋已經來不及。"""
    if project_path.lower().endswith((".qgs", ".qgz")):
        tail = ("執行後會把變更存回這個檔，原檔會先備份一份。" if save_project
                else "執行期間的變更不會存回原檔。")
        return "會在該視窗載入你的專案：%s。%s" % (project_path, tail)
    if project_path:
        # 背景模式的 .mxd／.aprx 留在同一欄是最常見的誤用；先講，不要等 20 秒。
        return ("「%s」不是 QGIS 專案（.qgs／.qgz）；可見模式需要 QGIS 專案，"
                "這次執行會直接報錯。" % project_path)
    return ("該視窗是空白專案（沒有指定 .qgs／.qgz）；你在裡面改的樣式、"
            "加的圖層都不會被保存。")


def _run_workflow_bg(self, wf, project_path: str, real: bool = False,
                     visible: bool = False, save_project: bool = False) -> None:  # noqa: D401
    """主執行緒：預填節點執行表、建立事件佇列、啟動 worker 與輪詢器。"""
    import queue as _queue
    import threading

    from arcgis_automation.workflow import service as workflow_service

    self._wf_real = real  # type: ignore[attr-defined]
    self._wf_running = True  # type: ignore[attr-defined]
    # 服務層的 visible 只在 real=True 時生效（real=False 走全 mock、不會開視窗），
    # 所以「要不要開視窗」以兩者同時成立為準，避免標題寫可見模式卻沒視窗。
    show_window = bool(visible and real)
    plan = workflow_service.ordered_node_plan(wf)
    mode = ("可見模式（QGIS 視窗）" if show_window
            else ("正式執行" if real else "離線示範"))
    self.exec_begin_plan(plan, "%s：%s" % (mode, wf.name))
    self.exec_log("開始執行「%s」— %d 個節點（%s）"
                  % (wf.name, len(plan), mode), "step")
    if plan:
        self.exec_enter(0)  # 第一個節點立刻轉「執行中」
    if show_window:
        self.exec_log("可見模式：會開啟 QGIS Desktop 視窗，圖層與處理結果會即時"
                      "顯示在 QGIS 自己的介面上。", "step")
        # 先講清楚，避免使用者在那個視窗裡改了半天樣式，關窗後全部消失。
        self.exec_log(_visible_project_note(project_path, save_project), "muted")
    elif visible:
        self.exec_log("可見模式只在「真實 ArcGIS」模式生效；離線示範不會開啟引擎視窗。")
    elif real:
        self.exec_log("正式執行會操作真實 ArcGIS 專案；缺少 ArcGIS 或種子 .mxd 會直接報錯。")
    else:
        self.exec_log("離線示範不碰 ArcGIS、不呼叫 LLM、不消耗 API；"
                      "需要真實環境的節點會標為「略過」，不是錯誤。")
    self._wf_queue = _queue.Queue()  # type: ignore[attr-defined]
    threading.Thread(target=run_workflow_in_background,
                     args=(self, wf, project_path, real, show_window,
                           bool(save_project and show_window)),
                     daemon=True).start()
    self._poll_wf_queue()


def _node_detail(inner: dict) -> str:  # noqa: D401
    """從節點結果抽出給「摘要」欄看的一行說明。"""
    if not isinstance(inner, dict):
        return ""
    for key in ("message", "summary", "diff_summary", "detail"):
        value = inner.get(key)
        if value:
            return str(value)[:120]
    preview = inner.get("preview")
    if isinstance(preview, dict) and preview.get("diff_summary"):
        return str(preview["diff_summary"])[:120]
    return "成功"


def _poll_wf_queue(self) -> None:  # noqa: D401
    """主執行緒輪詢工作流事件佇列，更新節點表／進度／訊息。"""
    import queue as _queue
    finished = False
    real = getattr(self, "_wf_real", False)
    try:
        while True:
            ev = self._wf_queue.get_nowait()
            if ev[0] == "node":
                _, i, total, label, ok, node_result = ev
                idx = i - 1
                inner = node_result.get("result", {}) or {}
                preview_only = bool(isinstance(inner, dict)
                                    and inner.get("preview_only"))
                if preview_only:
                    token = str((inner.get("preview") or {}).get("change_token", ""))
                    self.exec_mark(idx, "preview", "待人工批准；token=" + token)
                elif node_result.get("skipped"):
                    self.exec_mark(idx, "skip", "節點已停用")
                elif ok:
                    self.exec_mark(idx, "ok", _node_detail(inner))
                elif real:
                    self.exec_mark(idx, "fail", str(node_result.get("error", ""))[:120])
                else:
                    self.exec_mark(idx, "skip", "測試模式略過（需真實環境）")
                prefix = "[通過]" if ok else ("[失敗]" if real else "[測試略過]")
                self.exec_raw(prefix + " " + label)
                # 下一個節點轉「執行中」——executor 只在節點**完成**時回呼，
                # 所以「執行中」由上一列的完成事件推導，才會在下一個節點跑
                # 的期間持續顯示，而不是一閃而過。
                self.exec_enter(idx + 1)
                _set_progress(self, i, total)
            elif ev[0] == "status":
                # 引擎啟動／就緒的即時提示（不是節點事件，不動節點表）。
                self.exec_log(ev[1], "muted")
            elif ev[0] == "done":
                _, all_ok, sc, fc = ev
                self.exec_finish(all_ok)
                if real:
                    if all_ok:
                        self.exec_log("執行完成：%d 個節點全部成功。" % sc, "ok")
                    else:
                        self.exec_log("執行完成：%d 個成功、%d 個失敗——"
                                      "請看節點表標紅的列。" % (sc, fc), "fail")
                elif all_ok:
                    self.exec_log("離線示範完成：%d 個節點通過。" % sc, "ok")
                else:
                    self.exec_log("離線示範完成：%d 個通過、%d 個需真實環境而略過。"
                                  % (sc, fc), "ok")
                finished = True
            elif ev[0] == "error":
                self.exec_log("[ERROR] " + ev[1], "fail")
                self.exec_raw("[ERROR] " + ev[1], "error")
                self.exec_finish(False)
                finished = True
            elif ev[0] == "busy":
                # 專案被另一個執行佔用：不是失敗，是「這次不該開始」。訊息本身
                # 已經寫清楚是誰在跑、開始於何時，不再加英文前綴蓋掉它。
                self.exec_log("[無法開始] " + ev[1], "fail")
                self.exec_raw("[無法開始] " + ev[1], "error")
                self.exec_finish(False)
                finished = True
    except _queue.Empty:
        pass
    if finished:
        self._wf_finish()
    else:
        self._root.after(80, self._poll_wf_queue)


def _wf_finish(self) -> None:  # noqa: D401
    """工作流結束後在主執行緒重置按鈕／狀態列。"""
    self._wf_running = False  # type: ignore[attr-defined]
    if hasattr(self, "_mode_banner_var"):
        self._mode_banner_var.set("")
    btn = getattr(self, "_btn_wf_run", None)
    if btn is not None:
        btn.configure(state="normal", text="▶  執行選中工作流")
    self._status_var.set("就緒 — 可以執行下一個工作流")
