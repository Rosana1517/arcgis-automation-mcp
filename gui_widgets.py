# -*- coding: utf-8 -*-
"""GUI 小工具與 UI 元件：被 real_flow_gui_main.py 導入，不直接執行。"""
from __future__ import annotations
import os
import tkinter as tk
from tkinter import filedialog
from arcgis_automation.gui_presets import STEP_MARKERS
from gui_widgets_util import wrap_label
from gui_theme import (
    ACCENT as _ACCENT, ACCENT_DARK as _ACC_DK,
    BG as _BG, DARK as _DARK, FG as _FG,
    INSET_DARK as _I_DK, INSET_LIGHT as _I_LT,
    LIGHT as _LIT, MUTED as _MUT, RUST as _RUST,
    SHADOW_DARK as _S_DK, SHADOW_LIGHT as _S_LT,
    SURFACE as _SURFACE,
)


def _rounded(canvas, x, y, w, h, r, fill="", outline="", width=0) -> None:
    """在 canvas 上繪製圓角矩形（tkinter 無原生支援，用 polygon + 四角弧）。"""
    pts = [
        x + r, y,  x + w - r, y,  x + w, y,  x + w, y + r,
        x + w, y + h - r,  x + w, y + h,  x + w - r, y + h,
        x + r, y + h,  x, y + h,  x, y + h - r,
        x, y + r,  x, y,
    ]
    canvas.create_polygon(pts, smooth=True, fill=fill, outline=outline,
                          width=width)


def _neu_card(canvas, x, y, w, h, r=10, selected=False) -> None:
    """繪製 Neumorphism 圓角卡片：雙色陰影 + 主體 + 選取框線。"""
    off = 3
    _rounded(canvas, x + off, y + off, w, h, r, fill=_S_DK)
    _rounded(canvas, x - off, y - off, w, h, r, fill=_S_LT)
    _rounded(canvas, x, y, w, h, r, fill=_SURFACE)
    if selected:
        _rounded(canvas, x, y, w, h, r, outline=_ACCENT, width=2)


def _neu_button_style(btn: tk.Button, active: bool = False) -> None:
    """套用 Neumorphism 按鈕樣式（外凸，無邊框）。"""
    btn.configure(relief="flat", bd=0, highlightthickness=0,
                  activebackground=_ACC_DK if active else _ACCENT,
                  activeforeground="#ffffff")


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


class _TaskCard(tk.Frame):
    """單一任務卡片：Canvas 繪製的 Neumorphism 圓角卡片，可顯示完整文字。"""

    _CARD_HEIGHT = 120
    _PAD = 5

    def __init__(self, parent, task: dict, on_select) -> None:
        super().__init__(parent, bg=_BG, cursor="hand2",
                         height=self._CARD_HEIGHT)
        self._task = task
        self._on_select = on_select
        self._selected = False
        self._hover = False
        self._canvas: tk.Canvas | None = None
        self.bind("<Configure>", self.on_configure)  # 點擊/hover 綁在 canvas（見 on_configure）

    def _redraw(self) -> None:
        if self._canvas is None:
            return
        self._canvas.delete("all")
        w = self.winfo_width()
        if w < 60:
            return
        x0, y0 = self._PAD, self._PAD
        cw, ch = w - 2 * self._PAD, self._CARD_HEIGHT - 2 * self._PAD
        _neu_card(self._canvas, x0, y0, cw, ch, r=10,
                  selected=self._selected or self._hover)
        ix, iw = x0 + 10, cw - 20
        title_y = y0 + 16
        self._canvas.create_text(
            ix, title_y, anchor="w",
            text=f"{self._task['icon']}  {self._task['label']}",
            font=("Microsoft JhengHei", 9, "bold"), fill=_FG)
        desc = self._task.get("desc", "")
        if len(desc) > 40:
            desc = desc[:37] + "…"
        self._canvas.create_text(
            ix, title_y + 22, anchor="w", text=desc,
            font=("Microsoft JhengHei", 8), fill=_MUT)
        sep_y = title_y + 44
        self._canvas.create_line(ix, sep_y, ix + iw, sep_y, fill=_S_DK)
        btn_y = sep_y + 12
        self._canvas.create_oval(
            ix + cw - 70, btn_y, ix + cw - 20, btn_y + 30,
            fill=_ACCENT, outline="")
        self._canvas.create_text(ix + cw - 45, btn_y + 15, text="→",
                                 font=("Arial", 12, "bold"), fill="#ffffff")
        self._canvas.create_text(ix, btn_y + 15, anchor="w", text="選擇",
                                 font=("Microsoft JhengHei", 8), fill=_MUT)

    def _on_click(self, _event=None) -> None:
        self._on_select(self._task["id"])

    def _on_hover_in(self, _event=None) -> None:
        self._hover = True
        if self._canvas is not None:
            self._redraw()

    def _on_hover_out(self, _event=None) -> None:
        self._hover = False
        if self._canvas is not None:
            self._redraw()

    def on_configure(self, event=None) -> None:
        """響應寬度變化，重建 canvas 並重繪卡片。

        2026-09-21 抓到：canvas width 原本只在首次建立時寫死，之後 resize
        只 _redraw() 沒同步更新 width，若第一次 <Configure> 抓到過渡性的
        錯誤寬度就永久烙印，導致內容跟父容器對不上、被裁在卡片邊界內看
        不到（「頁面位移」成因之一）。改成每次都同步更新 canvas 寬度。
        """
        w = self.winfo_width()
        if w < 60:
            return
        if self._canvas is None:
            self._canvas = tk.Canvas(self, width=w, height=self._CARD_HEIGHT,
                                     bg=_BG, highlightthickness=0, bd=0)
            self._canvas.pack(fill="x")
            self._canvas.bind("<Button-1>", self._on_click)
            self._canvas.bind("<Enter>", self._on_hover_in)
            self._canvas.bind("<Leave>", self._on_hover_out)
        elif self._canvas.winfo_reqwidth() != w:
            self._canvas.configure(width=w)
        self._redraw()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        if self._canvas is not None:
            self._redraw()

    def configure(self, **kw) -> None:
        kw.pop("height", None)
        kw.pop("cursor", None)
        super().configure(**kw)


def build_field_row(parent_frame, label, var, browse_cmd, hint_var,
                    parent_window=None, help_text: str = "") -> tuple[tk.Label, tk.Frame]:
    fr = tk.Frame(parent_frame, bg=_BG)
    fr.pack(fill="x")
    tk.Label(fr, text=label, width=20, anchor="w",
             font=("Georgia", 9), fg=_MUT, bg=_BG).pack(side="left")
    entry_container = tk.Frame(fr, bg=_BG)  # 父容器須是 fr（本列）才能與標籤同列，不是 parent_frame
    entry_container.pack(side="left", fill="x", expand=True, padx=(6, 4))
    entry = tk.Entry(entry_container, textvariable=var,
                     font=("Courier New", 10), fg=_FG,
                     bg=_SURFACE, relief="flat", bd=0,
                     highlightthickness=0)
    entry.pack(fill="x", padx=6, pady=5)
    if browse_cmd is not None:
        def _do_browse() -> None:
            browse_cmd(parent_window)
        tk.Button(entry_container, text="瀏覽…", command=_do_browse,
                  font=("Georgia", 9), fg=_ACCENT, bg=_SURFACE,
                  relief="flat", cursor="hand2", bd=0,
                  highlightthickness=0).pack(side="right", pady=4)
    if hint_var is not None:
        hint_label = tk.Label(parent_frame, textvariable=hint_var,
                              font=("Microsoft JhengHei", 8), fg=_ACCENT,
                              bg=_BG, anchor="w")
        hint_label.pack(fill="x", padx=26, pady=(2, 0))
    else:
        hint_label = None
    help_frame = tk.Frame(parent_frame, bg=_BG)
    help_frame.pack(fill="x", padx=26, pady=(0, 0))
    help_frame.pack_forget()
    if help_text:
        help_toggle = tk.Label(help_frame, text="▼ 提示",
                               font=("Microsoft JhengHei", 8), fg=_ACCENT,
                               bg=_BG, cursor="hand2", anchor="w")
        help_toggle.pack(side="left")
        help_content = wrap_label(help_frame, text=help_text,
                                  font=("Microsoft JhengHei", 8), fg=_MUT, bg=_BG)
        help_content.pack(fill="x", pady=(2, 0))

        def _toggle() -> None:
            if help_frame.winfo_ismapped():
                help_frame.pack_forget()
                help_toggle.configure(text="▶ 提示")
            else:
                help_frame.pack(fill="x", padx=26, pady=(0, 4))
                help_toggle.configure(text="▼ 提示")
        help_toggle.bind("<Button-1>", lambda _e: _toggle())
    return hint_label, help_frame


def build_sources_area(parent_frame, data_sources, on_refresh,
                       parent_window=None) -> tk.StringVar:
    tk.Label(parent_frame, text="資料來源檔案（可選多個）：",
             font=("Georgia", 9), fg=_MUT, bg=_BG, anchor="w").pack(anchor="w")
    sources_var = tk.StringVar(value="（尚未加入任何資料來源）")
    wrap_label(parent_frame, textvariable=sources_var,
               fg=_FG, font=("Courier New", 9)).pack(fill="x", pady=(0, 4))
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
        b = tk.Button(btn_row, text=text, command=cmd,
                      font=("Georgia", 9), fg=fg_color, bg=_LIT,
                      relief="flat", cursor="hand2", bd=0, highlightthickness=0)
        b.pack(side="left")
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
        else "→ 將自動建立新專案（含父目錄）"))


def browse_project(path_var, parent_window=None) -> None:
    path = filedialog.askopenfilename(
        parent=parent_window, title="選擇 ArcGIS 地圖檔案",
        filetypes=[("ArcGIS 地圖檔", "*.mxd *.aprx"), ("所有檔案", "*.*")])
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
    path = filedialog.askdirectory(parent=parent_window, title="選擇輸出資料夾")
    if path:
        output_var.set(os.path.normpath(path))


def refresh_sources_display(sources_var, data_sources: list) -> None:
    sources_var.set(
        "\n".join(f"  \u25e6 {s}" for s in data_sources)
        if data_sources else "（尚未加入任何資料來源）")
