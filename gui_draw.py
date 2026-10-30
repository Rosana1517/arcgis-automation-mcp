# -*- coding: utf-8 -*-
"""Canvas 繪圖原語（企業平面風：白卡＋1px 邊框、近直角）。

從 gui_widgets.py 抽出以符合每檔 ≤300 行硬上限；被 gui_widgets.py 與
real_flow_gui_main.py 共用。2026-10-30 企業風改版：移除 Neumorphism
雙柔陰影與螺絲／散熱孔擬物細節，卡片以純白底＋邊框分層。
"""
from __future__ import annotations

import tkinter as tk

from gui_theme import (
    ACCENT as _ACCENT, ACCENT_DARK as _ACC_DK,
    BORDER as _BORDER, RECESS as _RECESS, SCREW as _SCREW,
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
    """（保留相容）企業風已停用擬物螺絲；呼叫僅繪一個低調圓點。"""
    canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                       fill=_SCREW, outline="")


def _vents(canvas, x, y, n=3, h=14, gap=4) -> None:
    """（保留相容）企業風已停用散熱孔；呼叫為無動作。"""
    del canvas, x, y, n, h, gap  # noqa: ARG001


def _neu_card(canvas, x, y, w, h, r=10, selected=False,
              screws=False, vents=False, fill="") -> None:
    """繪製企業平面卡片：白底＋1px 邊框；選取態＝深藍粗框。
    fill 可覆寫主體底色（分頁標籤選取態用深藍填色）。"""
    r = min(r, 3)  # 企業風近直角（呼叫端仍可傳大 r，此處收斂）
    _rounded(canvas, x, y, w, h, r,
             fill=fill or _SURFACE, outline=_BORDER, width=1)
    if screws or vents:
        pass  # 擬物細節已停用；參數保留供舊呼叫端相容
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
    """套用平面按鈕樣式（深藍底白字，hover 轉深）。"""
    btn.configure(relief="flat", bd=0, highlightthickness=0,
                  activebackground=_ACC_DK if active else _ACCENT,
                  activeforeground="#ffffff")
