# -*- coding: utf-8 -*-
"""自然語言頁：需求表單（左右兩欄，描述框吃滿右欄高度）。

2026-10-30 第二次重設計。版面邏輯與舊版完全不同：

| 舊版                                    | 新版                                       |
|-----------------------------------------|--------------------------------------------|
| 所有欄位垂直堆疊，靠外層 Canvas 捲動      | 左右兩欄，一屏看完不需捲動                  |
| 每個欄位各掛一個「▼ 提示」可展開說明      | 說明收斂成右欄底部單行摘要                  |
| 描述框在整頁最下方，被欄位推得很小        | 描述框在右欄、吃掉全部剩餘高度              |
| 執行狀態在捲動區底部，常看不到            | 執行監控是獨立窗格（見 gui_exec_panel）      |

保留的對外介面（其他檔案與測試依賴，不可改名）：
`_project_path_var`、`_image_var`、`_output_var`、`_sources_var`、
`_desc_box`、`_help_var`、`_data_sources`、`_btn_run`、`_btn_demo`、
`_btn_clear`、`_build_input_area`、`_rebuild_input_area`、`_refresh_sources`
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from arcgis_automation.gui_presets import TASKS
from gui_style import action_button, card, field_row
from gui_theme import (
    ACCENT, BG, BORDER, FG, FONT_CJK, HEAD_BG, LIGHT, MUTED, SURFACE,
)
from gui_widgets import (
    browse_data_source, browse_image, browse_output_dir, browse_project,
)

LEFT_WIDTH = 430


def build_task_page(self) -> None:  # noqa: D401
    """建立自然語言頁（主區內容，只建一次）。"""
    page = tk.Frame(self._main_area, bg=BG)
    self._task_page = page  # 由 _switch_tab 負責 pack／unpack

    # 模式橫幅（離線示範／正式執行時由 handler 設定變數；空白時自動收起）
    self._mode_banner_var = tk.StringVar(value="")
    self._mode_banner = tk.Label(page, textvariable=self._mode_banner_var,
                                 font=(FONT_CJK, 9), fg=ACCENT, bg=HEAD_BG,
                                 anchor="w", padx=10, pady=4)
    self._help_var = tk.StringVar()

    # 動作列先 pack 到底部：卡片用 expand=True 會吃光剩餘空間，
    # 後 pack 的按鈕列會被壓成 1px（2026-10-30 截圖走查抓到）。
    _build_action_row(self, page)

    body_card = card(page, "需求設定", "填好左側任務與此處參數後，按下方「開始執行」")
    body_card.pack(fill="both", expand=True)
    body = body_card.body
    body.grid_columnconfigure(0, weight=1)
    body.grid_rowconfigure(0, weight=1)

    self._build_input_area(body)

    def _sync_banner(*_args) -> None:
        text = self._mode_banner_var.get().strip()
        if text:
            self._mode_banner.pack(fill="x", pady=(0, 8), before=body_card)
        else:
            self._mode_banner.pack_forget()
    self._mode_banner_var.trace_add("write", _sync_banner)


def _build_action_row(self, parent: tk.Misc) -> None:  # noqa: D401
    """底部動作列：主動作在左，破壞性操作靠右。"""
    row = tk.Frame(parent, bg=BG)
    row.pack(side="bottom", fill="x", pady=(10, 10))
    self._btn_run = action_button(row, "▶  開始執行", self._on_run_clicked,
                                  kind="primary", bold=True, font_size=10,
                                  padx=20, pady=7)
    self._btn_run.pack(side="left")
    self._btn_demo = action_button(row, "先跑範例", self._run_demo,
                                   kind="secondary", padx=14, pady=7)
    self._btn_demo.pack(side="left", padx=(8, 0))
    action_button(row, "診斷包", self._create_diagnostics,
                  kind="ghost", padx=12, pady=7).pack(side="left", padx=(8, 0))
    self._btn_clear = action_button(row, "清除", self._clear_all,
                                    kind="danger", padx=14, pady=7)
    self._btn_clear.pack(side="right")


def _build_input_area(self, parent: tk.Misc) -> None:  # noqa: D401
    """建立（或重建）表單。parent 是卡片內容容器。

    左欄＝參數（專案／影像／輸出／資料來源），右欄＝需求描述（吃滿高度）。
    這樣描述框永遠有足夠空間，不會被欄位擠成一條線。
    """
    frame = tk.Frame(parent, bg=SURFACE)
    frame.grid(row=0, column=0, sticky="nsew")
    frame.grid_columnconfigure(0, weight=0, minsize=LEFT_WIDTH)
    frame.grid_columnconfigure(1, weight=1)
    frame.grid_rowconfigure(0, weight=1)
    self._input_area_frame = frame

    left = tk.Frame(frame, bg=SURFACE)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
    right = tk.Frame(frame, bg=SURFACE)
    right.grid(row=0, column=1, sticky="nsew")
    right.grid_columnconfigure(0, weight=1)
    right.grid_rowconfigure(1, weight=1)

    _build_left_fields(self, left)
    _build_desc_area(self, right)
    self._refresh_sources()


def _build_left_fields(self, left: tk.Frame) -> None:
    """左欄：專案、參考影像（按需）、輸出資料夾、資料來源。"""
    # 專案路徑
    self._project_path_var = tk.StringVar()
    self._project_hint_var = tk.StringVar(value="")
    self._project_path_var.trace_add("write", lambda *_: _on_path_changed(self))
    field_row(left, "專案地圖檔案", self._project_path_var,
              lambda _pw: browse_project(self._project_path_var, self._root),
              label_width=12)
    tk.Label(left, textvariable=self._project_hint_var, font=(FONT_CJK, 8),
             fg=ACCENT, bg=SURFACE, anchor="w").pack(fill="x", padx=(96, 0))

    # 參考影像（依任務顯示／隱藏）
    selected = next((t for t in TASKS
                     if t["id"] == getattr(self, "_selected_task_id", None)), None)
    self._image_var = tk.StringVar()
    self._image_row = None
    if selected is not None and selected.get("needs_image", False):
        self._image_row = field_row(left, "參考圖面影像", self._image_var,
                                    lambda _pw: browse_image(self._image_var,
                                                             self._root),
                                    label_width=12)

    # 輸出資料夾
    self._output_var = tk.StringVar()
    field_row(left, "輸出資料夾", self._output_var,
              lambda _pw: browse_output_dir(self._output_var, self._root),
              label_width=12)

    # 資料來源
    src_head = tk.Frame(left, bg=SURFACE)
    src_head.pack(fill="x", pady=(10, 2))
    tk.Label(src_head, text="資料來源檔案", font=(FONT_CJK, 9), fg=MUTED,
             bg=SURFACE, anchor="w").pack(side="left")
    self._sources_count_var = tk.StringVar(value="尚未加入")
    tk.Label(src_head, textvariable=self._sources_count_var, font=(FONT_CJK, 8),
             fg=MUTED, bg=SURFACE).pack(side="left", padx=(6, 0))
    action_button(src_head, "＋ 新增", lambda: _add_sources(self),
                  kind="ghost", padx=8, pady=1).pack(side="right")
    action_button(src_head, "清除", lambda: _clear_sources(self),
                  kind="danger", padx=8, pady=1).pack(side="right", padx=(0, 4))

    src_box = tk.Frame(left, bg=SURFACE, highlightthickness=1,
                       highlightbackground=BORDER)
    src_box.pack(fill="both", expand=True)
    self._sources_list = tk.Listbox(
        src_box, height=3, font=(FONT_CJK, 9), bg=SURFACE, fg=FG,
        selectbackground=LIGHT, selectforeground=FG, relief="flat", bd=0,
        highlightthickness=0, activestyle="none")
    src_sb = ttk.Scrollbar(src_box, orient="vertical",
                           command=self._sources_list.yview,
                           style="App.Vertical.TScrollbar")
    self._sources_list.configure(yscrollcommand=src_sb.set)
    self._sources_list.pack(side="left", fill="both", expand=True, padx=(4, 0),
                            pady=3)
    src_sb.pack(side="right", fill="y")
    self._sources_var = tk.StringVar(value="")  # 相容舊介面（純文字摘要）

    src_btns = tk.Frame(left, bg=SURFACE)
    src_btns.pack(fill="x", pady=(4, 0))
    action_button(src_btns, "－ 移除選取", lambda: _remove_source(self),
                  kind="ghost", padx=10, pady=2).pack(side="left")


def _build_desc_area(self, right: tk.Frame) -> None:
    """右欄：需求描述（吃滿高度）＋ 說明摘要。"""
    head = tk.Frame(right, bg=SURFACE)
    head.grid(row=0, column=0, sticky="ew", pady=(0, 4))
    tk.Label(head, text="需求描述", font=(FONT_CJK, 9, "bold"), fg=FG,
             bg=SURFACE, anchor="w").pack(side="left")
    tk.Label(head, text="用白話描述要做的處理即可", font=(FONT_CJK, 8),
             fg=MUTED, bg=SURFACE).pack(side="left", padx=(8, 0))

    desc_slot = tk.Frame(right, bg=SURFACE, highlightthickness=1,
                         highlightbackground=BORDER)
    desc_slot.grid(row=1, column=0, sticky="nsew")
    self._desc_box = tk.Text(desc_slot, height=6, font=(FONT_CJK, 10),
                             wrap="word", bg=SURFACE, fg=FG, relief="flat",
                             bd=0, highlightthickness=0, padx=9, pady=7,
                             insertbackground=ACCENT)
    desc_sb = ttk.Scrollbar(desc_slot, orient="vertical",
                            command=self._desc_box.yview,
                            style="App.Vertical.TScrollbar")
    self._desc_box.configure(yscrollcommand=desc_sb.set)
    self._desc_box.pack(side="left", fill="both", expand=True)
    desc_sb.pack(side="right", fill="y")

    tk.Label(right, textvariable=self._help_var, font=(FONT_CJK, 8), fg=MUTED,
             bg=SURFACE, anchor="w", justify="left",
             wraplength=480).grid(row=2, column=0, sticky="ew", pady=(8, 0))


def _rebuild_input_area(self) -> None:  # noqa: D401
    """依目前選取任務重建表單（例如影像欄位的顯示／隱藏）。"""
    if not hasattr(self, "_input_area_frame"):
        return
    master = self._input_area_frame.master
    self._input_area_frame.destroy()
    self._build_input_area(master)
    self._root.update_idletasks()


# ── 資料來源操作 ────────────────────────────────────────────────────────────


def _add_sources(self) -> None:
    browse_data_source(self._data_sources, self._root)
    self._refresh_sources()


def _remove_source(self) -> None:
    lb = getattr(self, "_sources_list", None)
    sel = lb.curselection() if lb is not None else ()
    if sel:
        for idx in sorted(sel, reverse=True):
            if 0 <= idx < len(self._data_sources):
                self._data_sources.pop(idx)
    elif self._data_sources:
        self._data_sources.pop()
    self._refresh_sources()


def _clear_sources(self) -> None:
    self._data_sources.clear()
    self._refresh_sources()


def _refresh_sources(self) -> None:
    """把 `_data_sources` 同步到 Listbox 與相容用的 StringVar。"""
    lb = getattr(self, "_sources_list", None)
    if lb is not None:
        lb.delete(0, "end")
        for path in self._data_sources:
            lb.insert("end", path)
    if hasattr(self, "_sources_count_var"):
        n = len(self._data_sources)
        self._sources_count_var.set(("%d 項" % n) if n else "尚未加入")
    if hasattr(self, "_sources_var"):
        self._sources_var.set("\n".join(self._data_sources))


def _on_path_changed(self) -> None:
    """專案路徑變動時更新提示（存在／將自動建立）。"""
    import os
    path = self._project_path_var.get().strip()
    hint = getattr(self, "_project_hint_var", None)
    if hint is None:
        return
    if not path:
        hint.set("")
    elif os.path.exists(path):
        hint.set("✓ 檔案已存在")
    else:
        hint.set("→ 將自動建立新專案（含父目錄）")


def attach_task_page_methods(cls) -> None:
    cls._build_task_page = build_task_page
    cls._build_input_area = _build_input_area
    cls._rebuild_input_area = _rebuild_input_area
    cls._refresh_sources = _refresh_sources
    cls._add_sources = _add_sources
    cls._remove_source = _remove_source
    cls._clear_sources = _clear_sources
