# -*- coding: utf-8 -*-
"""工作流 Tab 統一匯出點。供 real_flow_gui_main.py 導入。"""
from gui_workflow_logic import (
    build_custom_tab,
    clear_custom_form,
    on_add_edge_clicked,
    on_load_custom_clicked,
    on_save_custom_clicked,
)
from gui_workflow_tabs import (
    delete_user_workflow,
    get_workflow,
    load_workflow_cards,
    run_selected_workflow,
    select_workflow,
    build_handbook_tab,
)
from arcgis_automation.gui_presets import TASKS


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


def _switch_tab(self, tab_name: str) -> None:  # noqa: D401
    self._current_tab = tab_name  # type: ignore[attr-defined]
    # 先全部收起，再依分頁按正確順序重排——舊版只選擇性 forget，切走再切回
    # 自然語言分頁時，AI 人格／執行狀態會跑到卡片上方（2026-09-28 走查發現的
    # 資訊架構錯亂）。統一收起再排能保證順序一致，也讓 AI 人格只在自然語言
    # 分頁出現、執行狀態排在各分頁內容之後。
    for attr in ("_task_frame", "_agent_frame", "_input_area_frame",
                 "_log_frame", "_handbook_tab", "_custom_tab"):
        frame = getattr(self, attr, None)
        if frame is not None:
            frame.pack_forget()
    if tab_name == "task":
        # 順序：01 工作模式 → 02 AI 人格 → 03 需求輸入 → 04 執行狀態。
        # 先放 log，_select_task 重建輸入區時會用 before= 插到 log 之前，確保順序正確。
        self._build_task_selector()
        if getattr(self, "_agent_frame", None) is not None:
            self._agent_frame.pack(fill="x", padx=16, pady=(10, 4))
        if getattr(self, "_log_frame", None) is not None:
            self._log_frame.pack(fill="x", padx=16, pady=(8, 0))
        self._select_task(getattr(self, "_selected_task_id", None) or TASKS[0]["id"])
    elif tab_name == "handbook":
        self._handbook_tab.pack(fill="both", expand=True)  # type: ignore[attr-defined]
        if getattr(self, "_log_frame", None) is not None:
            self._log_frame.pack(fill="x", padx=16, pady=(8, 0))
    elif tab_name == "custom":
        self._custom_tab.pack(fill="both", expand=True)  # type: ignore[attr-defined]
    # 切換分頁一律捲回頂端——否則沿用上一個分頁（或剛跑完的 demo）的捲動位置，
    # 內容較短的分頁會停在空白處（2026-09-28 走查發現切到手冊分頁一片空白）。
    try:
        self._root.update_idletasks()
        self._scroll_canvas.yview_moveto(0.0)
    except Exception:  # noqa: BLE001
        pass
    self._redraw_tabs()


def run_workflow_in_background(self, wf, project_path: str, real: bool = False) -> None:  # noqa: D401
    """背景執行緒：透過服務層執行工作流（真跑或示範），把進度事件丟進
    self._wf_queue。編排職責（組環境→開 store→組 adapter→跑 DAG）已收進
    arcgis_automation.workflow.service——GUI 不再兼任 Orchestrator
    （GUI_BACKEND_CONTRACTS §3-6，2026-10-30 方案 B）。絕不從此執行緒直接
    碰 Tk 元件（tkinter 非執行緒安全）；UI 更新一律交給主執行緒的
    _poll_wf_queue（對齊自然語言流程的 queue+poll，2026-09-28 走查發現原本
    直接跨執行緒改 widget 是 undefined behavior）。"""
    from arcgis_automation.workflow import service as workflow_service
    q = self._wf_queue
    total = len(wf.nodes)
    idx = [0]

    def _progress(done, total_n, label, result):
        idx[0] += 1
        q.put(("node", idx[0], total, label, result.get("success", False), result))

    try:
        result = workflow_service.run_workflow(wf, project_path, real=real,
                                               progress_callback=_progress)
        q.put(("done", result.all_succeeded, result.success_count, result.failure_count))
    except Exception as exc:  # noqa: BLE001
        q.put(("error", str(exc)))


def _run_workflow_bg(self, wf, project_path: str, real: bool = False) -> None:  # noqa: D401
    """主執行緒：設定橫幅／說明、建立事件佇列、啟動 worker（真跑或示範）與輪詢器。"""
    import queue as _queue
    import threading
    self._wf_real = real  # type: ignore[attr-defined]  # 供 _poll_wf_queue 決定用語
    self._mock_mode = not real  # type: ignore[attr-defined]
    self._log_box.configure(state="normal")
    if real:
        if hasattr(self, "_mode_banner"):
            self._mode_banner.configure(text="⚙  正式執行 — 對真實 ArcGIS 專案操作")
        self._log_box.insert("end",
                             "⚙ 正式執行：對真實專案逐一執行工作流節點；"
                             "需要 ArcGIS 與種子 .mxd，若缺會直接報錯。\n", "step")
    else:
        if hasattr(self, "_mode_banner"):
            self._mode_banner.configure(text="\U0001f6e8️  測試模式 — 不消耗 API Token")
        self._log_box.insert("end",
                             "\U0001f6c8 測試模式：AI 專家節點會實際檢查；需要 ArcGIS 或"
                             "完整 AI 規劃的節點僅示範，會標為「測試略過」，不是錯誤。\n", "step")
    self._log_box.configure(state="disabled")
    self._wf_queue = _queue.Queue()  # type: ignore[attr-defined]
    threading.Thread(target=run_workflow_in_background,
                     args=(self, wf, project_path, real),
                     daemon=True).start()
    self._poll_wf_queue()


def _poll_wf_queue(self) -> None:  # noqa: D401
    """主執行緒輪詢工作流事件佇列，安全更新 log／進度／完成訊息。"""
    import queue as _queue
    finished = False
    try:
        while True:
            ev = self._wf_queue.get_nowait()
            self._log_box.configure(state="normal")
            real = getattr(self, "_wf_real", False)
            if ev[0] == "node":
                _, i, total, label, ok, node_result = ev
                preview_only = bool(node_result.get("result", {}).get("preview_only"))
                if ok:
                    tag, prefix = "success", "[預覽完成]" if preview_only else "[通過]"
                elif real:
                    tag, prefix = "error", "[失敗]"       # 真跑失敗＝真的錯誤
                else:
                    tag, prefix = "step", "[測試略過]"     # 示範：非錯誤
                self._log_box.insert("end", prefix + " " + label + "\n", tag)
                if preview_only:
                    preview = node_result.get("result", {}).get("preview", {})
                    token = preview.get("change_token", "")
                    summary = preview.get("diff_summary", "")
                    self._log_box.insert("end", "  待人工批准；token=" + token + "\n", "step")
                    if summary:
                        self._log_box.insert("end", "  " + summary + "\n", "step")
                ratio = max(0, min(1, i / max(1, total)))
                w = self._progress_bar.winfo_width()
                if w <= 1:
                    w = self._progress_bar.winfo_reqwidth()
                self._progress_bar.coords(self._progress_fill, 2, 2, 2 + (w - 4) * ratio, 14)
                self._step_label.configure(text=label)
                self._step_counter.configure(text=str(i) + " / " + str(total))
            elif ev[0] == "done":
                _, all_ok, sc, fc = ev
                if real:
                    if all_ok:
                        self._log_box.insert("end", "✅ 執行完成：所有節點成功！\n", "success")
                    else:
                        self._log_box.insert("end",
                                             "⚠️ 執行完成：" + str(sc) + " 個節點成功、" + str(fc)
                                             + " 個失敗，請看上方標「[失敗]」的節點訊息。\n", "error")
                elif all_ok:
                    self._log_box.insert("end", "✅ 測試示範完成：所有節點通過！\n", "success")
                else:
                    self._log_box.insert("end",
                                         "✅ 測試示範完成：" + str(sc) + " 個節點通過；" + str(fc)
                                         + " 個需真實環境（ArcGIS／完整 AI 規劃）的節點已在測試模式略過，"
                                         "正式執行時才會真的跑。\n", "success")
                finished = True
            elif ev[0] == "error":
                self._log_box.insert("end", "[ERROR] " + ev[1] + "\n", "error")
                finished = True
            self._log_box.see("end")
            self._log_box.configure(state="disabled")
    except _queue.Empty:
        pass
    if finished:
        self._wf_finish()
    else:
        self._root.after(80, self._poll_wf_queue)


def _wf_finish(self) -> None:  # noqa: D401
    """工作流結束後在主執行緒重置按鈕／狀態列／進度條。"""
    self._wf_running = False  # type: ignore[attr-defined]
    self._mock_mode = False  # type: ignore[attr-defined]
    if hasattr(self, "_mode_banner"):
        self._mode_banner.configure(text="")
    if self._btn_run:
        self._btn_run.configure(state="normal", text="▸  開始執行")
        self._btn_demo.configure(state="normal")
        self._btn_clear.configure(state="normal")
    self._status_var.set("就緒 — 可以執行下一個任務")
    self._step_label.configure(text="請先選擇任務")
    self._step_counter.configure(text="")
    w = self._progress_bar.winfo_width()
    if w <= 1:
        w = self._progress_bar.winfo_reqwidth()
    self._progress_bar.coords(self._progress_fill, 2, 2, 2, 14)
