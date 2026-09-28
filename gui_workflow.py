# -*- coding: utf-8 -*-
"""工作流 Tab 統一匯出點。供 real_flow_gui_main.py 導入。"""
from gui_workflow_logic import (
    build_custom_tab,
    clear_custom_form,
    on_add_edge_clicked,
    on_add_node_clicked,
    on_load_custom_clicked,
    on_remove_edge_clicked,
    on_remove_node_clicked,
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


def attach_workflow_methods(cls) -> None:
    cls._build_handbook_tab     = build_handbook_tab
    cls._build_custom_tab       = build_custom_tab
    cls._load_workflow_cards    = load_workflow_cards
    cls._run_selected_workflow  = run_selected_workflow
    cls._on_add_node_clicked    = on_add_node_clicked
    cls._on_remove_node_clicked = on_remove_node_clicked
    cls._on_add_edge_clicked    = on_add_edge_clicked
    cls._on_remove_edge_clicked = on_remove_edge_clicked
    cls._on_save_custom_clicked = on_save_custom_clicked
    cls._on_load_custom_clicked = on_load_custom_clicked
    cls._clear_custom_form      = clear_custom_form
    cls._get_workflow           = get_workflow
    cls._delete_user_workflow   = delete_user_workflow
    cls._select_workflow        = select_workflow
    cls._run_workflow_bg        = _run_workflow_bg
    cls._switch_tab             = _switch_tab


def _switch_tab(self, tab_name: str) -> None:  # noqa: D401
    self._current_tab = tab_name  # type: ignore[attr-defined]
    for attr in ("_task_frame", "_handbook_tab", "_custom_tab"):
        frame = getattr(self, attr, None)
        if frame is not None:
            frame.pack_forget()
    if hasattr(self, "_input_area_frame") and self._input_area_frame is not None:
        self._input_area_frame.pack_forget()
    if tab_name == "task":
        saved_task_id = getattr(self, "_selected_task_id", None)
        self._build_task_selector()
        if saved_task_id:
            self._select_task(saved_task_id)
    elif tab_name == "handbook":
        tab = self._handbook_tab  # type: ignore[attr-defined]
        if tab is not None:
            tab.pack(fill="both", expand=True)
    elif tab_name == "custom":
        tab = self._custom_tab  # type: ignore[attr-defined]
        if tab is not None:
            tab.pack(fill="both", expand=True)
    self._redraw_tabs()


def run_workflow_bg(self, wf, project_path: str) -> None:  # noqa: D401
    from arcgis_automation.workflow.executor import execute_workflow
    from unittest import mock
    mcp = mock.Mock()
    mcp._is_mock = True
    mcp.read_state.return_value = {"layers": [], "supported_actions": []}
    mcp.propose_change.return_value = {"change_token": "test-token",
                                       "preview_path": None, "diff_summary": "test"}
    mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}
    # 測試模式：掛一個「無問題」的 mock LLM client，讓 5 個 agent 節點
    # （code_review / security_audit / data_quality_check / workflow_validation /
    # test_generation）能真正跑完而不拋「無法建立 LLM client」。
    # 跟 tests/test_agent_collaboration_e2e.py::_make_mock_mcp 對齊，但 findings 空。
    llm = mock.Mock()
    llm.chat_json.return_value = {"issues": [], "findings": []}
    mcp.llm_client = llm

    self._mock_mode = True  # type: ignore[attr-defined]
    if hasattr(self, "_mode_banner"):
        self._mode_banner.configure(text="\U0001f6e8\ufe0f  測試模式 \u2014 不消耗 API Token")

    total = len(wf.nodes)
    idx = [0]

    def _progress(done, total_n, label, result):
        idx[0] += 1
        self._log_box.configure(state="normal")
        ok = result.get("success", False)
        tag = "success" if ok else "error"
        self._log_box.insert("end", "[" + tag.upper() + "] " + label + "\n", tag)
        self._log_box.see("end")
        self._log_box.configure(state="disabled")
        ratio = max(0, min(1, idx[0] / max(1, total)))
        width = self._progress_bar.winfo_width()
        if width <= 1:
            width = self._progress_bar.winfo_reqwidth()
        self._progress_bar.coords(self._progress_fill,
                                  2, 2, 2 + (width - 4) * ratio, 12)
        self._step_label.configure(text=label)
        self._step_counter.configure(text=str(idx[0]) + " / " + str(total))

    try:
        result = execute_workflow(wf, mcp, project_path,
                                  progress_callback=_progress)
        ok = result.all_succeeded
        self._log_box.configure(state="normal")
        if ok:
            self._log_box.insert("end", "\u2705 工作流執行完成！\n", "success")
        else:
            self._log_box.insert("end",
                                 "\u26a0 部分完成：成功 " + str(result.success_count)
                                 + "，失敗 " + str(result.failure_count) + "\n",
                                 "error")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")
    except Exception as exc:  # noqa: BLE001
        self._log_box.configure(state="normal")
        self._log_box.insert("end", "[ERROR] " + str(exc) + "\n", "error")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")
    finally:
        self._wf_running = False  # type: ignore[attr-defined]
        self._mock_mode = False  # type: ignore[attr-defined]
        if hasattr(self, "_mode_banner"):
            self._mode_banner.configure(text="")
        if self._btn_run:
            self._btn_run.configure(state="normal", text="\u25b8  開始執行")
            self._btn_demo.configure(state="normal")
            self._btn_clear.configure(state="normal")
        self._status_var.set("就緒 \u2014 可以執行下一個任務")
        self._step_label.configure(text="\u8acb\u5148\u9078\u64c7\u4efb\u52d9")
        self._step_counter.configure(text="")
        width = self._progress_bar.winfo_width()
        if width <= 1:
            width = self._progress_bar.winfo_reqwidth()
        self._progress_bar.coords(self._progress_fill, 2, 2, 2, 12)


def _run_workflow_bg(self, wf, project_path: str) -> None:  # noqa: D401
    run_workflow_bg(self, wf, project_path)
