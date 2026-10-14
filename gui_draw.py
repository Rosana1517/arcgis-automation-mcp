# -*- coding: utf-8 -*-
"""工業擬物風 Canvas 繪圖原語（圓角、螺絲、散熱孔、卡片）。

從 gui_widgets.py 抽出以符合每檔 ≤300 行硬上限；被 gui_widgets.py 與
real_flow_gui_main.py 共用。光源固定左上 45°：左上高光、右下陰影。
"""
from __future__ import annotations

import tkinter as tk

from gui_theme import (
    ACCENT as _ACCENT, ACCENT_DARK as _ACC_DK,
    RECESS as _RECESS, SCREW as _SCREW,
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


def _screw(canvas, cx, cy, r=3) -> None:
    """繪製一顆內凹螺絲頭：深陰影 + 高光邊 + 一字溝槽（工業擬物簽名細節）。"""
    canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=_SCREW, outline="")
    canvas.create_oval(cx - r + 1, cy - r + 1, cx + r, cy + r,
                       fill=_S_LT, outline="")
    canvas.create_oval(cx - r + 1, cy - r + 1, cx + r - 1, cy + r - 1,
                       fill=_RECESS, outline="")
    canvas.create_line(cx - r + 2, cy, cx + r - 2, cy, fill=_S_DK, width=1)


def _vents(canvas, x, y, n=3, h=14, gap=4) -> None:
    """繪製散熱孔：n 條內凹細長槽（工業擬物簽名細節）。"""
    for i in range(n):
        vx = x + i * gap
        canvas.create_line(vx, y, vx, y + h, fill=_S_DK, width=1)
        canvas.create_line(vx + 1, y, vx + 1, y + h, fill=_S_LT, width=1)


def _neu_card(canvas, x, y, w, h, r=10, selected=False,
              screws=False, vents=False) -> None:
    """繪製柔和圓角卡片：淺色雙陰影 + 主體 + 選取框線，可選加螺絲/散熱孔。"""
    off = 3  # 柔和淺陰影，簡潔不搶眼
    _rounded(canvas, x + off, y + off, w, h, r, fill=_S_DK)
    _rounded(canvas, x - off, y - off, w, h, r, fill=_S_LT)
    _rounded(canvas, x, y, w, h, r, fill=_SURFACE)
    if screws:
        for sx, sy in ((x + 12, y + 12), (x + w - 12, y + 12),
                       (x + 12, y + h - 12), (x + w - 12, y + h - 12)):
            _screw(canvas, sx, sy)
    if vents:
        _vents(canvas, x + w - 40, y + 12)
    if selected:
        _rounded(canvas, x, y, w, h, r, outline=_ACCENT, width=2)


def _fit_text(font_tuple, text: str, max_px: int) -> str:
    """把文字裁到不超過 max_px 像素寬，超出以「…」結尾（避免越界）。"""
    import tkinter.font as tkfont
    try:
        f = tkfont.Font(family=font_tuple[0], size=font_tuple[1],
                        weight=font_tuple[2] if len(font_tuple) > 2 else "normal")
    except Exception:  # noqa: BLE001
        return text
    if f.measure(text) <= max_px:
        return text
    while text and f.measure(text + "…") > max_px:
        text = text[:-1]
    return text + "…"


def _neu_button_style(btn: tk.Button, active: bool = False) -> None:
    """套用工業風按鈕樣式（外凸，無邊框）。"""
    btn.configure(relief="flat", bd=0, highlightthickness=0,
                  activebackground=_ACC_DK if active else _ACCENT,
                  activeforeground="#ffffff")
