# -*- coding: utf-8 -*-
"""新手引導式 ArcGIS 自動化 GUI 主體。被 real_flow_gui.py 導入；不要直接執行。

⚠️ 已棄用（DEPRECATED）：此 tkinter 介面依 D-ROADMAP-01 標記棄用，正式介面改為
網頁測控台（gui-redesign/）。棄用提示掛在啟動入口 real_flow_gui.py::main()，
本檔維持原行為以保留既有測試與打包契約；詳見 ROADMAP.md §4。

2026-10-30 第二次重設計：本檔只負責**組裝**——樣式（gui_style）、骨架
（gui_shell）、執行監控（gui_exec_panel）、三個頁面（gui_page_task／
gui_workflow_tabs／gui_workflow_logic）各自獨立，本檔把它們接起來並持有
跨頁狀態（選取任務、執行中旗標、事件佇列）。
"""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import messagebox

from gui_exec_panel import attach_exec_methods
from gui_handlers import (
    _set_running,
    build_pre_run_text,
    demo_project_path,
    poll_log_queue,
    reset_progress,
    run_background,
    run_demo_background,
    validate_inputs,
)
from gui_page_task import attach_task_page_methods
from gui_shell import attach_shell_methods
from gui_style import init_style
from gui_theme import BG
from gui_widgets import _StructuredLog
from arcgis_automation.gui_presets import (
    HELP_TEXTS, STEP_LABELS, STEP_MARKERS, TASKS,
)
from arcgis_automation.llm_clients.agent_registry import LLMAgent
from arcgis_automation.structured_logger import StructuredLogger
from arcmap_mcp_server.diagnostics import collect_diagnostics
from gui_workflow import attach_workflow_methods


class SmokeTestGUI:
    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._log_queue = queue.Queue()
        self._worker: threading.Thread | None = None
        self._data_sources: list[str] = []
        self._selected_task_id: str | None = None
        self._running = False
        self._is_demo_run = False
        # 記住最後一次自動帶入的範例文字，用來分辨「使用者沒動過」與「自己打的」。
        self._last_example_text = ""

        root.title("ArcGIS 自動化助手")
        root.geometry("1180x880")
        root.minsize(1000, 760)
        root.configure(bg=BG)

        self._btn_run = self._btn_demo = self._btn_clear = None
        self._agent_var = tk.StringVar(value=LLMAgent.OPENAI_COMPATIBLE.value)
        self._output_var = tk.StringVar()
        self._wf_running = False
        self._current_tab = "task"

        # ttk 樣式必須在任何 ttk 元件建立前初始化（clam 主題才吃自訂配色）
        init_style(root)

        attach_shell_methods(SmokeTestGUI)
        attach_exec_methods(SmokeTestGUI)
        attach_task_page_methods(SmokeTestGUI)
        attach_workflow_methods(SmokeTestGUI)

        self._build_shell()
        self._build_task_page()
        self._build_handbook_tab()
        self._build_custom_tab()

        self._total_steps = len(STEP_MARKERS)
        self._structured_log = StructuredLogger(
            _StructuredLog(lambda et, v: self._log_queue.put((et, v))),
        )
        self._log_handler = self._structured_log

        self._switch_tab("task")
        self._select_task(TASKS[0]["id"])
        poll_log_queue(self)
        self._root.update_idletasks()

    # ── 任務選取 ─────────────────────────────────────────────────────────

    def _on_task_list_select(self, _event=None) -> None:
        """左欄任務清單的選取事件：換任務前先確認（描述框有使用者輸入時）。"""
        lb = getattr(self, "_task_listbox", None)
        if lb is None:
            return
        sel = lb.curselection()
        if not sel:
            return
        task = TASKS[sel[0]]
        if task["id"] == getattr(self, "_selected_task_id", None):
            return
        if not self._may_replace_description(task):
            # 使用者拒絕換任務：把清單選取還原回原任務
            current = getattr(self, "_selected_task_id", None)
            lb.selection_clear(0, "end")
            for i, t in enumerate(TASKS):
                if t["id"] == current:
                    lb.selection_set(i)
                    break
            return
        self._select_task(task["id"])

    def _select_task(self, task_id: str) -> None:
        task = next(t for t in TASKS if t["id"] == task_id)
        if not self._may_replace_description(task):
            return
        self._selected_task_id = task_id
        lb = getattr(self, "_task_listbox", None)
        if lb is not None:
            for i, t in enumerate(TASKS):
                if t["id"] == task_id:
                    lb.selection_clear(0, "end")
                    lb.selection_set(i)
                    lb.see(i)
                    break
        if hasattr(self, "_task_desc_var"):
            self._task_desc_var.set(task.get("desc", ""))
        if hasattr(self, "_status_var"):
            self._status_var.set("已選擇：%s — 可在右側修改需求後執行" % task["label"])
        # 先重建輸入區（依 needs_image 顯示／隱藏影像欄位），再填範例文字——
        # 順序不能反：_rebuild_input_area 會 destroy 舊 _desc_box 另建新的。
        self._rebuild_input_area()
        self._desc_box.delete("1.0", "end")
        self._desc_box.insert("1.0", task["example_text"])
        self._last_example_text = task["example_text"]
        self._desc_box.focus_set()
        visible = ["project"]
        if task.get("needs_image"):
            visible.append("image")
        visible += ["output", "description"]
        hints = [HELP_TEXTS.get(f, "") for f in visible]
        summary = "；".join(h.split("\n", 1)[0] for h in hints if h)
        if hasattr(self, "_help_var"):
            self._help_var.set(summary)

    def _may_replace_description(self, task: dict) -> bool:
        """切換任務會覆蓋需求描述框；若裡面是使用者自己打的內容，先問過再蓋。"""
        if task["id"] == self._selected_task_id:
            return True
        if not hasattr(self, "_desc_box"):
            return True
        current = self._desc_box.get("1.0", "end").strip()
        if not current or current == getattr(self, "_last_example_text", "").strip():
            return True
        return messagebox.askyesno(
            "要換成另一個任務嗎？",
            "你在「需求描述」裡輸入的內容會被 %s 的範例文字取代，確定要換嗎？"
            % task["label"])

    # ── 執行 ─────────────────────────────────────────────────────────────

    def _on_run_clicked(self) -> None:
        error = validate_inputs(self)
        if error is not None:
            messagebox.showwarning("請先完成設定", error)
            return
        self._is_demo_run = False
        os.environ["LLM_AGENT"] = self._agent_var.get()
        project_path, text, image = build_pre_run_text(self)
        self._start_run(project_path, text, image)

    def _run_demo(self) -> None:
        task = next(t for t in TASKS if t["id"] == "demo")
        if not self._may_replace_description(task):
            return
        self._is_demo_run = True
        self._select_task("demo")
        # demo 的 example_project 是空字串，直接丟給 run_flow 會讓 saveACopy("") 炸掉，
        # 所以這裡臨時指到暫存目錄，讓「示範」真的能跑完一輪。
        project_path = demo_project_path()
        self._project_path_var.set(project_path)
        self._image_var.set(task["example_image"])
        self._data_sources.clear()
        self._refresh_sources()
        if hasattr(self, "_mode_banner_var"):
            self._mode_banner_var.set(
                "離線示範模式 — 不需 ArcGIS、不消耗 API Token；"
                "跑的是測試資料，不會產出真實檔案")
        self._start_run(project_path, task["example_text"], task["example_image"],
                        background_fn=run_demo_background)

    def _start_run(self, project_path: str, text: str | None, image: str | None,
                   background_fn=run_background) -> None:
        reset_progress(self)
        self.exec_clear()
        # 預填 7 個固定步驟（最後一個「完成！」不是節點，是收尾狀態）
        plan = [{"label": lab.replace("⚐ ", "").replace("…", ""), "type": ""}
                for lab in STEP_LABELS[:len(STEP_MARKERS)]]
        self.exec_begin_plan(plan, "自然語言流程")
        self.exec_log("開始執行：%s" % (self._selected_task_id or "自訂需求"), "step")
        self._running = True
        _set_running(self, True)
        self._worker = threading.Thread(
            target=background_fn,
            args=(project_path, text, image, self._log_handler, self._log_queue),
            daemon=True)
        self._worker.start()

    def _clear_all(self) -> None:
        self._project_path_var.set("")
        self._image_var.set("")
        self._output_var.set("")
        self._data_sources.clear()
        # list.clear() 不會通知 Listbox，忘了這行畫面會繼續顯示已移除的檔案。
        self._refresh_sources()
        self._desc_box.delete("1.0", "end")
        self._last_example_text = ""
        self._selected_task_id = None
        lb = getattr(self, "_task_listbox", None)
        if lb is not None:
            lb.selection_clear(0, "end")
        if hasattr(self, "_task_desc_var"):
            self._task_desc_var.set("")
        if hasattr(self, "_help_var"):
            self._help_var.set("")
        self._agent_var.set(LLMAgent.OPENAI_COMPATIBLE.value)
        reset_progress(self)
        self.exec_clear()
        self._status_var.set("已清除 — 請重新選擇任務")

    def _create_diagnostics(self) -> None:
        path = collect_diagnostics(os.path.join(os.getcwd(), "diagnostics"))
        messagebox.showinfo("診斷包已產生", "請將此檔案提供給支援人員：\n%s" % path)
