# -*- coding: utf-8 -*-
"""GUI 小工具與 UI 元件：被 real_flow_gui_main.py 導入，不直接執行。"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog

from arcgis_automation.gui_presets import STEP_MARKERS

from gui_theme import (  # noqa: E402 -- 色票常數，見 gui_theme.py
    ACCENT as _ACCENT, BG as _BG, BORDER as _BDR, FG as _FG, LIGHT as _LIGHT,
    MUTED as _MUT, RULE as _RULE, RUST as _RUST, SURFACE as _SURFACE,
)


class _StructuredLog:
    """把 run_flow 的純文字 log 解析成結構化事件（step_change / line / done / error）。"""

    def __init__(self, on_event) -> None:
        self._on = on_event

    def __call__(self, message: str) -> None:
        stripped = message.strip()
        for i, marker in enumerate(STEP_MARKERS):
            if marker in stripped:
                self._on("step_change", i)
                # 命中 marker 的行本身也要進 log。原本只發 step_change 就 break，
                # 結果「=== 3. read_state ===」這類分段標題全部被吃掉，log 只剩
                # 零散內容看不出段落。
                self._on("step_line", message)
                break
        else:
            if stripped.startswith("[失敗]"):
                self._on("error_line", message)
            elif stripped == "__DONE__":
                pass
            elif stripped:
                self._on("line", message)


class _TaskCard(tk.Frame):
    """單一任務卡片：固定高度，說明文字依實際卡片寬度換行。"""

    _CARD_HEIGHT = 110

    def __init__(self, parent, task: dict, on_select) -> None:
        super().__init__(parent, bg=_SURFACE, highlightthickness=0,
                         cursor="hand2", height=self._CARD_HEIGHT)
        self._task = task
        self._on_select = on_select
        self.pack_propagate(False)
        self.configure(highlightthickness=2, highlightbackground=_BDR)

        # 頂部裝飾線
        self._top_bar = tk.Canvas(self, height=3, bg=_ACCENT,
                                   highlightthickness=0, bd=0)
        self._top_bar.pack(fill="x")

        # 內容區（固定高度，文字靠左不換行超出）
        content = tk.Frame(self, bg=_SURFACE, height=self._CARD_HEIGHT - 3)
        content.pack(fill="both", expand=True, padx=8, pady=4)
        content.pack_propagate(False)

        self._title = tk.Label(content,
                text=f"  {task['icon']}  {task['label']}",
                font=("Georgia", 9, "bold"), fg=_FG, bg=_SURFACE,
                anchor="w", justify="left")
        self._title.pack(fill="x", anchor="w")

        self._description = tk.Label(content, text=task["desc"],
                font=("Microsoft JhengHei", 8), fg=_MUT, bg=_SURFACE,
                anchor="w", justify="left")
        self._description.pack(fill="x", pady=(1, 0), anchor="w")

        def _resize_description(event) -> None:
            # Label 的可用寬度會隨視窗、DPI 與網格欄寬改變，不能寫死像素。
            self._description.configure(wraplength=max(120, event.width - 4))

        self._description.bind("<Configure>", _resize_description)

        # 分隔虛線
        sep = tk.Canvas(content, height=1, bg=_RULE,
                         highlightthickness=0, bd=0)
        sep.pack(fill="x", pady=(3, 0))

        self._button = tk.Button(content, text="選擇 →",
                command=lambda: on_select(task["id"]),
                font=("Georgia", 8, "bold"), fg=_ACCENT,
                bg=_LIGHT, activebackground=_ACCENT,
                activeforeground="#ffffff",
                relief="flat", cursor="hand2", bd=1,
                highlightthickness=1,
                highlightbackground=_BDR)
        self._button.pack(anchor="w", pady=(3, 4))

        self.bind("<Button-1>", lambda _event: on_select(task["id"]))

    def set_selected(self, selected: bool) -> None:
        bg = _LIGHT if selected else _SURFACE
        self.configure(highlightbackground=_ACCENT if selected else _BDR)
        for widget in (self._title, self._description):
            widget.configure(bg=bg)
        self._button.configure(bg=_ACCENT if selected else _LIGHT,
                               fg="#ffffff" if selected else _ACCENT)


def build_field_row(parent_frame, label, var, browse_cmd, hint_var,
                    parent_window=None) -> None:
    fr = tk.Frame(parent_frame, bg=_BG)
    fr.pack(fill="x")

    tk.Label(fr, text=label, width=20, anchor="w",
             font=("Georgia", 9), fg=_MUT, bg=_BG).pack(side="left")

    entry = tk.Entry(fr, textvariable=var,
                     font=("Courier New", 10), bg=_SURFACE, fg=_FG,
                     relief="solid", bd=1, highlightthickness=0)
    entry.pack(side="left", fill="x", expand=True, padx=(6, 4))

    if browse_cmd is not None:
        def _do_browse() -> None:
            browse_cmd(parent_window)
        tk.Button(fr, text="瀏覽…", command=_do_browse,
                  font=("Georgia", 9), fg=_ACCENT, bg=_LIGHT,
                  relief="flat", cursor="hand2", bd=1,
                  highlightthickness=1, highlightbackground=_BDR).pack(side="left")

    if hint_var is not None:
        tk.Label(parent_frame, textvariable=hint_var,
                 font=("Microsoft JhengHei", 8), fg=_ACCENT,
                 bg=_BG, anchor="w").pack(fill="x", padx=26, pady=(2, 0))


def build_sources_area(parent_frame, data_sources, on_refresh,
                       parent_window=None) -> tk.StringVar:
    tk.Label(parent_frame, text="資料來源檔案（可選多個）：",
             font=("Georgia", 9), fg=_MUT, bg=_BG, anchor="w").pack(anchor="w")

    sources_var = tk.StringVar(value="（尚未加入任何資料來源）")
    tk.Message(parent_frame, textvariable=sources_var, width=840,
               anchor="w", fg=_FG,
               font=("Courier New", 9)).pack(fill="x", pady=(0, 4))

    btn_row = tk.Frame(parent_frame, bg=_BG)
    btn_row.pack(fill="x")

    def _add() -> None:
        browse_data_source(data_sources, parent_window)
        on_refresh()

    def _remove() -> None:
        if data_sources:
            data_sources.pop()
        on_refresh()

    def _clear() -> None:
        data_sources.clear()
        on_refresh()

    def _btn(text: str, cmd, fg_color: str) -> None:
        tk.Button(btn_row, text=text, command=cmd,
                  font=("Georgia", 9), fg=fg_color, bg=_SURFACE,
                  relief="solid", bd=1, cursor="hand2",
                  highlightthickness=1, highlightbackground=_BDR).pack(side="left")

    _btn("＋ 新增資料來源", _add, _ACCENT)
    _btn("－ 移除最後一項", _remove, _MUT)
    _btn("清除全部", _clear, _RUST)
    tk.Frame(btn_row, bg=_BG, width=8).pack(side="left")
    tk.Frame(btn_row, bg=_BG, width=8).pack(side="right")

    return sources_var


def on_project_path_changed(path_var, hint_var) -> None:
    path = path_var.get().strip()
    hint_var.set("" if not path else (
        "✓ 檔案已存在" if os.path.exists(path)
        else "→ 將自動建立新專案（含父目錄）"
    ))


def browse_project(path_var, parent_window=None) -> None:
    path = filedialog.askopenfilename(
        parent=parent_window,
        title="選擇 ArcGIS 地圖檔案",
        filetypes=[("ArcGIS 地圖檔", "*.mxd *.aprx"), ("所有檔案", "*.*")])
    if path:
        path_var.set(os.path.normpath(path))


def browse_image(image_var, parent_window=None) -> None:
    path = filedialog.askopenfilename(
        parent=parent_window,
        title="選擇參考圖面影像",
        filetypes=[("圖片", "*.png *.jpg *.jpeg *.tif *.tiff"),
                   ("所有檔案", "*.*")])
    if path:
        image_var.set(os.path.normpath(path))


def browse_data_source(data_sources: list, parent_window=None) -> None:
    paths = filedialog.askopenfilenames(
        parent=parent_window,
        title="選擇資料來源檔案",
        filetypes=[("Shapefile", "*.shp"),
                   ("Geodatabase", "*.gdb *.mdb *.accdb"),
                   ("KML / KMZ", "*.kml *.kmz"),
                   ("Excel 檔案", "*.xlsx *.xls"),
                   ("CSV 檔案", "*.csv"),
                   ("所有檔案", "*.*")])
    if paths:
        for p in paths:
            normed = os.path.normpath(p)
            if normed not in data_sources:
                data_sources.append(normed)


def browse_output_dir(output_var, parent_window=None) -> None:
    path = filedialog.askdirectory(
        parent=parent_window,
        title="選擇輸出資料夾")
    if path:
        output_var.set(os.path.normpath(path))


def refresh_sources_display(sources_var, data_sources: list) -> None:
    sources_var.set(
        "\n".join(f"  \u25e6 {s}" for s in data_sources)
        if data_sources else "（尚未加入任何資料來源）"
    )
