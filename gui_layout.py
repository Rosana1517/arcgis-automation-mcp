# -*- coding: utf-8 -*-
"""版面佈局方法：被 real_flow_gui_main.py 導入並挂到 SmokeTestGUI 實例上。"""
from __future__ import annotations

import tkinter as tk
from tkinter import scrolledtext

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

from gui_theme import (  # noqa: E402 -- 色票常數，見 gui_theme.py
    ACCENT as _ACC, BG as _BG, BORDER as _BDR, DARK as _DARK, FG as _FG,
    LIGHT as _LIT, MUTED as _MUT, RUST as _RUST, SURFACE as _SURFACE,
)


def attach_layout_methods(cls) -> None:
    cls._build_header         = _build_header
    cls._build_agent_selector = _build_agent_selector
    cls._build_task_selector  = _build_task_selector
    cls._build_input_area     = _build_input_area
    cls._build_progress       = _build_progress
    cls._build_buttons        = _build_buttons
    cls._build_log_area       = _build_log_area
    cls._build_status_bar     = _build_status_bar
    cls._init_container       = _init_container
    cls._init_action_bar      = _init_action_bar


def _init_container(self) -> None:  # noqa: D401
    self._scroll_canvas = tk.Canvas(self._root, bg=_BG, highlightthickness=0)
    self._scroll_vsb = tk.Scrollbar(self._root, orient="vertical",
                                    command=self._scroll_canvas.yview)
    self._scroll_canvas.configure(yscrollcommand=self._scroll_vsb.set)
    self._scroll_vsb.pack(side="right", fill="y")
    self._scroll_canvas.pack(fill="both", expand=True)
    self._container = tk.Frame(self._scroll_canvas, bg=_BG)
    self._canvas_frame_id = self._scroll_canvas.create_window(
        (0, 0), window=self._container, anchor="nw")

    def _on_frame_configure(event):  # noqa: D401
        self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all"))
    self._container.bind("<Configure>", _on_frame_configure)

    def _on_canvas_configure(event):  # noqa: D401
        self._scroll_canvas.itemconfigure(
            self._canvas_frame_id, width=event.width)
    self._scroll_canvas.bind("<Configure>", _on_canvas_configure)

    def _on_mousewheel(event):  # noqa: D401
        # 游標在文字框上時交給它自己的 class binding 捲動，否則外層畫布會搶走，
        # 執行紀錄與需求描述這兩個框的內容就永遠滑不動。
        if isinstance(event.widget, (tk.Text, tk.Listbox)):
            return
        delta = event.delta
        if delta:  # Windows / macOS
            self._scroll_canvas.yview_scroll(int(-1 * delta / 120), "units")
        else:  # X11 送的是 Button-4/5，沒有 delta
            self._scroll_canvas.yview_scroll(-1 if event.num == 4 else 1, "units")
    self._scroll_canvas.bind_all("<MouseWheel>", _on_mousewheel)
    self._scroll_canvas.bind_all("<Button-4>", _on_mousewheel)
    self._scroll_canvas.bind_all("<Button-5>", _on_mousewheel)


def _build_header(self) -> None:  # noqa: D401
    header = tk.Frame(self._root, bg=_DARK, height=56)
    header.pack(fill="x", before=self._scroll_canvas)
    header.pack_propagate(False)
    tk.Label(header, text="\u2693  ARC / AUTOMATION",
             font=("Courier New", 9), fg="#c9b99a", bg=_DARK).pack(
        side="left", padx=(20, 6), pady=(16, 0))
    tk.Label(header, text="ArcGIS 自動化助手",
             font=("Georgia", 16, "bold"), fg="#ffffff", bg=_DARK).pack(
        side="left", pady=10)
    tk.Label(header, text="把想法交給 AI，專注在最後的地圖成果",
             font=("Microsoft JhengHei", 9), fg="#c9b99a", bg=_DARK).pack(
        side="right", padx=20, pady=16)
    tk.Canvas(self._root, width=980, height=2, bg=_ACC,
              highlightthickness=0, bd=0).pack(fill="x", before=self._scroll_canvas)


def _build_agent_selector(self) -> None:  # noqa: D401
    f = tk.Frame(self._container, bg=_BG)
    f.pack(fill="x", padx=16, pady=(10, 4))
    tk.Label(f, text="01b  選擇 AI 人格",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG, anchor="w").pack(anchor="w")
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
    f = tk.Frame(self._container, bg=_BG)
    f.pack(fill="x", padx=16, pady=(12, 4))
    tk.Label(f, text="01  選擇工作模式",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG, anchor="w").pack(anchor="w")
    tk.Label(f, text="從最接近的任務開始，之後仍可在需求描述中補充細節。",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG, anchor="w").pack(
        anchor="w", pady=(2, 0))

    cards = tk.Frame(f, bg=_BG)
    cards.pack(fill="x", pady=8)
    self._cards = []  # type: ignore[misc]
    # 14 張卡片：5 欄剛好 3 列，比 4 欄的 4 列少掉約一整列的高度，
    # 讓下方的表單在初始畫面就露出來。
    columns = 5
    for column in range(columns):
        cards.grid_columnconfigure(column, weight=1, uniform="task_card")
    for i, task in enumerate(TASKS):
        card = _TaskCard(cards, task, self._select_task)
        card.grid(row=i // columns, column=i % columns,
                  sticky="nsew", padx=4, pady=2)
        self._cards.append(card)


def _build_input_area(self) -> None:  # noqa: D401
    # 所有表單內容位於主捲動容器內，視窗較小時由外層統一捲動。
    outer = tk.Frame(self._container, bg=_BG)
    outer.pack(fill="x", padx=16, pady=(6, 0))

    self._project_path_var = tk.StringVar()
    self._project_hint_var = tk.StringVar(value="")
    self._project_path_var.trace_add("write",
        lambda *_: on_project_path_changed(self._project_path_var,
                                           self._project_hint_var))
    # parent_window 一定要傳 self._root：filedialog 的 parent=None 在 Windows 上
    # 不會綁定到主視窗，對話框可能跳到主視窗後面看不見。
    build_field_row(outer, "專案地圖檔案",
                    self._project_path_var,
                    lambda pw: browse_project(self._project_path_var, pw),
                    self._project_hint_var, parent_window=self._root)

    self._image_var = tk.StringVar()
    build_field_row(outer, "參考圖面影像（可選）",
                    self._image_var,
                    lambda pw: browse_image(self._image_var, pw), None,
                    parent_window=self._root)

    def _src_refresh() -> None:
        refresh_sources_display(self._sources_var, self._data_sources)
    self._sources_var = build_sources_area(outer,
                                           self._data_sources, _src_refresh,
                                           parent_window=self._root)

    self._output_var = tk.StringVar()
    build_field_row(outer, "輸出資料夾（可選）",
                    self._output_var,
                    lambda pw: browse_output_dir(self._output_var, pw), None,
                    parent_window=self._root)

    tk.Canvas(outer, height=1, bg=_BDR,
              highlightthickness=0, bd=0).pack(fill="x", pady=(10, 6))

    tk.Label(outer, text="02  告訴 AI 你想完成什麼",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG,
             anchor="w").pack(fill="x", pady=(0, 2))
    tk.Label(outer, text="使用白話描述即可；你也可以直接修改下方自動帶入的範例。",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG,
             anchor="w").pack(fill="x", pady=(0, 5))

    self._desc_box = scrolledtext.ScrolledText(
        outer, height=5, font=("Microsoft JhengHei", 10), wrap="word",
        bg=_SURFACE, fg=_FG, relief="solid", bd=1,
        highlightthickness=0, highlightbackground=_BDR, padx=8, pady=7)
    self._desc_box.pack(fill="x", pady=(0, 4))

    self._help_var = tk.StringVar()
    help_row = tk.Frame(outer, bg=_BG)
    help_row.pack(fill="x", pady=(0, 8))
    tk.Label(help_row, textvariable=self._help_var,
             font=("Microsoft JhengHei", 8), fg=_MUT, bg=_BG,
             anchor="w").pack(side="left", fill="x", expand=True)
    tk.Button(help_row, text="完整提示",
              command=self._show_help,
              font=("Microsoft JhengHei", 8), fg=_ACC, bg=_LIT,
              relief="flat", cursor="hand2", bd=1,
              highlightthickness=1, highlightbackground=_BDR).pack(
              side="right", padx=(8, 0))


def _init_action_bar(self) -> None:  # noqa: D401
    """固定在視窗底部的操作列（進度條 + 執行按鈕）。

    這一列以前跟表單一起放在捲動容器裡，實測 container 要 1327px 而可視區只有
    632px，「開始執行」按鈕落在 y=1083——使用者開啟程式後根本看不到它。
    釘在底部就永遠看得見，不必先捲兩頁才知道怎麼開始。
    ⚠️ 必須在 _build_status_bar() 之後呼叫，否則會被排到狀態列下面。
    """
    tk.Canvas(self._root, height=1, bg=_BDR, highlightthickness=0,
              bd=0).pack(fill="x", side="bottom")
    self._action_bar = tk.Frame(self._root, bg=_BG)
    self._action_bar.pack(fill="x", side="bottom")


def _build_progress(self) -> None:  # noqa: D401
    pf = tk.Frame(self._action_bar, bg=_BG)
    pf.pack(fill="x", padx=16, pady=(8, 0))
    self._step_label = tk.Label(pf, text="\u8acb\u5148\u9078\u64c7\u4efb\u52d9",
                                font=("Microsoft JhengHei", 10), fg=_MUT,
                                bg=_BG, anchor="w")
    self._step_label.pack(side="left")
    self._progress_bar = tk.Canvas(pf, width=300, height=14,
                                   bg="#e8dcc8", highlightthickness=0)
    self._progress_bar.pack(side="left", padx=(12, 0), pady=3)
    self._progress_fill = self._progress_bar.create_rectangle(
        2, 2, 2, 12, fill=_ACC, outline="")
    self._step_counter = tk.Label(pf, text="", font=("Courier New", 9),
                                  fg=_MUT, bg=_BG)
    self._step_counter.pack(side="left", padx=(10, 0), pady=3)


def _build_buttons(self) -> None:  # noqa: D401
    bf = tk.Frame(self._action_bar, bg=_BG)
    bf.pack(fill="x", padx=16, pady=(8, 10))
    self._btn_run = tk.Button(bf, text="\u25b8  \u958b\u59cb\u57f7\u884c",
                              command=self._on_run_clicked,
                              font=("Georgia", 12, "bold"),
                              bg=_ACC, fg="#ffffff", relief="flat",
                              padx=24, pady=6, cursor="hand2",
                              activebackground=_DARK,
                              activeforeground="#ffffff")
    self._btn_run.pack(side="left")
    self._btn_demo = tk.Button(bf, text="\u2693  \u793a\u7bc4\uff08\u7121\u9700\u6aa2\u6876\uff09",
                               command=self._run_demo,
                               font=("Microsoft JhengHei", 10),
                               bg=_LIT, fg=_ACC, relief="flat",
                               padx=16, pady=6, cursor="hand2",
                               activebackground=_ACC,
                               activeforeground="#ffffff")
    self._btn_demo.pack(side="left", padx=(10, 0))
    self._btn_clear = tk.Button(bf, text="\u6e05\u9664",
                                command=self._clear_all,
                                font=("Microsoft JhengHei", 9),
                                fg=_RUST, bg=_SURFACE, relief="solid",
                                bd=1, cursor="hand2",
                                highlightthickness=1,
                                highlightbackground=_BDR)
    self._btn_clear.pack(side="right")


def _build_log_area(self) -> None:  # noqa: D401
    tf = tk.Frame(self._container, bg=_BG)
    tf.pack(fill="both", expand=True, padx=16, pady=(8, 0))
    tk.Label(tf, text="03  執行狀態",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG,
             anchor="w").pack(fill="x")
    tk.Label(tf, text="這裡會顯示每一步執行的進度和結果訊息。",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG,
             anchor="w").pack(fill="x", pady=(2, 4))
    self._log_box = scrolledtext.ScrolledText(
        tf, height=10, font=("Consolas", 9), wrap="word",
        state="disabled", bg="#1e1e1e", fg="#d4d4d4",
        relief="solid", bd=1, highlightthickness=0,
        insertbackground="#d4d4d4")
    self._log_box.pack(fill="both", expand=True)
    for tag, color in {
        "success": "#4ec9b0",
        "error": "#f14c4c",
        "step": "#569cd6",
    }.items():
        self._log_box.tag_configure(tag, foreground=color)


def _build_status_bar(self) -> None:  # noqa: D401
    sf = tk.Frame(self._root, bg=_DARK, height=30)
    sf.pack(fill="x", side="bottom")
    sf.pack_propagate(False)
    self._status_var = tk.StringVar(
        value="\u5c3e\u7e3d \u2014 \u8acb\u9078\u64c7\u4efb\u52d9\u958b\u59cb")
    tk.Label(sf, textvariable=self._status_var,
             font=("Microsoft JhengHei", 9), fg="#c9b99a",
             bg=_DARK, anchor="w").pack(side="left", padx=16, pady=7)
