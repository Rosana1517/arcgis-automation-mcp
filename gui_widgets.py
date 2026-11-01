# -*- coding: utf-8 -*-
"""GUI 共用小工具：結構化 log 轉接器 ＋ 檔案選擇對話框。

2026-10-30 第二次重設計：舊版的 `build_field_row`／`build_sources_area`／
`_TaskCard`／Canvas 卡片繪製全部移除——表單與清單改由 `gui_style` 的
`field_row`、`card` 與 `ttk.Treeview` 提供，不再手繪圓角與座標命中區。
本檔只剩兩類東西：`_StructuredLog`（把純文字 log 解析成有序事件）與
`browse_*`（檔案選擇，無 UI 佈局職責）。
"""
from __future__ import annotations
import os
import tkinter as tk
from tkinter import filedialog

from arcgis_automation.gui_presets import STEP_MARKERS


class _StructuredLog:
    """把 run_flow 的純文字 log 解析成結構化事件（step_change / line / done / error）。"""

    def __init__(self, on_event) -> None:
        self._on = on_event

    def __call__(self, message: str) -> None:
        stripped = message.strip()
        for i, marker in enumerate(STEP_MARKERS):
            if marker in stripped:
                self._on("step_change", i)
                self._on("step_line", message)
                break
        else:
            if stripped.startswith("[失敗]"):
                self._on("error_line", message)
            elif stripped == "__DONE__":
                pass
            elif stripped:
                self._on("line", message)


def browse_project(path_var, parent_window=None) -> None:
    """選專案檔：ArcGIS 的 .mxd／.aprx，或 QGIS 的 .qgs／.qgz。

    同一個欄位服務兩種引擎：背景模式要 ArcGIS 專案，可見模式要 QGIS 專案。
    與其多一個欄位讓使用者猜「這次該填哪個」，不如讓他選檔案、由模式決定
    怎麼用——填錯的那一方會在執行前拿到明確的錯誤訊息。
    """
    path = filedialog.askopenfilename(
        parent=parent_window, title="選擇專案檔（ArcGIS .mxd／.aprx，QGIS .qgs／.qgz）",
        filetypes=[("所有專案檔", "*.mxd *.aprx *.qgs *.qgz"),
                   ("ArcGIS 地圖檔", "*.mxd *.aprx"),
                   ("QGIS 專案", "*.qgs *.qgz"),
                   ("所有檔案", "*.*")])
    if path:
        path_var.set(os.path.normpath(path))


def browse_image(image_var, parent_window=None) -> None:
    path = filedialog.askopenfilename(
        parent=parent_window, title="選擇參考圖面影像",
        filetypes=[("圖片", "*.png *.jpg *.jpeg *.tif *.tiff"), ("所有檔案", "*.*")])
    if path:
        image_var.set(os.path.normpath(path))


def browse_data_source(data_sources: list, parent_window=None) -> None:
    paths = filedialog.askopenfilenames(
        parent=parent_window, title="選擇資料來源檔案",
        filetypes=[("Shapefile", "*.shp"),
                   ("Geodatabase", "*.gdb *.mdb"),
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
    path = filedialog.askdirectory(parent=parent_window, title="選擇輸出資料夾")
    if path:
        output_var.set(os.path.normpath(path))


def visible_mode_check(parent):
    """「顯示引擎視窗（可見模式）」勾選框，回傳 (BooleanVar, Checkbutton)。

    可用性由服務層 `visible_engine_status()` 的**靜態**檢查決定（不啟動
    QGIS，否則勾選框會卡 20 秒）。引擎不可用時停用勾選框並在右側顯示原因
    ——用常駐小字而不是彈窗，因為彈窗會在每次進頁面時擋住操作。
    """
    from tkinter import ttk

    from arcgis_automation.workflow import service as workflow_service
    from gui_theme import FONT_CJK, MUTED, SURFACE

    var = tk.BooleanVar(value=False)
    status = workflow_service.visible_engine_status()
    available = bool(status.get("available"))
    check = ttk.Checkbutton(parent, text="顯示引擎視窗（可見模式）", variable=var,
                            state="normal" if available else "disabled")
    check.pack(side="left")
    # 可見模式開哪個專案由「專案檔」欄決定：.qgs／.qgz 就載入它，留空則開
    # 空白專案。無論哪一種都**不寫回原檔**（見 visible_qgis_project 的說明），
    # 所以在勾選當下就講清楚，不能等他改完才發現全沒了。
    hint = ("（不指定專案＝空白專案；選 .qgs 會載入，但變更不會存回）" if available
            else status.get("reason", ""))
    tk.Label(parent, text=hint, font=(FONT_CJK, 8), fg=MUTED, bg=SURFACE,
             anchor="w").pack(side="left", padx=(8, 0))
    return var, check


__all__ = ["_StructuredLog", "browse_project", "browse_image",
           "browse_data_source", "browse_output_dir", "visible_mode_check", "tk"]
