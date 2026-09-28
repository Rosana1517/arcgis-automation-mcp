# -*- coding: utf-8 -*-
"""工作流 UI 基礎元件：節點類型選單與工作流卡片。"""
import tkinter as tk

from arcgis_automation.workflow.models import Workflow
from arcgis_automation.workflow.node_types import NODE_TYPE_INFO

from gui_theme import (
    ACCENT as _ACC, BG as _BG, FG as _FG, MUTED as _MUT,
    RUST as _RUST, SHADOW_DARK as _S_DK, SHADOW_LIGHT as _S_LT,
    SURFACE as _SURFACE,
)


def make_node_type_options() -> list:
    items = []
    seen = set()
    for ntype, info in NODE_TYPE_INFO.items():
        cat = info.get("category", "other")
        cat_label = {"llm": "AI 規劃", "data_input": "資料匯入",
                     "geoprocessing": "地理處理", "editing": "編輯操作",
                     "display": "圖層顯示", "layout": "版面輸出",
                     "utility": "工具節點", "agent": "專家驗證"}.get(cat, cat)
        key = (cat_label, ntype)
        if key not in seen:
            seen.add(key)
            items.append((ntype, cat_label + "  " + info.get("label", ntype)))
    return items


def _rounded(canvas, x, y, w, h, r, fill="", outline="", width=0) -> None:
    """在 canvas 上繪製圓角矩形。"""
    pts = [
        x + r, y,  x + w - r, y,  x + w, y,  x + w, y + r,
        x + w, y + h - r,  x + w, y + h,  x + w - r, y + h,
        x + r, y + h,  x, y + h,  x, y + h - r,
        x, y + r,  x, y,
    ]
    canvas.create_polygon(pts, smooth=True, fill=fill, outline=outline,
                          width=width)


def _neu_card(canvas, x, y, w, h, r=10, selected=False) -> None:
    """Neumorphism 外凸卡片：左上高光 + 右下陰影 + 主體 + 選取框線。"""
    off = 3
    _rounded(canvas, x + off, y + off, w, h, r, fill=_S_DK)
    _rounded(canvas, x - off, y - off, w, h, r, fill=_S_LT)
    _rounded(canvas, x, y, w, h, r, fill=_SURFACE)
    if selected:
        _rounded(canvas, x, y, w, h, r, outline=_ACC, width=2)


class WorkflowCard(tk.Frame):
    """工作流卡片：Canvas 繪製的 Neumorphism 圓角卡片，文字不壓縮。"""

    _H = 150
    _PAD = 5

    def __init__(self, parent, wf: Workflow, on_select, on_run,
                 on_delete=None, is_builtin: bool = False) -> None:
        super().__init__(parent, bg=_BG, cursor="hand2",
                         height=self._H)
        self._wf = wf
        self._on_run = on_run
        self._on_delete = on_delete
        self._is_builtin = is_builtin
        self._select_cb = on_select
        self._selected = False
        self._canvas: tk.Canvas | None = None
        self.bind("<Configure>", self.on_configure)
        self.bind("<Button-1>", self._on_canvas_click)

    def _select(self) -> None:
        self._select_cb(self._wf.id)

    def _title(self) -> str:
        tag = "★ 手冊" if self._is_builtin else "✎ 自訂"
        return f"{tag}  {self._wf.name}"

    def _desc(self) -> str:
        d = self._wf.description or ""
        return (d[:50] + "…") if len(d) > 50 else d

    def _nodes_text(self) -> str:
        return f"{len(self._wf.nodes)} 個節點 · {len(self._wf.edges)} 條連接"

    def _redraw(self) -> None:
        if self._canvas is None:
            return
        self._canvas.delete("all")
        w = self.winfo_width()
        h = self._H
        if w < 60:
            return
        x0, y0 = self._PAD, self._PAD
        cw, ch = w - 2 * self._PAD, h - 2 * self._PAD
        _neu_card(self._canvas, x0, y0, cw, ch, r=10, selected=self._selected)

        ix, iw = x0 + 12, cw - 24
        ty = y0 + 12
        self._canvas.create_text(ix, ty, anchor="w", text=self._title(),
                                 font=("Microsoft JhengHei", 9, "bold"), fill=_FG)
        self._canvas.create_text(ix, ty + 22, anchor="w", text=self._desc(),
                                 font=("Microsoft JhengHei", 8), fill=_MUT)
        self._canvas.create_text(ix, ty + 42, anchor="w", text=self._nodes_text(),
                                 font=("Courier New", 8), fill=_MUT)

        sep_y = ty + 62
        self._canvas.create_line(ix, sep_y, ix + iw, sep_y, fill=_S_DK)

        btn_y = sep_y + 14
        bx, bw = ix, 90
        _neu_card(self._canvas, bx, btn_y, bw, 28, r=8)
        self._canvas.create_text(bx + bw / 2, btn_y + 14, text="▶ 執行",
                                 font=("Georgia", 9, "bold"), fill=_ACC)
        if not self._is_builtin:
            tx = ix + iw - 56
            _neu_card(self._canvas, tx, btn_y, 56, 28, r=8)
            self._canvas.create_text(tx + 28, btn_y + 14, text="刪除",
                                     font=("Microsoft JhengHei", 8), fill=_RUST)

    def _button_rects(self, w: int) -> dict:
        """回傳卡片上各按鈕的 canvas 座標，供點擊偵測使用。"""
        x0, y0 = self._PAD, self._PAD
        cw = w - 2 * self._PAD
        ix, iw = x0 + 12, cw - 24
        ty = y0 + 12
        btn_y = ty + 62 + 14
        rects: dict = {"run": (ix, btn_y, ix + 90, btn_y + 28)}
        if not self._is_builtin:
            tx = ix + iw - 56
            rects["delete"] = (tx, btn_y, tx + 56, btn_y + 28)
        return rects

    def _on_canvas_click(self, event) -> None:
        r = self._button_rects(self.winfo_width())
        if "delete" in r and r["delete"][0] <= event.x <= r["delete"][2] \
                and r["delete"][1] <= event.y <= r["delete"][3]:
            self._on_delete(self._wf.id)
            return
        if r["run"][0] <= event.x <= r["run"][2] and r["run"][1] <= event.y <= r["run"][3]:
            self._on_run()
            return
        if event.y > 0 and event.y < self._H - self._PAD:
            self._select()

    def on_configure(self, event=None) -> None:
        """響應寬度變化，重建 canvas 並重繪卡片。"""
        if self._canvas is not None:
            self._redraw()
            return
        w = self.winfo_width()
        if w < 60:
            return
        self._canvas = tk.Canvas(self, width=w, height=self._H,
                                 bg=_BG, highlightthickness=0, bd=0)
        self._canvas.pack(fill="x")
        self._redraw()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        if self._canvas is not None:
            self._redraw()
