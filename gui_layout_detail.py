# -*- coding: utf-8 -*-
"""版面佈局詳細方法：被 real_flow_gui_main.py 導入並挂到 SmokeTestGUI 實例上。

2026-10-30 企業風改版：自然語言分頁改為**左右雙欄（主從式）版面**——
左欄＝任務清單（Listbox，取代 17 張大卡片）＋AI 人格；右欄＝輸入表單。
執行狀態 log 維持全寬排在雙欄之下（手冊分頁共用）。骨架只建一次，
切分頁只 pack/unpack（_task_tab_frame），不重建。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import scrolledtext
from typing import Dict, Optional

from gui_widgets import (
    browse_image,
    browse_output_dir,
    browse_project,
    build_field_row,
    build_sources_area,
    on_project_path_changed,
    refresh_sources_display,
)
from arcgis_automation.gui_presets import TASKS
from arcgis_automation.llm_clients.agent_registry import LLMAgent

from gui_theme import (  # noqa: E402
    ACCENT as _ACC, ACCENT_DARK as _ACC_DK, BG as _BG, DARK as _DARK, FG as _FG,
    LIGHT as _LIT, MUTED as _MUT, RUST as _RUST, RULE as _RULE,
    RECESS as _RECESS, LED_ON as _LED, BORDER as _BORDER,
    SURFACE as _SURFACE,
    FONT_CJK as _F_CJK, FONT_MONO as _F_MONO,
)


def _build_task_selector(self) -> None:  # noqa: D401
    """自然語言分頁骨架：左欄（任務清單）＋右欄（表單容器）。只建一次。"""
    if getattr(self, "_task_tab_frame", None) is not None:
        return  # 切分頁不重建骨架，避免把右欄內容孤兒化
    outer = tk.Frame(self._container, bg=_BG)
    outer.pack(fill="both", expand=True, padx=16, pady=(8, 0))
    self._task_tab_frame = outer

    # ── 左欄：任務清單（企業式 compact list）──────────────────────────
    sidebar = tk.Frame(outer, bg=_SURFACE, width=250,
                       highlightthickness=1, highlightbackground=_BORDER)
    sidebar.pack(side="left", fill="y", padx=(0, 12))
    sidebar.pack_propagate(False)
    self._task_frame = sidebar  # 供 _build_agent_selector 接續（AI 人格）
    tk.Label(sidebar, text="任務類型", font=(_F_CJK, 10, "bold"),
             fg=_FG, bg=_SURFACE, anchor="w").pack(fill="x", padx=10, pady=(8, 2))
    self._task_listbox = tk.Listbox(
        sidebar, selectmode="single", exportselection=False,
        font=(_F_CJK, 10), bg=_SURFACE, fg=_FG,
        selectbackground=_ACC, selectforeground="#FFFFFF",
        relief="flat", bd=0, highlightthickness=0,
        activestyle="none", height=len(TASKS))
    for t in TASKS:
        self._task_listbox.insert("end", t["label"])
    self._task_listbox.pack(fill="x", padx=6, pady=(0, 4))
    self._task_listbox.bind("<<ListboxSelect>>", self._on_task_list_select)
    # 選取任務的說明文字（單行裁切由 Listbox 上方空間決定，這裡允許換行）
    self._task_desc_var = tk.StringVar(value="")
    tk.Label(sidebar, textvariable=self._task_desc_var, font=(_F_CJK, 8),
             fg=_MUT, bg=_SURFACE, anchor="w", wraplength=222,
             justify="left").pack(fill="x", padx=10, pady=(0, 6))
    tk.Frame(sidebar, bg=_RULE, height=1, highlightthickness=0,
             bd=0).pack(fill="x", padx=8)

    # ── 右欄：輸入表單容器（內容由 _build_input_area 填入）───────────
    right = tk.Frame(outer, bg=_BG)
    right.pack(side="left", fill="both", expand=True)
    self._task_right_pane = right


def _build_agent_selector(self) -> None:  # noqa: D401
    """AI 人格選擇：排在左欄任務清單下方。"""
    f = tk.Frame(self._task_frame, bg=_SURFACE)
    f.pack(fill="x", padx=10, pady=(4, 8))
    self._agent_frame = f
    tk.Label(f, text="AI 人格", font=(_F_CJK, 10, "bold"),
             fg=_FG, bg=_SURFACE, anchor="w").pack(anchor="w")
    sel = tk.Frame(f, bg=_SURFACE)
    sel.pack(fill="x", pady=(4, 0))
    options: list[tuple[str, str]] = [
        (LLMAgent.OPENAI_COMPATIBLE.value,
         "標準助手（預設）— 通用需求分析"),
        (LLMAgent.GIS_ANALYST.value,
         "GIS Analyst — CRS 一致性、配色、步驟依賴檢查"),
    ]
    for value, label in options:
        rb = tk.Radiobutton(sel, text=label, variable=self._agent_var,
                            value=value,
                            font=(_F_CJK, 9), fg=_FG, bg=_SURFACE,
                            activebackground=_SURFACE, activeforeground=_ACC,
                            selectcolor=_LIT, anchor="w", cursor="hand2",
                            justify="left", wraplength=210)
        rb.pack(side="top", anchor="w", pady=2)


def _build_input_area(self, selected_task: Optional[Dict] = None) -> None:  # noqa: D401
    from arcgis_automation.gui_presets import HELP_TEXTS
    outer = tk.Frame(self._task_right_pane, bg=_BG)
    outer.pack(fill="both", expand=True)
    self._input_area_frame = outer

    self._project_path_var = tk.StringVar()
    self._project_hint_var = tk.StringVar(value="")
    self._project_path_var.trace_add("write",
        lambda *_: on_project_path_changed(self._project_path_var,
                                           self._project_hint_var))
    build_field_row(outer, "專案地圖檔案",
                    self._project_path_var,
                    lambda pw: browse_project(self._project_path_var, pw),
                    self._project_hint_var,
                    parent_window=self._root,
                    help_text=HELP_TEXTS.get("project", ""))

    needs_image = selected_task is not None and selected_task.get("needs_image", False)
    if needs_image:
        self._image_var = tk.StringVar()
        self._image_frame, self._image_help_frame = build_field_row(
            outer, "參考圖面影像（可選）",
            self._image_var,
            lambda pw: browse_image(self._image_var, pw), None,
            parent_window=self._root,
            help_text=HELP_TEXTS.get("image", ""))
    else:
        # 整個輸入區由 _rebuild_input_area 整塊 destroy 重建，這裡不需（也不能）
        # 再對個別欄位呼叫 destroy——舊寫法會對 None 呼叫 .destroy() 而拋
        # AttributeError（2026-09-28 抓到）。只需重設影像變數即可。
        self._image_var = tk.StringVar()

    def _src_refresh() -> None:
        refresh_sources_display(self._sources_var, self._data_sources)
    self._sources_var = build_sources_area(outer,
                                           self._data_sources, _src_refresh,
                                           parent_window=self._root)

    self._output_var = tk.StringVar()
    build_field_row(outer, "輸出資料夾（可選）",
                    self._output_var,
                    lambda pw: browse_output_dir(self._output_var, pw), None,
                    parent_window=self._root,
                    help_text=HELP_TEXTS.get("output", ""))

    tk.Label(outer, text="需求描述",
             font=(_F_CJK, 10, "bold"), fg=_FG, bg=_BG,
             anchor="w").pack(fill="x", pady=(12, 2))

    # 需求描述文字區（白底＋1px 邊框，與路徑輸入框同款）
    desc_outer = tk.Frame(outer, bg=_BG)
    desc_outer.pack(fill="x", pady=(0, 4))
    self._desc_box = scrolledtext.ScrolledText(
        desc_outer, height=5, font=("Microsoft JhengHei", 10), wrap="word",
        bg=_SURFACE, fg=_FG, relief="flat", bd=0,
        highlightthickness=1, highlightbackground=_RULE,
        padx=8, pady=7)
    self._desc_box.pack(fill="x")

    self._help_var = tk.StringVar()
    # 需求描述的提示欄：放在 desc_box 下方、表單結尾（2026-09-21 修正）。
    build_field_row(outer, "", tk.StringVar(), None, self._help_var,
                    parent_window=self._root,
                    help_text=HELP_TEXTS.get("description", ""))


def _rebuild_input_area(self) -> None:  # noqa: D401
    """依目前選取任務重新構築輸入區（例如影像欄位的顯示/隱藏）。"""
    if not hasattr(self, "_input_area_frame"):
        return
    self._input_area_frame.destroy()
    selected_task = next(
        (t for t in TASKS if t["id"] == getattr(self, "_selected_task_id", None)),
        None)
    self._build_input_area(selected_task)


def _build_progress(self) -> None:  # noqa: D401
    from gui_theme import PROGRESS_BG as _P_BG, PROGRESS_FILL as _P_FILL
    pf = tk.Frame(self._action_bar, bg=_BG)
    pf.pack(fill="x", padx=16, pady=(8, 0))
    self._step_label = tk.Label(pf, text="\u8acb\u5148\u9078\u64c7\u4efb\u52d9",
                                font=("Microsoft JhengHei", 10), fg=_MUT,
                                bg=_BG, anchor="w")
    self._step_label.pack(side="left")
    self._progress_bar = tk.Canvas(pf, width=300, height=16,
                                   bg=_P_BG, highlightthickness=1,
                                   highlightbackground=_RULE)
    self._progress_bar.pack(side="left", padx=(12, 0), pady=3)
    self._progress_fill = self._progress_bar.create_rectangle(
        2, 2, 2, 14, fill=_P_FILL, outline="")
    self._step_counter = tk.Label(pf, text="", font=(_F_MONO, 9),
                                  fg=_MUT, bg=_BG)
    self._step_counter.pack(side="left", padx=(10, 0), pady=3)


def _build_buttons(self) -> None:  # noqa: D401
    bf = tk.Frame(self._action_bar, bg=_BG)
    bf.pack(fill="x", padx=16, pady=(8, 10))
    # 主要動作＝企業深藍實心鍵
    self._btn_run = tk.Button(bf, text="\u25b8  \u958b\u59cb\u57f7\u884c",
                              command=self._on_run_clicked,
                              font=(_F_CJK, 12, "bold"),
                              bg=_ACC, fg="#ffffff", relief="flat",
                              padx=24, pady=7, cursor="hand2", bd=0,
                              highlightthickness=1, highlightbackground=_ACC_DK,
                              activebackground=_ACC_DK,
                              activeforeground="#ffffff")
    self._btn_run.pack(side="left")
    # 次要動作＝淺灰鍵
    self._btn_demo = tk.Button(bf, text="\u5148\u8dd1\u7bc4\u4f8b",
                               command=self._run_demo,
                               font=(_F_CJK, 10),
                               bg=_LIT, fg=_FG, relief="flat",
                               padx=16, pady=7, cursor="hand2", bd=0,
                               highlightthickness=1, highlightbackground=_RULE,
                               activebackground=_RECESS,
                               activeforeground=_ACC_DK)
    self._btn_demo.pack(side="left", padx=(10, 0))
    tk.Button(bf, text="診斷包", command=self._create_diagnostics,
              font=(_F_CJK, 9), fg=_MUT, bg=_LIT, relief="flat",
              cursor="hand2", activebackground=_RECESS, bd=0).pack(side="left", padx=(10, 0))
    self._btn_clear = tk.Button(bf, text="\u6e05\u9664",
                                command=self._clear_all,
                                font=(_F_CJK, 9),
                                fg=_RUST, bg=_BG, relief="flat",
                                cursor="hand2", activebackground=_BG,
                                activeforeground=_ACC_DK,
                                highlightthickness=0, bd=0)
    self._btn_clear.pack(side="right")


def _build_log_area(self) -> None:  # noqa: D401
    tf = tk.Frame(self._container, bg=_BG)
    tf.pack(fill="x", padx=16, pady=(8, 0))
    self._log_frame = tf  # 供 _switch_tab 控制顯示（task 與 handbook 分頁共用）
    tk.Label(tf, text="執行狀態",
             font=(_F_CJK, 10, "bold"), fg=_FG, bg=_BG,
             anchor="w").pack(fill="x", pady=(2, 0))
    log_outer = tk.Frame(tf, bg=_SURFACE, highlightthickness=1,
                         highlightbackground=_RULE)
    log_outer.pack(fill="both", expand=True)
    self._log_box = scrolledtext.ScrolledText(
        log_outer, height=10, font=(_F_CJK, 9), wrap="word",
        state="disabled", bg=_SURFACE, fg=_FG,
        relief="flat", bd=0, highlightthickness=0,
        padx=12, pady=10, insertbackground=_ACC)
    self._log_box.pack(fill="both", expand=True, padx=3, pady=3)
    # 語意色：成功沉穩綠、錯誤磚紅、步驟藍灰（低彩度企業色）
    for tag, color in {
        "success": "#2F7D4E",
        "error": "#A03D2E",
        "step": "#4A6580",
    }.items():
        self._log_box.tag_configure(tag, foreground=color)


def _build_status_bar(self) -> None:  # noqa: D401
    sf = tk.Frame(self._root, bg=_DARK, height=32)
    sf.pack(fill="x", side="bottom")
    sf.pack_propagate(False)
    led = tk.Canvas(sf, width=10, height=10, bg=_DARK,
                    highlightthickness=0, bd=0)
    led.create_oval(1, 1, 9, 9, fill=_LED, outline="")
    led.pack(side="left", padx=(16, 6), pady=11)
    self._status_var = tk.StringVar(value="就緒 — 請選擇任務開始")
    tk.Label(sf, textvariable=self._status_var,
             font=(_F_CJK, 9), fg="#E8ECF1",
             bg=_DARK, anchor="w").pack(side="left", pady=7)
    tk.Label(sf, text="v1.0",
             font=(_F_CJK, 8), fg="#A8B2BD",
             bg=_DARK, anchor="e").pack(side="right", padx=16, pady=7)
