# -*- coding: utf-8 -*-
"""版面佈局詳細方法：被 real_flow_gui_main.py 導入並挂到 SmokeTestGUI 實例上。"""
from __future__ import annotations

import tkinter as tk
from tkinter import scrolledtext
from typing import Dict, Optional

from gui_widgets import (
    _TaskCard,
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
    LIGHT as _LIT, MUTED as _MUT, MOSS as _MOSS, RUST as _RUST,
    RECESS as _RECESS, LED_ON as _LED,
    SHADOW_DARK as _S_DK, SHADOW_LIGHT as _S_LT,
    SURFACE as _SURFACE,
    FONT_CJK as _F_CJK, FONT_MONO as _F_MONO,
)


def _build_agent_selector(self) -> None:  # noqa: D401
    f = tk.Frame(self._container, bg=_BG)
    f.pack(fill="x", padx=16, pady=(10, 4))
    self._agent_frame = f  # 供 _switch_tab 控制顯示：AI 人格只在自然語言分頁出現
    tk.Label(f, text="02  選擇 AI 人格",
             font=(_F_CJK, 11, "bold"), fg=_ACC, bg=_BG, anchor="w").pack(anchor="w")
    tk.Label(f, text="不同人格有不同的專業領域與檢查紀律，可依據任務需求切換。",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG, anchor="w").pack(
        anchor="w", pady=(2, 0))
    sel = tk.Frame(f, bg=_BG)
    sel.pack(fill="x", pady=(6, 0))
    options: list[tuple[str, str]] = [
        (LLMAgent.OPENAI_COMPATIBLE.value,
         "\u263e  標準助手（預設）\u2014 通用需求分析"),
        (LLMAgent.GIS_ANALYST.value,
         "\u2630  GIS Analyst \u2014 CRS 一致性、ColorBrewer 配色、步驟依賴檢查"),
    ]
    for value, label in options:
        rb = tk.Radiobutton(sel, text=label, variable=self._agent_var,
                            value=value,
                            font=("Microsoft JhengHei", 9), fg=_FG, bg=_BG,
                            activebackground=_BG, activeforeground=_ACC,
                            selectcolor=_LIT, anchor="w", cursor="hand2")
        rb.pack(side="top", anchor="w", padx=(8, 0), pady=2)


def _build_task_selector(self) -> None:  # noqa: D401
    if getattr(self, "_task_frame", None) is not None:
        self._task_frame.pack_forget()
    f = tk.Frame(self._container, bg=_BG)
    f.pack(fill="x", padx=16, pady=(12, 4))
    self._task_frame = f
    tk.Label(f, text="01  選擇工作模式",
             font=(_F_CJK, 11, "bold"), fg=_ACC, bg=_BG, anchor="w").pack(anchor="w")
    tk.Label(f, text="從最接近的任務開始，之後仍可在需求描述中補充細節。",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG, anchor="w").pack(
        anchor="w", pady=(2, 0))

    self._mode_banner = tk.Label(f, text="", font=("Microsoft JhengHei", 9),
                                 fg="#e6a817", bg=_BG, anchor="w")
    self._mode_banner.pack(anchor="w", pady=(6, 0))

    cards = tk.Frame(f, bg=_BG)
    cards.pack(fill="x", pady=8)
    self._cards = []  # type: ignore[misc]
    columns = 3
    for column in range(columns):
        cards.grid_columnconfigure(column, weight=1, uniform="task_card")
    for i, task in enumerate(TASKS):
        card = _TaskCard(cards, task, self._select_task)
        card.grid(row=i // columns, column=i % columns,
                  sticky="nsew", padx=4, pady=2)
        self._cards.append(card)


def _build_input_area(self, selected_task: Optional[Dict] = None) -> None:  # noqa: D401
    from arcgis_automation.gui_presets import HELP_TEXTS
    outer = tk.Frame(self._container, bg=_BG)
    # 輸入區必須排在「04 執行狀態」log 之前——_rebuild_input_area 每次 destroy+重建
    # 會把新 frame pack 到最後（log 之後），造成 04 log 顯示在 03 輸入上方（順序顛倒，
    # 2026-09-28 走查發現）。log 已建且已 pack 時，明確插到它前面。
    log_frame = getattr(self, "_log_frame", None)
    if log_frame is not None and log_frame.winfo_manager() == "pack":
        outer.pack(fill="x", padx=16, pady=(6, 0), before=log_frame)
    else:
        outer.pack(fill="x", padx=16, pady=(6, 0))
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
        # 整個輸入區已由 _rebuild_input_area 整塊 destroy 重建，這裡不需（也不能）
        # 再對個別欄位呼叫 destroy——舊寫法會對 None（build_field_row 回傳的 hint_label）
        # 呼叫 .destroy() 而拋 AttributeError，導致切換任務時整條重建中斷、畫面看似
        # 「點擊無回應」（2026-09-28 抓到）。只需重設影像變數即可。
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

    tk.Canvas(outer, height=1, bg=_S_DK,
              highlightthickness=0, bd=0).pack(fill="x", pady=(10, 6))

    tk.Label(outer, text="03  告訴 AI 你想完成什麼",
             font=(_F_CJK, 11, "bold"), fg=_ACC, bg=_BG,
             anchor="w").pack(fill="x", pady=(0, 2))
    tk.Label(outer, text="使用白話描述即可；你也可以直接修改下方自動帶入的範例。",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG,
             anchor="w").pack(fill="x", pady=(0, 5))

    # Neumorphism 內凹文字區
    desc_outer = tk.Frame(outer, bg=_BG)
    desc_outer.pack(fill="x", pady=(0, 4))
    self._desc_box = scrolledtext.ScrolledText(
        desc_outer, height=5, font=("Microsoft JhengHei", 10), wrap="word",
        bg=_SURFACE, fg=_FG, relief="flat", bd=0,
        highlightthickness=0, padx=8, pady=7)
    self._desc_box.pack(fill="x")

    self._help_var = tk.StringVar()
    # 需求描述的提示欄：放在 desc_box 下方、表單結尾。
    # 2026-09-21 修正：這列「需求描述」原本放在表單最底、緊接在 desc_box 之後，
    # 上方卻已有一行「02 告訴 AI 你想完成什麼」+ 副標 + desc_box 當需求輸入區，
    # 形成兩處重複、排版錯亂（見截圖「圖片處介面排版混亂」）。
    # 現只保留 desc_box 上方的提示行；下方不再另建一行。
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
                                   highlightbackground=_S_DK)
    self._progress_bar.pack(side="left", padx=(12, 0), pady=3)
    self._progress_fill = self._progress_bar.create_rectangle(
        2, 2, 2, 14, fill=_P_FILL, outline="")
    self._step_counter = tk.Label(pf, text="", font=(_F_MONO, 9),
                                  fg=_MUT, bg=_BG)
    self._step_counter.pack(side="left", padx=(10, 0), pady=3)


def _build_buttons(self) -> None:  # noqa: D401
    bf = tk.Frame(self._action_bar, bg=_BG)
    bf.pack(fill="x", padx=16, pady=(8, 10))
    # \u4e3b\u8981\u52d5\u4f5c\uff1d\u5b89\u5168\u6a58\u7269\u7406\u9375\uff1a\u6309\u4e0b\u6642\u8b8a\u6df1\u6a58\uff08activebackground\uff09\u6a21\u64ec\u58d3\u5165\u56de\u994b
    self._btn_run = tk.Button(bf, text="\u25b8  \u958b\u59cb\u57f7\u884c",
                              command=self._on_run_clicked,
                              font=(_F_CJK, 13, "bold"),
                              bg=_ACC, fg="#ffffff", relief="flat",
                              padx=26, pady=8, cursor="hand2", bd=0,
                              highlightthickness=1, highlightbackground=_ACC_DK,
                              activebackground=_ACC_DK,
                              activeforeground="#ffffff")
    self._btn_run.pack(side="left")
    # \u6b21\u8981\u52d5\u4f5c\uff1d\u6a5f\u6bbc\u7070\u6309\u9375
    self._btn_demo = tk.Button(bf, text="\u2693  \u5148\u8dd1\u7bc4\u4f8b",
                               command=self._run_demo,
                               font=(_F_CJK, 10, "bold"),
                               bg=_LIT, fg=_MUT, relief="flat",
                               padx=18, pady=8, cursor="hand2", bd=0,
                               highlightthickness=1, highlightbackground=_S_DK,
                               activebackground=_RECESS,
                               activeforeground=_ACC)
    self._btn_demo.pack(side="left", padx=(10, 0))
    tk.Button(bf, text="診斷包", command=self._create_diagnostics,
              font=(_F_CJK, 9, "bold"), fg=_MUT, bg=_LIT, relief="flat",
              cursor="hand2", activebackground=_RECESS, bd=0).pack(side="left", padx=(10, 0))
    self._btn_clear = tk.Button(bf, text="\u6e05\u9664",
                                command=self._clear_all,
                                font=(_F_CJK, 9, "bold"),
                                fg=_RUST, bg=_BG, relief="flat",
                                cursor="hand2", activebackground=_BG,
                                activeforeground=_ACC_DK,
                                highlightthickness=0, bd=0)
    self._btn_clear.pack(side="right")


def _build_log_area(self) -> None:  # noqa: D401
    tf = tk.Frame(self._container, bg=_BG)
    tf.pack(fill="x", padx=16, pady=(8, 0))
    self._log_frame = tf  # 供 _switch_tab 控制顯示與排序（執行狀態排在各分頁內容之後）
    tk.Label(tf, text="04  執行狀態",
             font=(_F_CJK, 11, "bold"), fg=_ACC, bg=_BG,
             anchor="w").pack(fill="x")
    tk.Label(tf, text="這裡會顯示每一步執行的進度和結果訊息。",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG,
             anchor="w").pack(fill="x", pady=(2, 4))
    # 淺色內凹 Log 面板（與整體淺色調一致，柔和清楚）
    log_outer = tk.Frame(tf, bg=_RECESS, highlightthickness=1,
                         highlightbackground=_S_DK)
    log_outer.pack(fill="both", expand=True)
    self._log_box = scrolledtext.ScrolledText(
        log_outer, height=10, font=(_F_CJK, 9), wrap="word",
        state="disabled", bg=_RECESS, fg=_FG,
        relief="flat", bd=0, highlightthickness=0,
        padx=12, pady=10, insertbackground=_ACC)
    self._log_box.pack(fill="both", expand=True, padx=3, pady=3)
    # 柔和語意色：成功綠、錯誤暖褐、步驟藍灰（皆低彩度不刺眼）
    for tag, color in {
        "success": "#6E7A5C",
        "error": "#9C6B58",
        "step": "#6E7B84",
    }.items():
        self._log_box.tag_configure(tag, foreground=color)


def _build_status_bar(self) -> None:  # noqa: D401
    # 深色技術狀態條：綠色運作燈 + 淺灰狀態文字（工業儀器底條）
    sf = tk.Frame(self._root, bg=_DARK, height=32)
    sf.pack(fill="x", side="bottom")
    sf.pack_propagate(False)
    led = tk.Canvas(sf, width=10, height=10, bg=_DARK,
                    highlightthickness=0, bd=0)
    led.create_oval(1, 1, 9, 9, fill=_LED, outline="")
    led.pack(side="left", padx=(16, 6), pady=11)
    self._status_var = tk.StringVar(value="就緒 — 請選擇任務開始")
    tk.Label(sf, textvariable=self._status_var,
             font=(_F_CJK, 9), fg="#E0E5EC",
             bg=_DARK, anchor="w").pack(side="left", pady=7)
    tk.Label(sf, text="v1.0",
             font=(_F_CJK, 8), fg="#C4C1B2",
             bg=_DARK, anchor="e").pack(side="right", padx=16, pady=7)
