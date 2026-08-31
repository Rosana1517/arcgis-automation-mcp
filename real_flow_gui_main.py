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
    poll_log_queue,
    run_background,
    validate_inputs,
)
from gui_layout import attach_layout_methods
from gui_widgets import _StructuredLog, refresh_sources_display
from arcgis_automation.gui_presets import HELP_TEXTS, STEP_MARKERS, TASK_FIELDS, TASKS
from arcgis_automation.llm_clients.agent_registry import LLMAgent


class SmokeTestGUI:
    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._log_queue = queue.Queue()
        self._worker: threading.Thread | None = None
        self._data_sources: list[str] = []
        self._selected_task_id: str | None = None
        self._running = False

        root.title("ArcGIS 自動化助手")
        root.geometry("980x820")
        root.minsize(820, 680)
        root.configure(bg="#f5efe6")

        self._btn_run = self._btn_demo = self._btn_clear = None
        self._agent_var = tk.StringVar(value=LLMAgent.OPENAI_COMPATIBLE.value)

        attach_layout_methods(SmokeTestGUI)
        self._build_header()
        self._build_task_selector()
        self._build_agent_selector()
        self._build_buttons()
        self._build_input_area()
        self._build_progress()
        self._build_log_area()
        self._build_status_bar()

        self._total_steps = len(STEP_MARKERS)
        self._log_handler = _StructuredLog(lambda et, v: self._log_queue.put((et, v)))
        # 首次開啟就顯示完整輸入表單，使用者不必先猜要點哪裡才能開始。
        self._select_task(TASKS[0]["id"])
        poll_log_queue(self)

    def _select_task(self, task_id: str) -> None:
        self._selected_task_id = task_id
        for card in self._cards:
            card.set_selected(card._task["id"] == task_id)
        task = next(t for t in TASKS if t["id"] == task_id)
        self._desc_var.set(task["example_text"])
        self._project_var.set(task.get("example_project", ""))
        self._image_var.set(task.get("example_image", ""))
        self._desc_box.delete("1.0", "end")
        self._desc_box.insert("1.0", task["example_text"])
        self._desc_box.focus_set()
        if hasattr(self, "_status_var"):
            self._status_var.set(f"已選擇：{task['label']} — 可在下方修改需求後執行")
        if task.get("example_sources"):
            self._data_sources[:] = task["example_sources"]
            refresh_sources_display(self._sources_var, self._data_sources)
        for frm in (self._project_frame, self._image_frame, self._sources_frame):
            frm.pack_forget()
        for fid in TASK_FIELDS.get(task_id, []):
            frame = getattr(self, f"_{fid}_frame", None)
            if frame is not None:
                # 沿用 _build_input_area 中設定的 fill="y" + expand=True
                frame.pack(fill="both", expand=True, side="left")
        fields = TASK_FIELDS.get(task_id, [])
        hints = [HELP_TEXTS.get(f, "") for f in fields]
        self._help_var.set("\n\n" + "\n".join(hints) if hints else "")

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
        self._select_task("demo")
        self._desc_box.delete("1.0", "end")
        self._desc_box.insert("1.0", task["example_text"])
        self._project_path_var.set(task["example_project"])
        self._image_var.set(task["example_image"])
        self._data_sources.clear()
        self._start_run(task["example_project"], task["example_text"], task["example_image"])

    def _start_run(self, project_path: str, text: str | None, image: str | None) -> None:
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
        self._data_sources.clear()
        self._desc_box.delete("1.0", "end")
        self._selected_task_id = None
        for card in self._cards:
            card.set_selected(False)
        for frm in (self._project_frame, self._image_frame, self._sources_frame):
            frm.pack_forget()
        self._help_var.set("")
        self._agent_var.set(LLMAgent.OPENAI_COMPATIBLE.value)
        self._status_var.set("已清除 — 請重新選擇任務")
