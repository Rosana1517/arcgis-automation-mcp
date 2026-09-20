# -*- coding: utf-8 -*-
"""新手引導式 ArcGIS 自動化 GUI 主體。被 real_flow_gui.py 導入；不要直接執行。"""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import messagebox

from gui_handlers import (
    _set_running,
    build_pre_run_text,
    demo_project_path,
    poll_log_queue,
    reset_progress,
    run_background,
    validate_inputs,
)
from gui_layout import attach_layout_methods
from gui_widgets import _StructuredLog, refresh_sources_display
from arcgis_automation.gui_presets import HELP_TEXTS, STEP_MARKERS, TASK_FIELDS, TASKS
from arcgis_automation.llm_clients.agent_registry import LLMAgent
from arcgis_automation.structured_logger import StructuredLogger


class SmokeTestGUI:
    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._log_queue = queue.Queue()
        self._worker: threading.Thread | None = None
        self._data_sources: list[str] = []
        self._selected_task_id: str | None = None
        self._running = False
        # 記住最後一次自動帶入的範例文字，用來分辨「使用者沒動過」跟「自己打的」。
        self._last_example_text = ""

        root.title("ArcGIS 自動化助手")
        root.geometry("1020x720")
        root.minsize(900, 600)
        root.configure(bg="#f5efe6")

        self._btn_run = self._btn_demo = self._btn_clear = None
        self._agent_var = tk.StringVar(value=LLMAgent.OPENAI_COMPATIBLE.value)
        self._output_var = tk.StringVar()

        attach_layout_methods(SmokeTestGUI)
        self._init_container()
        self._build_header()
        self._build_task_selector()
        self._build_agent_selector()
        self._build_input_area()
        self._build_log_area()
        # 狀態列與操作列都釘在視窗底部（不隨表單捲動），順序決定上下疊放：
        # 先 pack 的在最底下，所以狀態列要排在操作列之前。
        self._build_status_bar()
        self._init_action_bar()
        self._build_progress()
        self._build_buttons()

        self._total_steps = len(STEP_MARKERS)
        self._structured_log = StructuredLogger(
            _StructuredLog(lambda et, v: self._log_queue.put((et, v))),
        )
        self._log_handler = self._structured_log
        # 首次開啟就顯示完整輸入表單，使用者不必先猜要點哪裡才能開始。
        self._select_task(TASKS[0]["id"])
        poll_log_queue(self)
        # 讓 Canvas 內的卡片先取得正確寬度再進 mainloop。
        # ⚠️ 不要改成 root.geometry(winfo_width()x...)：mainloop 之前 winfo_width()
        # 回傳 1，那樣寫等於把視窗縮成 minsize，實測會變 900x600 而非 1020x720。
        self._root.update_idletasks()

    def _select_task(self, task_id: str) -> None:
        task = next(t for t in TASKS if t["id"] == task_id)
        if not self._may_replace_description(task):
            return
        self._selected_task_id = task_id
        for card in self._cards:
            card.set_selected(card._task["id"] == task_id)
        self._desc_box.delete("1.0", "end")
        self._desc_box.insert("1.0", task["example_text"])
        self._last_example_text = task["example_text"]
        self._desc_box.focus_set()
        if hasattr(self, "_status_var"):
            self._status_var.set(f"已選擇：{task['label']} — 可在下方修改需求後執行")
        fields = TASK_FIELDS.get(task_id, [])
        hints = [HELP_TEXTS.get(f, "") for f in fields]
        self._help_detail = "\n\n".join(hints)
        summary = "；".join(h.split("\n", 1)[0] for h in hints if h)
        self._help_var.set(summary)

    def _may_replace_description(self, task: dict) -> bool:
        """切換任務會覆蓋需求描述框；若裡面是使用者自己打的內容，先問過再蓋。"""
        if task["id"] == self._selected_task_id:
            return True
        current = self._desc_box.get("1.0", "end").strip()
        if not current or current == getattr(self, "_last_example_text", "").strip():
            return True
        return messagebox.askyesno(
            "要換成另一個任務嗎？",
            "你在「需求描述」裡輸入的內容會被 %s 的範例文字取代，確定要換嗎？"
            % task["label"])

    def _show_help(self) -> None:
        if getattr(self, "_help_detail", ""):
            messagebox.showinfo("目前任務的完整提示", self._help_detail)

    def _on_run_clicked(self) -> None:
        error = validate_inputs(self)
        if error is not None:
            messagebox.showwarning("請先完成設定", error)
            return
        os.environ["LLM_AGENT"] = self._agent_var.get()
        project_path, text, image = build_pre_run_text(self)
        self._start_run(project_path, text, image)

    def _run_demo(self) -> None:
        task = next(t for t in TASKS if t["id"] == "demo")
        if not self._may_replace_description(task):
            return
        self._select_task("demo")
        # demo 的 example_project 是空字串，直接丟給 run_flow 會讓 saveACopy("") 炸掉，
        # 所以這裡臨時指到暫存目錄，讓「示範」真的能跑完一輪。
        project_path = demo_project_path()
        self._project_path_var.set(project_path)
        self._image_var.set(task["example_image"])
        self._data_sources.clear()
        refresh_sources_display(self._sources_var, self._data_sources)
        self._start_run(project_path, task["example_text"], task["example_image"])

    def _start_run(self, project_path: str, text: str | None, image: str | None) -> None:
        reset_progress(self)
        self._running = True
        _set_running(self, True)
        self._log_box.configure(state="normal")
        self._log_box.delete("1.0", "end")
        self._log_box.configure(state="disabled")
        self._worker = threading.Thread(
            target=run_background,
            args=(project_path, text, image, self._log_handler, self._log_queue),
            daemon=True)
        self._worker.start()

    def _clear_all(self) -> None:
        self._project_path_var.set("")
        self._image_var.set("")
        self._output_var.set("")
        self._data_sources.clear()
        # list.clear() 不會通知 StringVar，忘了這行畫面會繼續顯示已移除的檔案。
        refresh_sources_display(self._sources_var, self._data_sources)
        self._desc_box.delete("1.0", "end")
        self._last_example_text = ""
        self._selected_task_id = None
        for card in self._cards:
            card.set_selected(False)
        self._help_var.set("")
        self._help_detail = ""
        self._agent_var.set(LLMAgent.OPENAI_COMPATIBLE.value)
        reset_progress(self)
        self._status_var.set("已清除 — 請重新選擇任務")
