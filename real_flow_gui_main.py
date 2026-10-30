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
    run_demo_background,
    validate_inputs,
)
from gui_layout import attach_layout_methods
from gui_theme import BG as _BG, LIGHT as _LIT, SURFACE as _SURFACE
from gui_widgets import _StructuredLog, refresh_sources_display
from arcgis_automation.gui_presets import HELP_TEXTS, STEP_MARKERS, TASK_FIELDS, TASKS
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
        self._ui_ready = False   # __init__ 期間不自動捲動（首屏要先看到任務卡）
        self._is_demo_run = False
        # 記住最後一次自動帶入的範例文字，用來分辨「使用者沒動過」跟「自己打的」。
        self._last_example_text = ""

        root.title("ArcGIS 自動化助手")
        root.geometry("1020x820")
        root.minsize(900, 700)
        root.configure(bg=_BG)

        self._btn_run = self._btn_demo = self._btn_clear = None
        self._agent_var = tk.StringVar(value=LLMAgent.OPENAI_COMPATIBLE.value)
        self._output_var = tk.StringVar()
        self._wf_running = False
        self._current_tab = "task"  # 預設在自然語言 Tab，與 _build_task_selector() 配合

        attach_layout_methods(SmokeTestGUI)
        attach_workflow_methods(SmokeTestGUI)
        self._init_container()
        self._build_header()
        self._build_tab_bar()
        self._build_task_selector()
        self._build_agent_selector()
        self._build_input_area()
        self._build_log_area()
        self._build_handbook_tab()
        self._build_custom_tab()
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
        self._ui_ready = True  # 之後使用者主動選任務／執行時才啟用自動捲動

    def _scroll_to(self, widget) -> None:
        """把捲動區捲到指定元件頂端，讓它進入可視範圍（選完任務露出輸入欄、
        開始執行露出執行狀態 log）。捲動只是輔助，失敗不中斷主流程。"""
        try:
            self._root.update_idletasks()
            total = self._container.winfo_height()
            y = widget.winfo_y()
            if total > 1:
                self._scroll_canvas.yview_moveto(max(0.0, (y - 12) / total))
        except Exception:  # noqa: BLE001
            pass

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
            self._status_var.set(f"已選擇：{task['label']} — 可在右側修改需求後執行")
        # 先重建輸入區（依 needs_image 顯示/隱藏影像欄位），再填範例文字——順序不能反：
        # _rebuild_input_area 會 destroy 舊 _desc_box 另建新的，若先填後重建，範例會被
        # 清掉、描述框變空白（2026-09-28 第二輪走查發現的 bug）。
        self._rebuild_input_area()
        self._desc_box.delete("1.0", "end")
        self._desc_box.insert("1.0", task["example_text"])
        self._last_example_text = task["example_text"]
        self._desc_box.focus_set()
        # 更新需求描述欄位的提示摘要
        visible_fields = ["project"]
        if task.get("needs_image"):
            visible_fields.append("image")
        visible_fields += ["output", "description"]
        hints = [HELP_TEXTS.get(f, "") for f in visible_fields]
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

    def _build_tab_bar(self) -> None:
        """在標題與內容區之間插入工作模式切換列（Neumorphism 圓角 tab）。"""
        from gui_theme import ACCENT as _ACC, MUTED as _MUT, SHADOW_DARK as _S_DK, SHADOW_LIGHT as _S_LT
        from gui_draw import _neu_card as _draw_neu
        tab_bar = tk.Frame(self._root, bg=_BG, height=36)
        tab_bar.pack(fill="x", before=self._scroll_canvas)
        tab_bar.pack_propagate(False)
        tk.Label(tab_bar, text="工作模式：",
                 font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG
                 ).pack(side="left", padx=(16, 4), pady=8)
        self._tab_items = [("task", "自然語言"), ("handbook", "手冊工作流"), ("custom", "新增工作流")]
        self._tab_btns: list[dict] = []
        self._tab_bar = tab_bar
        cv = tk.Canvas(tab_bar, bg=_BG, height=36, highlightthickness=0, bd=0)
        cv.pack(side="left", pady=4)
        self._tab_canvas = cv
        cv.bind("<Button-1>", self._on_tab_click)
        self._redraw_tabs()

    def _redraw_tabs(self) -> None:
        """依 _current_tab 重繪 Canvas 上的 Neumorphism 圓角 tab。"""
        from gui_theme import ACCENT as _ACC, MUTED as _MUT, FG as _FG, SHADOW_DARK as _S_DK, SHADOW_LIGHT as _S_LT
        from gui_draw import _neu_card as _draw_neu
        cv = getattr(self, "_tab_canvas", None)
        if cv is None:
            return
        cv.delete("all")
        self._tab_btns = []
        x = 8
        for name, label in getattr(self, "_tab_items", []):
            w = 26 + 13 * len(label)
            selected = getattr(self, "_current_tab", "task") == name
            # 企業風分頁：選取＝深藍底白字，未選取＝白底灰字
            _draw_neu(cv, x, 6, w, 24, r=3, fill=_ACC if selected else "")
            fg = "#FFFFFF" if selected else _MUT
            cv.create_text(x + w / 2, 18, text=label,
                           font=("Microsoft JhengHei", 9, "bold" if selected else "normal"),
                           fill=fg)
            self._tab_btns.append({"name": name, "label": label,
                                   "_tab": name, "rect": (x, 6, x + w, 30)})
            x += w + 8
        cv.configure(width=x + 8)

    def _on_tab_click(self, event) -> None:
        for b in getattr(self, "_tab_btns", []):
            x1, y1, x2, y2 = b["rect"]
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                self._switch_tab(b["name"])
                break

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
        refresh_sources_display(self._sources_var, self._data_sources)
        # 離線示範：不碰 ArcGIS、不呼叫 LLM、不消耗 API，讓新手先看流程怎麼跑。
        if getattr(self, "_mode_banner", None) is not None:
            self._mode_banner.configure(text="\U0001f6e8️  離線示範模式 — 不需 ArcGIS、不消耗 API Token")
        self._start_run(project_path, task["example_text"], task["example_image"],
                        background_fn=run_demo_background)

    def _start_run(self, project_path: str, text: str | None, image: str | None,
                   background_fn=run_background) -> None:
        reset_progress(self)
        self._running = True
        _set_running(self, True)
        self._log_box.configure(state="normal")
        self._log_box.delete("1.0", "end")
        self._log_box.configure(state="disabled")
        self._worker = threading.Thread(
            target=background_fn,
            args=(project_path, text, image, self._log_handler, self._log_queue),
            daemon=True)
        self._worker.start()
        # 開始執行就捲到執行狀態 log，讓使用者看得到每一步結果（否則 log 被壓在
        # 卡片下方，跑完只看到進度條、不知發生什麼——2026-09-28 走查發現）。
        if getattr(self, "_log_frame", None) is not None:
            self._scroll_to(self._log_frame)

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
        lb = getattr(self, "_task_listbox", None)
        if lb is not None:
            lb.selection_clear(0, "end")
        if hasattr(self, "_task_desc_var"):
            self._task_desc_var.set("")
        self._help_var.set("")
        self._agent_var.set(LLMAgent.OPENAI_COMPATIBLE.value)
        reset_progress(self)
        self._status_var.set("已清除 — 請重新選擇任務")

    def _create_diagnostics(self) -> None:
        path = collect_diagnostics(os.path.join(os.getcwd(), "diagnostics"))
        messagebox.showinfo("診斷包已產生", "請將此檔案提供給支援人員：\n%s" % path)
