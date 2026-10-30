# -*- coding: utf-8 -*-
"""主框架殼層：工具列 ＋ 左側導覽 ＋ 主工作區 ＋ 執行監控 ＋ 狀態列。

2026-10-30 第二次重設計的版面骨架。與舊版的差別（不是微調，是換架構）：

| 舊版                                   | 新版                                      |
|----------------------------------------|-------------------------------------------|
| 整頁塞進一個可捲動 Canvas               | 固定三段式版面，只有表單區內部捲動         |
| 分頁是 Canvas 自繪圓角矩形＋座標命中測試 | 工具列上的原生按鈕，選取態用底色切換       |
| 執行狀態是捲動區底部的一個文字框         | 執行監控是獨立窗格，可用分隔條拖曳調整高度 |
| 進度條在底部獨立的 action bar           | 進度條整合進狀態列，與步驟計數同一行       |

版面（root 用 grid 三列）：

    row 0  toolbar       52px   標題｜模式切換｜引擎狀態
    row 1  paned(垂直)  weight  ┌ 水平 paned：導覽 208px ｜ 主工作區
                               └ 執行監控（可拖曳）
    row 2  statusbar     32px   狀態燈｜狀態訊息｜進度條｜步驟計數
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gui_style import (
    PANED, action_button, set_toggle_active, toolbar_toggle,
)
from gui_theme import (
    ACCENT, BG, BORDER, FG, FONT_CJK, FONT_MONO, HEAD_BG,
    LED_ON, LIGHT, MUTED, NAV_BG, NAV_HOVER, RULE, SURFACE, TOOLBAR_BG,
)

TAB_ITEMS = [("task", "自然語言"), ("handbook", "工作流"), ("custom", "新建工作流")]


def build_shell(self) -> None:  # noqa: D401
    """建立主框架骨架（只建一次；頁面內容由各頁的 build_* 填入）。"""
    root = self._root
    root.configure(bg=BG)
    root.grid_rowconfigure(1, weight=1)
    root.grid_columnconfigure(0, weight=1)

    _build_toolbar(self)
    _build_body(self)
    _build_statusbar(self)


def _build_toolbar(self) -> None:  # noqa: D401
    bar = tk.Frame(self._root, bg=TOOLBAR_BG, height=52)
    bar.grid(row=0, column=0, sticky="ew")
    bar.grid_propagate(False)
    # 深藍細線釘在工具列底部（放在 bar 內用 side="bottom"，比在 root 同格疊放可靠：
    # grid 疊放的細線在 125% DPI 縮放下會被插值吃掉，實測截圖抓不到）
    tk.Frame(bar, bg=ACCENT, height=3).pack(side="bottom", fill="x")

    # 左：標題
    left = tk.Frame(bar, bg=TOOLBAR_BG)
    left.pack(side="left", padx=(16, 0), pady=8)
    mark = tk.Canvas(left, width=22, height=22, bg=TOOLBAR_BG,
                     highlightthickness=0, bd=0)
    mark.create_rectangle(1, 1, 21, 21, fill=ACCENT, outline="")
    mark.create_text(11, 11, text="A", fill="#FFFFFF",
                     font=(FONT_CJK, 10, "bold"))
    mark.pack(side="left", padx=(0, 8))
    tk.Label(left, text="ArcGIS 自動化助手", font=(FONT_CJK, 11, "bold"),
             fg=FG, bg=TOOLBAR_BG).pack(side="left")

    # 中：模式切換（原生按鈕，選取態深藍底白字）
    mid = tk.Frame(bar, bg=TOOLBAR_BG)
    mid.pack(side="left", padx=(28, 0), pady=10)
    self._tab_btns: list[dict] = []
    for name, label in TAB_ITEMS:
        btn = toolbar_toggle(mid, label, lambda n=name: self._switch_tab(n))
        btn.pack(side="left", padx=(0, 2))
        self._tab_btns.append({"name": name, "btn": btn})

    # 右：引擎狀態（就緒燈 + 文字）
    right = tk.Frame(bar, bg=TOOLBAR_BG)
    right.pack(side="right", padx=16)
    led = tk.Canvas(right, width=9, height=9, bg=TOOLBAR_BG,
                    highlightthickness=0, bd=0)
    led.create_oval(1, 1, 8, 8, fill=LED_ON, outline="")
    led.pack(side="left", padx=(0, 6))
    self._engine_var = tk.StringVar(value="待命")
    tk.Label(right, textvariable=self._engine_var, font=(FONT_CJK, 9),
             fg=MUTED, bg=TOOLBAR_BG).pack(side="left")


def _build_body(self) -> None:  # noqa: D401
    """垂直窗格：上＝（導覽 ｜ 主工作區），下＝執行監控。"""
    paned = ttk.PanedWindow(self._root, orient="vertical", style=PANED)
    paned.grid(row=1, column=0, sticky="nsew")

    top = ttk.PanedWindow(paned, orient="horizontal", style=PANED)
    nav = _build_nav(self, top)
    main = tk.Frame(top, bg=BG)
    self._main_area = main
    top.add(nav, weight=0)
    top.add(main, weight=1)

    self._build_exec_panel()
    paned.add(top, weight=3)
    paned.add(self._exec_panel, weight=2)
    self._paned = paned
    self._top_paned = top

    # 首次配置時把分隔條放到「主區 55% : 執行監控 45%」，之後不再自動調整
    # （旗標守住：使用者拖過的分隔位置不能被 <Configure> 重置回去）。
    def _place_sash(_event=None) -> None:
        if getattr(self, "_sash_placed", False):
            return
        try:
            total = paned.winfo_height()
            if total > 300:
                paned.sashpos(0, int(total * 0.58))
                top.sashpos(0, 208)
                self._sash_placed = True
        except tk.TclError:
            pass
    paned.bind("<Configure>", _place_sash)
    self._root.after(120, _place_sash)


def _build_nav(self, parent: tk.Misc) -> tk.Frame:
    """左側導覽欄：任務清單（可捲動）＋ AI 人格（固定釘在底部）。

    用 grid 而不是 pack：清單要吃掉剩餘高度並可捲動，AI 人格必須**永遠可見**。
    舊寫法（pack + 固定 height=17 的 Listbox）在 420px 高的導覽欄裡塞不進
    AI 人格，整區被推出畫面外——2026-10-30 截圖走查抓到。
    """
    nav = tk.Frame(parent, bg=NAV_BG, width=208)
    nav.pack_propagate(False)
    nav.grid_columnconfigure(0, weight=1)
    nav.grid_rowconfigure(1, weight=1)

    tk.Label(nav, text="任務類型", font=(FONT_CJK, 9, "bold"), fg=FG,
             bg=NAV_BG, anchor="w").grid(row=0, column=0, sticky="ew",
                                         padx=12, pady=(12, 4))

    from arcgis_automation.gui_presets import TASKS

    list_wrap = tk.Frame(nav, bg=NAV_BG)
    list_wrap.grid(row=1, column=0, sticky="nsew", padx=(6, 2))
    list_wrap.grid_rowconfigure(0, weight=1)
    list_wrap.grid_columnconfigure(0, weight=1)
    lb = tk.Listbox(list_wrap, selectmode="single", exportselection=False,
                    font=(FONT_CJK, 10), bg=NAV_BG, fg=FG,
                    selectbackground=ACCENT, selectforeground="#FFFFFF",
                    relief="flat", bd=0, highlightthickness=0,
                    activestyle="none", height=1)
    for t in TASKS:
        lb.insert("end", t["label"])
    lb.grid(row=0, column=0, sticky="nsew")
    nav_sb = ttk.Scrollbar(list_wrap, orient="vertical", command=lb.yview,
                           style="App.Vertical.TScrollbar")
    lb.configure(yscrollcommand=nav_sb.set)
    nav_sb.grid(row=0, column=1, sticky="ns")
    lb.bind("<<ListboxSelect>>", self._on_task_list_select)
    lb.bind("<Enter>", lambda _e: lb.configure(bg=NAV_HOVER))
    lb.bind("<Leave>", lambda _e: lb.configure(bg=NAV_BG))
    self._task_listbox = lb

    self._task_desc_var = tk.StringVar(value="")
    tk.Label(nav, textvariable=self._task_desc_var, font=(FONT_CJK, 8),
             fg=MUTED, bg=NAV_BG, anchor="w", justify="left",
             wraplength=184).grid(row=2, column=0, sticky="ew",
                                  padx=12, pady=(8, 10))

    tk.Frame(nav, bg=BORDER, height=1).grid(row=3, column=0, sticky="ew", padx=10)

    tk.Label(nav, text="AI 人格", font=(FONT_CJK, 9, "bold"), fg=FG,
             bg=NAV_BG, anchor="w").grid(row=4, column=0, sticky="ew",
                                         padx=12, pady=(10, 4))
    agent_box = tk.Frame(nav, bg=NAV_BG)
    agent_box.grid(row=5, column=0, sticky="ew", padx=12, pady=(0, 10))
    self._agent_frame = agent_box
    from arcgis_automation.llm_clients.agent_registry import LLMAgent
    options = [
        (LLMAgent.OPENAI_COMPATIBLE.value, "標準助手", "通用需求分析"),
        (LLMAgent.GIS_ANALYST.value, "GIS Analyst", "CRS、配色、步驟依賴"),
    ]
    for value, title, desc in options:
        rb = tk.Radiobutton(
            agent_box, text=title, variable=self._agent_var, value=value,
            font=(FONT_CJK, 9), fg=FG, bg=NAV_BG, activebackground=NAV_BG,
            activeforeground=ACCENT, selectcolor=SURFACE, anchor="w",
            cursor="hand2", highlightthickness=0, bd=0)
        rb.pack(anchor="w")
        tk.Label(agent_box, text="    " + desc, font=(FONT_CJK, 8), fg=MUTED,
                 bg=NAV_BG, anchor="w").pack(anchor="w", pady=(0, 4))
    return nav


def _build_statusbar(self) -> None:  # noqa: D401
    bar = tk.Frame(self._root, bg="#33404F", height=32)
    bar.grid(row=2, column=0, sticky="ew")
    bar.grid_propagate(False)

    led = tk.Canvas(bar, width=9, height=9, bg="#33404F",
                    highlightthickness=0, bd=0)
    led.create_oval(1, 1, 8, 8, fill=LED_ON, outline="")
    led.pack(side="left", padx=(14, 6), pady=11)
    self._status_var = tk.StringVar(value="就緒 — 請選擇任務開始")
    tk.Label(bar, textvariable=self._status_var, font=(FONT_CJK, 9),
             fg="#E8ECF1", bg="#33404F", anchor="w").pack(side="left", pady=7)

    tk.Label(bar, text="v1.0", font=(FONT_CJK, 8), fg="#A8B2BD",
             bg="#33404F").pack(side="right", padx=(10, 14), pady=7)
    self._step_counter = tk.Label(bar, text="", font=(FONT_MONO, 9),
                                  fg="#A8B2BD", bg="#33404F", width=10,
                                  anchor="e")
    self._step_counter.pack(side="right", padx=(6, 0), pady=7)
    self._progress_bar = tk.Canvas(bar, width=160, height=16, bg="#465363",
                                   highlightthickness=1,
                                   highlightbackground="#5A6779", bd=0)
    self._progress_bar.pack(side="right", padx=(8, 8), pady=8)
    from gui_theme import PROGRESS_FILL as _PF
    self._progress_fill = self._progress_bar.create_rectangle(
        2, 2, 2, 14, fill=_PF, outline="")
    self._step_label = tk.Label(bar, text="", font=(FONT_CJK, 9),
                                fg="#C9D2DC", bg="#33404F", anchor="e")
    self._step_label.pack(side="right", padx=(0, 4), pady=7)


def attach_shell_methods(cls) -> None:
    cls._build_shell = build_shell
    cls._build_toolbar = _build_toolbar
    cls._build_body = _build_body
    cls._build_nav = _build_nav
    cls._build_statusbar = _build_statusbar


__all__ = ["attach_shell_methods", "TAB_ITEMS", "action_button",
           "set_toggle_active", "LIGHT", "HEAD_BG", "BORDER", "RULE"]
