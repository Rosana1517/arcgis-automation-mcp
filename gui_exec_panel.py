# -*- coding: utf-8 -*-
"""執行監控面板：結構化的節點執行表 ＋ 訊息／原始日誌分頁。

**這是本次重設計的核心**。舊版只有一個純文字 `ScrolledText` 當執行顯示，
工作流跑到第幾個節點、每個節點花多久、哪一個失敗，全部要靠人讀文字行自己
拼湊；而且它被壓在捲動區底部，實際執行時常看不到（使用者多次回報「不知道
執行了什麼」）。

新版把執行過程做成**一張表**：每個節點一列，狀態欄用顏色區分
（待執行／執行中／完成／失敗／略過），耗時自動量測，摘要寫進最後一欄。
自然語言流程的 7 個固定步驟與工作流的 DAG 節點**共用同一張表**——呼叫端
只要在開始時給一份計畫（`begin_plan`），之後用 `enter()` 推進即可。

本檔只負責「建立元件」與「寫文字」；狀態轉移的計算在 `gui_exec_state`，
拆開的理由見該模組 docstring（那段邏輯最該被單獨測試，不該綁 Tk 視窗）。

對外 API（全部由主執行緒呼叫，worker 執行緒不得直接碰）：

    begin_plan(plan, title)   開始新一輪：清表、填計畫、全部標「待執行」
    enter(index)              第 index 列轉「執行中」，前一列自動收成「完成」
    mark(index, state, text)  明確指定某列狀態（失敗／略過／預覽完成）
    finish(all_ok)            收尾：殘留的「執行中」轉完成或失敗
    log(text, kind)           寫一行訊息（結構化訊息分頁）
    raw(text, tag)            寫一行原始日誌（相容既有純文字輸出路徑）
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import gui_exec_state as state
from gui_style import (
    NOTEBOOK, attach_scroll, make_tree,
)
from gui_theme import (
    ACCENT, FONT_CJK, FONT_MONO, FG, HEAD_BG, MUTED, RULE,
    ST_FAIL, ST_OK, SURFACE,
)


def build_exec_panel(self) -> None:  # noqa: D401
    """建立執行監控面板（掛在主窗格下半部，可拖曳調整高度）。"""
    outer = tk.Frame(self._root, bg=SURFACE, highlightthickness=1,
                     highlightbackground=RULE, bd=0)
    outer.grid_rowconfigure(1, weight=3)
    outer.grid_rowconfigure(2, weight=1)
    outer.grid_columnconfigure(0, weight=1)

    # ── 標題列：標題 + 統計 + 工具鈕 ─────────────────────────────────────
    head = tk.Frame(outer, bg=HEAD_BG, height=30)
    head.grid(row=0, column=0, sticky="ew")
    head.grid_propagate(False)
    tk.Label(head, text="執行監控", font=(FONT_CJK, 9, "bold"), fg=FG,
             bg=HEAD_BG).pack(side="left", padx=10)
    self._exec_title_var = tk.StringVar(value="尚未開始")
    tk.Label(head, textvariable=self._exec_title_var, font=(FONT_CJK, 9),
             fg=MUTED, bg=HEAD_BG).pack(side="left", padx=(6, 0))
    self._exec_stat_var = tk.StringVar(value="")
    tk.Label(head, textvariable=self._exec_stat_var, font=(FONT_MONO, 9),
             fg=MUTED, bg=HEAD_BG).pack(side="right", padx=10)
    tk.Frame(outer, bg=RULE, height=1).grid(row=0, column=0, sticky="sew")

    # ── 節點執行表 ────────────────────────────────────────────────────────
    tree_wrap = tk.Frame(outer, bg=SURFACE)
    tree_wrap.grid(row=1, column=0, sticky="nsew")
    self._exec_tree = make_tree(
        tree_wrap,
        [("no", "#", 38, "center"), ("node", "節點", 240, "w"),
         ("type", "類型", 90, "w"), ("state", "狀態", 78, "center"),
         ("elapsed", "耗時", 64, "e"), ("detail", "摘要", 300, "w")],
        height=6)
    for tag, color in state._TAG_COLOR.items():
        self._exec_tree.tag_configure(tag, foreground=color)
    sb = attach_scroll(self._exec_tree, tree_wrap)
    self._exec_tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")

    # ── 訊息 / 原始日誌 ───────────────────────────────────────────────────
    nb = ttk.Notebook(outer, style=NOTEBOOK)
    nb.grid(row=2, column=0, sticky="nsew", padx=0, pady=(1, 0))

    msg_wrap = tk.Frame(nb, bg=SURFACE)
    self._exec_msg = tk.Text(msg_wrap, height=5, font=(FONT_CJK, 9), wrap="word",
                             bg=SURFACE, fg=FG, relief="flat", bd=0,
                             highlightthickness=0, padx=10, pady=6,
                             state="disabled")
    msg_sb = ttk.Scrollbar(msg_wrap, orient="vertical",
                           command=self._exec_msg.yview,
                           style="App.Vertical.TScrollbar")
    self._exec_msg.configure(yscrollcommand=msg_sb.set)
    self._exec_msg.pack(side="left", fill="both", expand=True)
    msg_sb.pack(side="right", fill="y")
    for tag, color in {"ok": ST_OK, "fail": ST_FAIL, "step": ACCENT,
                       "muted": MUTED}.items():
        self._exec_msg.tag_configure(tag, foreground=color)
    nb.add(msg_wrap, text="訊息")

    raw_wrap = tk.Frame(nb, bg=SURFACE)
    self._log_box = tk.Text(raw_wrap, height=5, font=(FONT_MONO, 8), wrap="none",
                            bg=SURFACE, fg=MUTED, relief="flat", bd=0,
                            highlightthickness=0, padx=10, pady=6,
                            state="disabled")
    raw_sb = ttk.Scrollbar(raw_wrap, orient="vertical",
                           command=self._log_box.yview,
                           style="App.Vertical.TScrollbar")
    self._log_box.configure(yscrollcommand=raw_sb.set)
    self._log_box.pack(side="left", fill="both", expand=True)
    raw_sb.pack(side="right", fill="y")
    for tag, color in {"success": ST_OK, "error": ST_FAIL, "step": ACCENT}.items():
        self._log_box.tag_configure(tag, foreground=color)
    nb.add(raw_wrap, text="原始日誌")
    self._exec_notebook = nb

    self._exec_panel = outer
    self._exec_rows: list[str] = []      # Treeview iid，索引＝節點序號-1
    self._exec_states: list[str] = []    # 與 _exec_rows 對齊的狀態
    self._exec_started: list[float] = []  # 每列進入時間（monotonic）
    self._exec_current: int | None = None
    self._exec_begin_at = 0.0
    _show_placeholder(self)


def _show_placeholder(self) -> None:
    """空表時放一行說明——一大片空白列會讓人以為元件壞了。"""
    tree = getattr(self, "_exec_tree", None)
    if tree is None:
        return
    for iid in tree.get_children():
        tree.delete(iid)
    tree.tag_configure("placeholder", foreground=MUTED)
    tree.insert("", "end", tags=("placeholder",), values=(
        "", "尚未開始 — 執行後這裡會逐列顯示節點、狀態與耗時", "", "", "", ""))


def log(self, text: str, kind: str = "muted") -> None:  # noqa: D401
    """寫一行訊息到「訊息」分頁（kind: ok／fail／step／muted）。"""
    box = getattr(self, "_exec_msg", None)
    if box is None:
        return
    box.configure(state="normal")
    box.insert("end", text + "\n", kind)
    box.see("end")
    box.configure(state="disabled")


def raw(self, text: str, tag: str = "") -> None:  # noqa: D401
    """寫一行到「原始日誌」分頁（保留既有純文字輸出的完整軌跡）。"""
    box = getattr(self, "_log_box", None)
    if box is None:
        return
    box.configure(state="normal")
    box.insert("end", text + "\n", tag)
    box.see("end")
    box.configure(state="disabled")


def clear_all(self) -> None:  # noqa: D401
    """清空表格與兩個文字分頁（開新一輪或使用者按清除時）。"""
    tree = getattr(self, "_exec_tree", None)
    if tree is not None:
        for iid in tree.get_children():
            tree.delete(iid)
    self._exec_rows = []
    self._exec_states = []
    self._exec_started = []
    self._exec_current = None
    self._exec_begin_at = 0.0
    self._exec_title_var.set("尚未開始")
    self._exec_stat_var.set("")
    for attr in ("_exec_msg", "_log_box"):
        box = getattr(self, attr, None)
        if box is not None:
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.configure(state="disabled")
    _show_placeholder(self)


def attach_exec_methods(cls) -> None:
    cls._build_exec_panel = build_exec_panel
    cls.exec_begin_plan = state.begin_plan
    cls.exec_enter = state.enter
    cls.exec_mark = state.mark
    cls.exec_fail_current = state.fail_current
    cls.exec_finish = state.finish
    cls.exec_log = log
    cls.exec_raw = raw
    cls.exec_clear = clear_all
