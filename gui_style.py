# -*- coding: utf-8 -*-
"""GUI 樣式層：ttk 主題初始化與共用 widget 工廠。

2026-10-30 第二次重設計的核心改變——**用 ttk 取代 Canvas 自繪**：

- 舊版所有「卡片／分頁／按鈕」都是 Canvas 手繪圓角矩形 + 座標點擊偵測，
  文字寬度要自己量、點擊區要自己算，版面一改就集體走位。
- 新版改用作業系統原生控制項：`ttk.Treeview`（節點執行表、工作流清單）、
  `ttk.PanedWindow`（可拖曳分隔）、`ttk.Notebook`（訊息分頁）。這些元件
  自帶鍵盤操作、捲動與欄寬調整，是企業桌面工具的標準外觀。

ttk 必須切到 `clam` 主題才吃自訂配色（Windows 預設的 `vista` 主題下
`ttk.Button` 的 background 會被系統繪製覆蓋，實測無效）。本模組在
`init_style()` 內統一切換，其他檔案不得再呼叫 `theme_use`。

⚠️ 樣式名稱集中在此。新增樣式請一併在此註冊，不要在頁面檔內散落
`style.configure(...)`——否則樣式會隨檔案載入順序互相覆蓋。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gui_theme import (
    ACCENT, ACCENT_DARK, BG, BORDER, FG, FONT_CJK, FONT_MONO, HEAD_BG,
    LIGHT, MUTED, ROW_ALT, RULE, RUST, SASH, SURFACE, TOOLBAR_BG,
)

# ── ttk 樣式名（單一真相）─────────────────────────────────────────────────────
TREE = "App.Treeview"
TREE_HEAD = "App.Treeview.Heading"
NOTEBOOK = "App.TNotebook"
NOTEBOOK_TAB = "App.TNotebook.Tab"
PANED = "App.TPanedwindow"


def init_style(root: tk.Misc) -> ttk.Style:
    """初始化全域 ttk 樣式。必須在任何 ttk 元件建立前呼叫（只呼叫一次）。"""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:  # pragma: no cover — clam 為 tkinter 內建，缺了無從補救
        pass

    # ── 節點執行表／工作流清單 ────────────────────────────────────────────
    style.configure(
        TREE, background=SURFACE, fieldbackground=SURFACE, foreground=FG,
        rowheight=23, font=(FONT_CJK, 9), borderwidth=1, relief="flat",
        bordercolor=RULE, lightcolor=SURFACE, darkcolor=SURFACE)
    style.configure(
        TREE_HEAD, background=HEAD_BG, foreground=MUTED,
        font=(FONT_CJK, 9, "bold"), relief="flat", borderwidth=0,
        padding=(6, 4))
    style.map(TREE,
              background=[("selected", ACCENT)],
              foreground=[("selected", "#FFFFFF")])
    style.map(TREE_HEAD, background=[("active", LIGHT)])

    # ── 分頁（訊息／原始日誌）─────────────────────────────────────────────
    style.configure(NOTEBOOK, background=BG, borderwidth=0, tabmargins=(0, 2, 0, 0))
    style.configure(NOTEBOOK_TAB, background=LIGHT, foreground=MUTED,
                    font=(FONT_CJK, 9), padding=(12, 5), borderwidth=0)
    style.map(NOTEBOOK_TAB,
              background=[("selected", SURFACE), ("active", HEAD_BG)],
              foreground=[("selected", ACCENT)])

    # ── 可拖曳分隔 ────────────────────────────────────────────────────────
    style.configure(PANED, background=SASH, sashwidth=6, sashrelief="flat")

    # ── 捲軸（收窄，企業軟體常見）────────────────────────────────────────
    style.configure("App.Vertical.TScrollbar", background=LIGHT, troughcolor=BG,
                    bordercolor=BG, arrowcolor=MUTED, arrowsize=12, width=12)
    style.configure("App.Horizontal.TScrollbar", background=LIGHT, troughcolor=BG,
                    bordercolor=BG, arrowcolor=MUTED, arrowsize=12)
    return style


# ── tk widget 工廠（容器與按鈕用 tk，配色完全可控）───────────────────────────


def card(parent: tk.Misc, title: str = "", hint: str = "",
         padding: tuple[int, int] = (12, 10)) -> tk.Frame:
    """建立白底 1px 邊框區塊，回傳**外框**（呼叫端對它 pack／grid）。

    內容容器掛在 `outer.body`：把子元件放進 `card(...).body`。
    （回傳外框而不是內容容器，是因為呼叫端一定得 pack 外框；舊寫法讓呼叫端
    pack 內容容器，結果外框從未進入版面，白卡整張不顯示——2026-10-30 實測
    截圖抓到，主區只剩底色。）

    title 非空時在頂端加一條淺灰標題列（企業表單的分區標題慣例）。
    """
    outer = tk.Frame(parent, bg=SURFACE, highlightthickness=1,
                     highlightbackground=RULE, bd=0)
    if title:
        head = tk.Frame(outer, bg=HEAD_BG, height=28)
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text=title, font=(FONT_CJK, 9, "bold"), fg=FG,
                 bg=HEAD_BG, anchor="w").pack(side="left", padx=10)
        if hint:
            tk.Label(head, text=hint, font=(FONT_CJK, 8), fg=MUTED,
                     bg=HEAD_BG, anchor="e").pack(side="right", padx=10)
        tk.Frame(outer, bg=RULE, height=1).pack(fill="x")
    body = tk.Frame(outer, bg=SURFACE)
    body.pack(fill="both", expand=True, padx=padding[0], pady=padding[1])
    outer.body = body  # type: ignore[attr-defined]
    return outer


def section_label(parent: tk.Misc, text: str) -> tk.Label:
    """區塊小標題（深藍粗體，用於表單分組）。"""
    return tk.Label(parent, text=text, font=(FONT_CJK, 9, "bold"),
                    fg=ACCENT, bg=SURFACE, anchor="w")


def field_row(parent: tk.Misc, label: str, var: tk.Variable,
              browse_cmd=None, label_width: int = 15,
              placeholder: str = "") -> tk.Frame:
    """一列「標籤 + 輸入框（+ 瀏覽鈕）」。回傳整列 Frame 供呼叫端續排版。"""
    row = tk.Frame(parent, bg=SURFACE)
    row.pack(fill="x", pady=3)
    tk.Label(row, text=label, width=label_width, anchor="w",
             font=(FONT_CJK, 9), fg=MUTED, bg=SURFACE).pack(side="left")
    slot = tk.Frame(row, bg=SURFACE, highlightthickness=1,
                    highlightbackground=BORDER)
    slot.pack(side="left", fill="x", expand=True, padx=(6, 0))
    entry = tk.Entry(slot, textvariable=var, font=(FONT_CJK, 10), fg=FG,
                     bg=SURFACE, relief="flat", bd=0, highlightthickness=0,
                     insertbackground=ACCENT)
    entry.pack(side="left", fill="x", expand=True, padx=7, pady=5)
    if placeholder:
        tk.Label(slot, text=placeholder, font=(FONT_CJK, 8), fg=MUTED,
                 bg=SURFACE).pack(side="right", padx=(0, 6))
    if browse_cmd is not None:
        tk.Button(slot, text="瀏覽…", command=lambda: browse_cmd(None),
                  font=(FONT_CJK, 9), fg=ACCENT, bg=SURFACE, relief="flat",
                  cursor="hand2", bd=0, highlightthickness=0,
                  activebackground=SURFACE, activeforeground=ACCENT_DARK
                  ).pack(side="right", padx=(0, 2))
    return row


_KINDS = {
    # kind: (bg, fg, active_bg, active_fg, border)
    "primary": (ACCENT, "#FFFFFF", ACCENT_DARK, "#FFFFFF", ACCENT_DARK),
    "secondary": (LIGHT, FG, "#DCE0E5", FG, BORDER),
    "ghost": (SURFACE, ACCENT, HEAD_BG, ACCENT_DARK, RULE),
    "danger": (SURFACE, RUST, "#F2E4E1", RUST, BORDER),
}


def action_button(parent: tk.Misc, text: str, command, kind: str = "secondary",
                  *, bold: bool = False, padx: int = 14, pady: int = 6,
                  font_size: int = 9) -> tk.Button:
    """建立按鈕。kind: primary（深藍實心）／secondary（淺灰）／ghost／danger。"""
    bg, fg, abg, afg, border = _KINDS.get(kind, _KINDS["secondary"])
    btn = tk.Button(parent, text=text, command=command,
                    font=(FONT_CJK, font_size, "bold" if bold else "normal"),
                    bg=bg, fg=fg, activebackground=abg, activeforeground=afg,
                    relief="flat", bd=0, cursor="hand2",
                    padx=padx, pady=pady, highlightthickness=1,
                    highlightbackground=border)
    return btn


def toolbar_toggle(parent: tk.Misc, text: str, command) -> tk.Button:
    """工具列的模式切換鈕（外觀由 `set_toggle_active` 切換選取態）。"""
    btn = tk.Button(parent, text=text, command=command,
                    font=(FONT_CJK, 9), bg=TOOLBAR_BG, fg=MUTED,
                    activebackground=HEAD_BG, activeforeground=ACCENT,
                    relief="flat", bd=0, cursor="hand2",
                    padx=14, pady=5, highlightthickness=0)
    return btn


def set_toggle_active(btn: tk.Button, active: bool) -> None:
    """切換工具列鈕的選取態：選取＝深藍底白字，未選取＝白底灰字。"""
    btn.configure(bg=ACCENT if active else TOOLBAR_BG,
                  fg="#FFFFFF" if active else MUTED,
                  activebackground=ACCENT_DARK if active else HEAD_BG,
                  activeforeground="#FFFFFF" if active else ACCENT)


def separator(parent: tk.Misc, *, pad: int = 0) -> tk.Frame:
    """1px 水平分隔線。"""
    line = tk.Frame(parent, bg=RULE, height=1, bd=0, highlightthickness=0)
    line.pack(fill="x", padx=pad)
    return line


def make_tree(parent: tk.Misc, columns: list[tuple[str, str, int, str]],
              *, height: int = 6, selectmode: str = "browse") -> ttk.Treeview:
    """建立套用企業樣式的 Treeview。

    columns: [(欄位 id, 表頭文字, 寬度, anchor), ...]
    """
    ids = [c[0] for c in columns]
    tree = ttk.Treeview(parent, columns=ids, show="headings", style=TREE,
                        height=height, selectmode=selectmode)
    for cid, title, width, anchor in columns:
        tree.heading(cid, text=title, anchor=anchor)
        tree.column(cid, width=width, anchor=anchor, stretch=(cid == ids[1]))
    tree.tag_configure("odd", background=ROW_ALT)
    return tree


def attach_scroll(tree: ttk.Treeview, parent: tk.Misc) -> ttk.Scrollbar:
    """替 Treeview 接上垂直捲軸並 pack 到 parent（右側）。"""
    sb = ttk.Scrollbar(parent, orient="vertical", command=tree.yview,
                       style="App.Vertical.TScrollbar")
    tree.configure(yscrollcommand=sb.set)
    return sb


__all__ = [
    "init_style", "card", "section_label", "field_row", "action_button",
    "toolbar_toggle", "set_toggle_active", "separator", "make_tree",
    "attach_scroll", "TREE", "NOTEBOOK", "PANED",
    "FONT_MONO", "BORDER", "SURFACE", "BG", "MUTED", "FG",
]
