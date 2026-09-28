# -*- coding: utf-8 -*-
"""版面佈局輔助方法：被 real_flow_gui_main.py 導入並挂到 SmokeTestGUI 實例上。"""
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
    ACCENT as _ACC, BG as _BG, DARK as _DARK, FG as _FG,
    LIGHT as _LIT, MUTED as _MUT, RUST as _RUST,
    SHADOW_DARK as _S_DK, SHADOW_LIGHT as _S_LT, SURFACE as _SURFACE,
)
from gui_layout_detail import (  # noqa: E402 -- 詳細方法分開，便於拆檔控管行數
    _build_agent_selector,
    _build_buttons,
    _build_input_area,
    _build_log_area,
    _build_progress,
    _build_status_bar,
    _build_task_selector,
    _rebuild_input_area,
)


def attach_layout_methods(cls) -> None:
    cls._build_header         = _build_header
    cls._build_agent_selector = _build_agent_selector
    cls._build_task_selector  = _build_task_selector
    cls._build_input_area     = _build_input_area
    cls._rebuild_input_area   = _rebuild_input_area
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
    # 2026-09-21 code review 抓到：內容區域只有垂直捲軸，卡片網格等內容一旦
    # 比視窗寬（例如視窗被縮小、或卡片自然寬度計算有誤差）就會被裁在視窗
    # 邊界外、完全看不到也捲不到——這是使用者回報「很多功能都無法使用」
    # 的直接成因之一。補上水平捲軸當保底，確保任何超寬內容都還能捲動看到。
    self._scroll_hsb = tk.Scrollbar(self._root, orient="horizontal",
                                    command=self._scroll_canvas.xview)
    self._scroll_canvas.configure(yscrollcommand=self._scroll_vsb.set,
                                  xscrollcommand=self._scroll_hsb.set)
    self._scroll_vsb.pack(side="right", fill="y")
    self._scroll_hsb.pack(side="bottom", fill="x")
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
        if isinstance(event.widget, (tk.Text, tk.Listbox)):
            return
        delta = event.delta
        if delta:
            self._scroll_canvas.yview_scroll(int(-1 * delta / 120), "units")
        else:
            self._scroll_canvas.yview_scroll(-1 if event.num == 4 else 1, "units")
    self._scroll_canvas.bind_all("<MouseWheel>", _on_mousewheel)
    self._scroll_canvas.bind_all("<Button-4>", _on_mousewheel)
    self._scroll_canvas.bind_all("<Button-5>", _on_mousewheel)


def _build_header(self) -> None:  # noqa: D401
    header = tk.Frame(self._root, bg=_BG, height=56)
    header.pack(fill="x", before=self._scroll_canvas)
    header.pack_propagate(False)
    tk.Label(header, text="\u2693  ARC / AUTOMATION",
             font=("Courier New", 9), fg=_MUT, bg=_BG).pack(
        side="left", padx=(20, 6), pady=(16, 0))
    tk.Label(header, text="ArcGIS 自動化助手",
             font=("Georgia", 16, "bold"), fg=_FG, bg=_BG).pack(
        side="left", pady=10)
    tk.Label(header, text="把想法交給 AI，專注在最後的地圖成果",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG).pack(
        side="right", padx=20, pady=16)
    # Neumorphism 底部陰影分隔線（外凸卡片的下緣深陰影）
    tk.Frame(self._root, bg=_S_LT, height=1,
             highlightthickness=0, bd=0).pack(fill="x", before=self._scroll_canvas)
    tk.Frame(self._root, bg=_S_DK, height=2,
             highlightthickness=0, bd=0).pack(fill="x", before=self._scroll_canvas)


def _init_action_bar(self) -> None:  # noqa: D401
    """固定在視窗底部的操作列（進度條 + 執行按鈕）。"""
    tk.Canvas(self._root, height=1, bg=_S_DK, highlightthickness=0,
              bd=0).pack(fill="x", side="bottom")
    self._action_bar = tk.Frame(self._root, bg=_BG)
    self._action_bar.pack(fill="x", side="bottom")
