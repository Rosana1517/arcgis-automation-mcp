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

# ── Retro / Vintage color palette ──────────────────────────────────────────────
_FG      = "#3d2b1f"
_BG      = "#f5efe6"
_SURFACE = "#faf6ef"
_ACC     = "#4a7c6f"
_LIT     = "#e8dcc8"
_MUT     = "#7a6652"
_BDR     = "#b8a08a"
_DARK    = "#4a3520"
_RUST    = "#8b3a3a"
_LOG_BG  = "#f0e8d8"
_LOG_FG  = "#3d2b1f"
_TAG_OK  = "#5a7247"
_TAG_ERR = "#8b3a3a"
_TAG_STP = "#4a7c6f"


def attach_layout_methods(cls) -> None:
    """把版面建構方法掛到 SmokeTestGUI 上（避免把整個類別搬過去）。"""
    cls._build_header        = _build_header
    cls._build_agent_selector = _build_agent_selector
    cls._build_task_selector  = _build_task_selector
    cls._build_input_area     = _build_input_area
    cls._build_progress       = _build_progress
    cls._build_buttons        = _build_buttons
    cls._build_log_area       = _build_log_area
    cls._build_status_bar     = _build_status_bar
    cls._init_container       = _init_container


# ── Main container ───────────────────────────────────────────────────────────
# 把所有內容包在單一 container frame 裡，避免多層 pack 的空間計算失準問題。

def _init_container(self) -> None:  # noqa: D401
    self._container = tk.Frame(self._root, bg=_BG)
    self._container.pack(fill="both", expand=True, padx=0, pady=0)


# ── Header ────────────────────────────────────────────────────────────────────

def _build_header(self) -> None:  # noqa: D401
    header = tk.Frame(self._root, bg=_DARK, height=56)
    header.pack(fill="x")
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
              highlightthickness=0, bd=0).pack(fill="x")


# ── Agent selector ───────────────────────────────────────────────────────────

def _build_agent_selector(self) -> None:  # noqa: D401
    f = tk.Frame(self._container, bg=_BG)
    f.pack(fill="x", padx=16, pady=(10, 4))

    tk.Label(f, text="01b  選擇 AI 人格",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG, anchor="w").pack(
        anchor="w")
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


# ── Task selector ────────────────────────────────────────────────────────────

def _build_task_selector(self) -> None:  # noqa: D401
    f = tk.Frame(self._container, bg=_BG)
    f.pack(fill="x", padx=16, pady=(12, 4))
    tk.Label(f, text="01  選擇工作模式",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG, anchor="w").pack(
        anchor="w")
    tk.Label(f, text="從最接近的任務開始，之後仍可在需求描述中補充細節。",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG, anchor="w").pack(
        anchor="w", pady=(2, 0))

    # 改用可捲動面板，避免卡片高度過大時被裁切
    cards_frame = tk.Frame(f, bg=_BG)
    cards_frame.pack(fill="both", expand=True, pady=8)
    c = tk.Canvas(cards_frame, bg=_BG, highlightthickness=0)
    c.pack(fill="both", expand=True)
    tk.Scrollbar(cards_frame, orient="vertical", command=c.yview).pack(side="right", fill="y")
    c.bind("<Configure>", lambda e: c.configure(scrollregion=c.bbox("all")))
    c.bind_all("<MouseWheel>", lambda e: c.yview_scroll(int(-e.delta / 120), "units"))
    self._cards: list[_TaskCard] = []
    for i, task in enumerate(TASKS):
        if i % 4 == 0:
            row_f = tk.Frame(c, bg=_BG)
            c.create_window((0, 0), window=row_f, anchor="nw", width=c.winfo_width() - 8)
        card = _TaskCard(row_f, task, self._select_task)
        card.pack(side="left", fill="x", expand=True, padx=4)
        self._cards.append(card)


# ── Input area ───────────────────────────────────────────────────────────────
# 全新設計：所有欄位一律顯示，不再用隱藏/切換方式。
# 由上而下：專案檔案 → 參考影像 → 資料來源 → 輸出資料夾 → 需求描述
# 這樣的順序符合使用者的操作直覺：先選地圖、再看參考圖、再匯入資料、再指定輸出、最後描述。

def _build_input_area(self) -> None:  # noqa: D401
    outer = tk.Frame(self._container, bg=_BG)
    outer.pack(fill="both", expand=True, padx=16, pady=(6, 0))

    # ── 專案地圖檔案 ──
    self._project_path_var = tk.StringVar()
    self._project_hint_var = tk.StringVar(value="")
    self._project_path_var.trace_add("write",
        lambda *_: on_project_path_changed(self._project_path_var,
                                           self._project_hint_var))
    build_field_row(outer, "專案地圖檔案",
                    self._project_path_var, browse_project,
                    self._project_hint_var)

    # ── 參考圖面影像（可選） ──
    self._image_var = tk.StringVar()
    build_field_row(outer, "參考圖面影像（可選）",
                    self._image_var, browse_image, None)

    # ── 資料來源（可選多個） ──
    def _src_refresh() -> None:
        refresh_sources_display(self._sources_var, self._data_sources)
    self._sources_var = build_sources_area(outer,
                                           self._data_sources, _src_refresh)

    # ── 輸出資料夾 ──
    self._output_var = tk.StringVar()
    build_field_row(outer, "輸出資料夾（可選）",
                    self._output_var, browse_output_dir, None)

    # 分隔線
    tk.Canvas(outer, height=1, bg=_BDR,
              highlightthickness=0, bd=0).pack(
        fill="x", pady=(10, 6))

    # ── 需求描述標題 ──
    tk.Label(outer, text="02  告訴 AI 你想完成什麼",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG,
             anchor="w").pack(fill="x", pady=(0, 2))
    tk.Label(outer, text="使用白話描述即可；你也可以直接修改下方自動帶入的範例。",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG,
             anchor="w").pack(fill="x", pady=(0, 5))

    # ── 需求描述文字框 ──
    self._desc_var = tk.StringVar(
        value="\u2014 先選一個任務，這裡會自動填入範例 \u2014")
    self._desc_box = scrolledtext.ScrolledText(
        outer, height=8, font=("Microsoft JhengHei", 10), wrap="word",
        bg=_SURFACE, fg=_FG, relief="solid", bd=1,
        highlightthickness=0, highlightbackground=_BDR, padx=8, pady=7)
    self._desc_box.pack(fill="x", pady=(0, 4))

    # ── 輔助說明 ──
    self._help_var = tk.StringVar()
    tk.Label(outer, textvariable=self._help_var,
             font=("Microsoft JhengHei", 8), fg=_MUT, bg=_BG,
             anchor="w", wraplength=940).pack(fill="x", pady=(0, 8))


# ── Progress ─────────────────────────────────────────────────────────────────

def _build_progress(self) -> None:  # noqa: D401
    pf = tk.Frame(self._container, bg=_BG)
    pf.pack(fill="x", padx=16, pady=(8, 0))
    self._step_label = tk.Label(pf, text="\u8acb\u5148\u9078\u64c7\u4efb\u52d9",
                                font=("Microsoft JhengHei", 10), fg=_MUT,
                                bg=_BG, anchor="w")
    self._step_label.pack(side="left")

    # 進度條寬度改為填滿剩餘空間
    self._progress_bar = tk.Canvas(pf, width=300, height=14,
                                   bg="#e8dcc8", highlightthickness=0)
    self._progress_bar.pack(side="left", padx=(12, 0), pady=3)
    self._progress_fill = self._progress_bar.create_rectangle(
        2, 2, 2, 12, fill=_ACC, outline="")

    self._step_counter = tk.Label(pf, text="", font=("Courier New", 9),
                                  fg=_MUT, bg=_BG)
    self._step_counter.pack(side="left", padx=(10, 0), pady=3)


# ── Buttons ──────────────────────────────────────────────────────────────────

def _build_buttons(self) -> None:  # noqa: D401
    bf = tk.Frame(self._container, bg=_BG)
    bf.pack(fill="x", padx=16, pady=(10, 0))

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


# ── Log area ─────────────────────────────────────────────────────────────────
# 修復重點：expand=False，讓它只佔固定高度，不把空間全部吃掉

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
        "success":  "#4ec9b0",
        "error":    "#f14c4c",
        "step":     "#569cd6",
    }.items():
        self._log_box.tag_configure(tag, foreground=color)


# ── Status bar ───────────────────────────────────────────────────────────────

def _build_status_bar(self) -> None:  # noqa: D401
    sf = tk.Frame(self._root, bg=_DARK, height=30)
    sf.pack(fill="x", side="bottom")
    sf.pack_propagate(False)
    self._status_var = tk.StringVar(
        value="\u5c3e\u7e3d \u2014 \u8acb\u9078\u64c7\u4efb\u52d9\u958b\u59cb")
    tk.Label(sf, textvariable=self._status_var,
             font=("Microsoft JhengHei", 9), fg="#c9b99a",
             bg=_DARK, anchor="w").pack(side="left", padx=16, pady=7)
