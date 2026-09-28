# -*- coding: utf-8 -*-
"""gui_widgets.py 的共用輔助，拆開以控管 300 行檔案上限。"""
from __future__ import annotations

import tkinter as tk


def wrap_label(parent, *, text=None, textvariable=None,
               font=None, fg=None, bg=None) -> tk.Label:
    """建立會依容器實際寬度自動換行的 Label。

    取代 `tk.Message(width=840)` 這種把換行寬度寫死成 840px 的做法——視窗一旦
    被縮到比 840 窄（本專案 minsize 是 900，扣掉左右邊距後內容區就可能小於 840），
    Message 仍固執地以 840px 排版，導致說明文字/資料來源清單溢出視窗、與其他欄位
    錯位（2026-09-28 走查發現的版面老問題）。改用 Label + 動態 wraplength：綁自己的
    <Configure>，每次尺寸變動就把 wraplength 設成當下實際寬度，真正隨視窗縮放。
    """
    from gui_theme import BG as _BG
    kw = {"anchor": "w", "justify": "left", "font": font, "bg": bg or _BG}
    if fg is not None:
        kw["fg"] = fg
    if textvariable is not None:
        kw["textvariable"] = textvariable
    else:
        kw["text"] = text or ""
    lbl = tk.Label(parent, **kw)

    def _on_configure(event) -> None:
        # 扣掉幾像素避免貼邊；只在寬度真的改變時才更新，防止 <Configure> 反覆觸發成迴圈。
        new_w = event.width - 4
        if new_w > 1 and lbl.cget("wraplength") != new_w:
            lbl.configure(wraplength=new_w)
    lbl.bind("<Configure>", _on_configure)
    return lbl
