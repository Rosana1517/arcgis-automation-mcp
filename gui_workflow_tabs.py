# -*- coding: utf-8 -*-
"""工作流頁：清單（Treeview）＋ 節點預覽 ＋ 執行控制。

2026-10-30 第二次重設計。舊版是 3 欄的 Canvas 卡片牆（每張卡 150px 高、
自繪按鈕與點擊區），工作流一多就要捲很久，而且卡片上的「▶ 執行」是
canvas 座標命中測試——點偏一格就沒反應。新版改成**主從式清單**：

    左：工作流清單（Treeview，可排序欄寬、鍵盤上下選取）
    右：選中工作流的節點順序預覽（執行前就能看到會跑哪幾步）
    下：執行模式、專案路徑、執行／刪除按鈕

模式隔離契約（`tests/test_gui_workflow_mode.py` 逐字掃描本檔）：
執行模式必須由使用者明確選擇，不得用「路徑空白」隱式切換成 mock。
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

from arcgis_automation.workflow import service as workflow_service
from arcgis_automation.workflow.node_types import NODE_TYPE_INFO
from arcgis_automation.workflow.presets import get_builtin_workflows

from gui_style import action_button, attach_scroll, card, make_tree
from gui_theme import (
    ACCENT, BG, FG, FONT_CJK, FONT_MONO, HEAD_BG, MUTED, RULE, SURFACE,
)
from gui_widgets import browse_project, visible_mode_check

_CAT_LABEL = {"llm": "AI 規劃", "data_input": "資料匯入", "geoprocessing": "地理處理",
              "editing": "編輯操作", "display": "圖層顯示", "layout": "版面輸出",
              "utility": "工具節點", "agent": "專家驗證"}
_CAT_ORDER = {"llm": 0, "data_input": 1, "geoprocessing": 2, "editing": 3,
              "display": 4, "layout": 5, "utility": 6, "agent": 7}


def build_handbook_tab(self) -> None:  # noqa: D401
    """建立工作流頁（主區內容，只建一次）。"""
    page = tk.Frame(self._main_area, bg=BG)
    self._handbook_tab = page

    # ── 上方：模式與專案 ─────────────────────────────────────────────────
    cfg = tk.Frame(page, bg=BG)
    cfg.pack(fill="x", padx=12, pady=(10, 6))
    cfg_card = card(cfg, "執行設定")
    cfg_card.pack(fill="x")
    cfg_body = cfg_card.body

    mode_row = tk.Frame(cfg_body, bg=SURFACE)
    mode_row.pack(fill="x")
    tk.Label(mode_row, text="執行模式", font=(FONT_CJK, 9), fg=MUTED,
             bg=SURFACE, width=10, anchor="w").pack(side="left")
    self._wf_mode_var = tk.StringVar(value="real")  # type: ignore[attr-defined]
    for value, label in (("real", "真實 ArcGIS"), ("demo", "離線示範")):
        tk.Radiobutton(mode_row, text=label, variable=self._wf_mode_var,
                       value=value, font=(FONT_CJK, 9), fg=FG, bg=SURFACE,
                       activebackground=SURFACE, activeforeground=ACCENT,
                       selectcolor="#FFFFFF", anchor="w", cursor="hand2",
                       highlightthickness=0, bd=0
                       ).pack(side="left", padx=(0, 14))

    # 可見模式：QGIS Desktop 視窗會真的出現在畫面上（可用性判斷在服務層）
    vis_row = tk.Frame(cfg_body, bg=SURFACE)
    vis_row.pack(fill="x", pady=(4, 0))
    self._wf_visible_var, self._wf_visible_chk, self._wf_save_var = visible_mode_check(vis_row)

    proj_row = tk.Frame(cfg_body, bg=SURFACE)
    proj_row.pack(fill="x", pady=(6, 0))
    # 標籤刻意不寫「ArcGIS 專案」：同一個欄位在可見模式要的是 QGIS 的 .qgs。
    tk.Label(proj_row, text="專案檔", font=(FONT_CJK, 9), fg=MUTED,
             bg=SURFACE, width=10, anchor="w").pack(side="left")
    self._wf_project_path_var = tk.StringVar()  # type: ignore[attr-defined]
    slot = tk.Frame(proj_row, bg=SURFACE, highlightthickness=1,
                    highlightbackground="#B8BEC6")
    slot.pack(side="left", fill="x", expand=True)
    tk.Entry(slot, textvariable=self._wf_project_path_var, font=(FONT_CJK, 10),
             fg=FG, bg=SURFACE, relief="flat", bd=0, highlightthickness=0
             ).pack(side="left", fill="x", expand=True, padx=7, pady=5)
    tk.Button(slot, text="瀏覽…",
              command=lambda: browse_project(self._wf_project_path_var, self._root),
              font=(FONT_CJK, 9), fg=ACCENT, bg=SURFACE, relief="flat",
              cursor="hand2", bd=0, highlightthickness=0,
              activebackground=SURFACE).pack(side="right", padx=(0, 4))

    # ── 中間：清單 ｜ 節點預覽 ───────────────────────────────────────────
    split = tk.Frame(page, bg=BG)
    split.pack(fill="both", expand=True, padx=12)

    left = tk.Frame(split, bg=BG)
    left.pack(side="left", fill="both", expand=True)
    lb_card = card(left, "工作流清單")
    lb_card.pack(fill="both", expand=True)
    lb = lb_card.body
    self._wf_tree = make_tree(
        lb, [("name", "名稱", 240, "w"), ("nodes", "節點", 54, "center"),
             ("src", "來源", 60, "center")], height=7)
    wf_sb = attach_scroll(self._wf_tree, lb)
    self._wf_tree.pack(side="left", fill="both", expand=True)
    wf_sb.pack(side="right", fill="y")
    self._wf_tree.bind("<<TreeviewSelect>>", lambda _e: _on_wf_tree_select(self))

    right = tk.Frame(split, bg=BG, width=300)
    right.pack(side="left", fill="both", padx=(8, 0))
    right.pack_propagate(False)
    nb_card = card(right, "節點順序", "執行時由上往下")
    nb_card.pack(fill="both", expand=True)
    nb = nb_card.body
    # 說明先 pack 到底部，Treeview 才會佔滿上方剩餘空間（同容器混用 side 會亂）
    self._wf_desc_var = tk.StringVar(value="尚未選擇工作流")
    tk.Label(nb, textvariable=self._wf_desc_var, font=(FONT_CJK, 8), fg=MUTED,
             bg=SURFACE, anchor="w", justify="left", wraplength=272
             ).pack(side="bottom", fill="x", pady=(6, 0))
    self._wf_nodes_tree = make_tree(
        nb, [("no", "#", 34, "center"), ("node", "節點", 180, "w"),
             ("cat", "類別", 80, "w")], height=7)
    n_sb = attach_scroll(self._wf_nodes_tree, nb)
    self._wf_nodes_tree.pack(side="left", fill="both", expand=True)
    n_sb.pack(side="right", fill="y")

    # ── 下方：動作列 ─────────────────────────────────────────────────────
    actions = tk.Frame(page, bg=BG)
    actions.pack(fill="x", padx=12, pady=(8, 10))
    self._btn_wf_run = action_button(actions, "▶  執行選中工作流",
                                     self._run_selected_workflow,
                                     kind="primary", bold=True, font_size=10,
                                     padx=18, pady=7)
    self._btn_wf_run.pack(side="left")
    self._btn_wf_delete = action_button(actions, "刪除", lambda: _delete_selected(self),
                                        kind="danger", padx=14, pady=7)
    self._btn_wf_delete.pack(side="left", padx=(8, 0))

    tk.Label(actions, text="類別篩選", font=(FONT_CJK, 9), fg=MUTED,
             bg=BG).pack(side="left", padx=(16, 4))
    self._cat_filter_var = tk.StringVar(value="全部")  # type: ignore[attr-defined]
    cats = ["全部"] + sorted(
        {NODE_TYPE_INFO.get(n, {}).get("category", "other") for n in NODE_TYPE_INFO},
        key=lambda c: _CAT_ORDER.get(c, 99))
    combo = ttk.Combobox(actions, textvariable=self._cat_filter_var,
                         values=[_CAT_LABEL.get(c, c) for c in cats],
                         state="readonly", width=12, font=(FONT_CJK, 9))
    combo.pack(side="left")
    combo.bind("<<ComboboxSelected>>", lambda _e: self._load_workflow_cards())
    self._cat_combo = combo
    self._cat_keys = cats

    self._workflow_cards = []  # type: ignore[attr-defined]  # 相容舊屬性
    self._selected_workflow_id = None  # type: ignore[attr-defined]
    self._load_workflow_cards()


def _all_workflows() -> list:
    """使用者自存的工作流在前，內建手冊在後（同名 id 以使用者版為準）。"""
    user = workflow_service.list_user_workflows()
    user_ids = {w.id for w in user}
    return list(user) + [w for w in get_builtin_workflows() if w.id not in user_ids]


def load_workflow_cards(self) -> None:  # noqa: D401
    """重新載入工作流清單（名稱沿用舊介面，內容已改為 Treeview）。"""
    tree = getattr(self, "_wf_tree", None)
    if tree is None:
        return
    for iid in tree.get_children():
        tree.delete(iid)
    self._wf_items = {}
    builtin_ids = {w.id for w in get_builtin_workflows()}
    label = self._cat_filter_var.get() if hasattr(self, "_cat_filter_var") else "全部"
    key = label
    if label != "全部":
        for k, v in _CAT_LABEL.items():
            if v == label:
                key = k
                break
    shown = 0
    for i, wf in enumerate(_all_workflows()):
        if key != "全部" and not any(
                NODE_TYPE_INFO.get(n.type, {}).get("category") == key
                for n in wf.nodes):
            continue
        iid = tree.insert("", "end", values=(
            wf.name, len(wf.nodes), "手冊" if wf.id in builtin_ids else "自訂"),
            tags=("odd",) if shown % 2 else ())
        self._wf_items[iid] = wf
        shown += 1
    if shown == 0:
        tree.insert("", "end", values=("（此類別沒有工作流）", "", ""))
    if getattr(self, "_selected_workflow_id", None):
        select_workflow(self, self._selected_workflow_id)


def _on_wf_tree_select(self) -> None:
    sel = self._wf_tree.selection()
    if not sel:
        return
    wf = getattr(self, "_wf_items", {}).get(sel[0])
    if wf is not None:
        select_workflow(self, wf.id)


def select_workflow(self, wf_id: str) -> None:  # noqa: D401
    """選取工作流：同步 Treeview 選取、節點預覽與狀態列。"""
    self._selected_workflow_id = wf_id  # type: ignore[attr-defined]
    wf = get_workflow(self, wf_id)
    if wf is None:
        return
    for iid, item in getattr(self, "_wf_items", {}).items():
        if item.id == wf_id and self._wf_tree.selection() != (iid,):
            self._wf_tree.selection_set(iid)
            self._wf_tree.see(iid)
            break
    tree = self._wf_nodes_tree
    for iid in tree.get_children():
        tree.delete(iid)
    for i, node in enumerate(wf.nodes):
        cat = NODE_TYPE_INFO.get(node.type, {}).get("category", "")
        tree.insert("", "end", values=(
            i + 1, node.label or node.type, _CAT_LABEL.get(cat, cat)),
            tags=("odd",) if i % 2 else ())
    desc = wf.description or "（無說明）"
    self._wf_desc_var.set("%s ｜ %d 節點 · %d 連接\n%s"
                          % (wf.name, len(wf.nodes), len(wf.edges), desc))
    if hasattr(self, "_status_var"):
        self._status_var.set("已選擇工作流：%s（%d 個節點）"
                             % (wf.name, len(wf.nodes)))


def _delete_selected(self) -> None:
    wf_id = getattr(self, "_selected_workflow_id", None)
    if not wf_id:
        messagebox.showwarning("請先選工作流", "請在清單中選一個工作流。")
        return
    if wf_id.startswith("_builtin_"):
        messagebox.showinfo("無法刪除", "內建手冊工作流不可刪除。")
        return
    if not messagebox.askyesno("確認刪除", "確定要刪除工作流「%s」？" % wf_id):
        return
    delete_user_workflow(self, wf_id)


def run_selected_workflow(self) -> None:  # noqa: D401
    wf_id = getattr(self, "_selected_workflow_id", None)
    if not wf_id:
        messagebox.showwarning("請先選工作流", "請在上方的清單中選一個工作流。")
        return
    # 模式由使用者明確選擇；不以空白路徑隱式切換 mock。
    path_var = getattr(self, "_wf_project_path_var", None)
    path = path_var.get().strip() if path_var is not None else ""
    real = getattr(self, "_wf_mode_var", None) is None or self._wf_mode_var.get() == "real"
    visible_var = getattr(self, "_wf_visible_var", None)
    visible = bool(visible_var is not None and visible_var.get())
    save_var = getattr(self, "_wf_save_var", None)
    save = bool(save_var is not None and save_var.get())
    # 可見模式走 QGIS：專案欄填 .qgs／.qgz 就載入它，留空則開空白專案。
    # 格式與存在性由服務層驗（錯誤會進執行日誌），這裡不重複一套判斷。
    if real and not visible:
        if not path.lower().endswith((".mxd", ".aprx")):
            messagebox.showwarning("專案路徑格式不對",
                                   "ArcGIS 專案必須是 .mxd 或 .aprx 檔案：\n" + path)
            return
        if not os.path.isfile(path):
            messagebox.showwarning("找不到專案檔",
                                   "找不到這個專案檔，請確認路徑：\n" + path
                                   + "\n請切換執行模式為「離線示範」才能不使用 ArcGIS。")
            return
    elif not real:
        import tempfile
        path = os.path.join(tempfile.gettempdir(), "arcgis_wf_demo", "demo.mxd")
    wf = get_workflow(self, wf_id)
    if wf is None:
        messagebox.showerror("找不到工作流", "工作流「" + wf_id + "」不存在。")
        return
    self._wf_running = True  # type: ignore[attr-defined]
    self._btn_wf_run.configure(state="disabled", text="執行中…請稍候")
    self._run_workflow_bg(wf, path, real=real, visible=visible, save_project=save)


def get_workflow(self, wf_id: str):  # noqa: D401
    for wf in get_builtin_workflows():
        if wf.id == wf_id:
            return wf
    return workflow_service.load_user_workflow(wf_id)


def delete_user_workflow(self, wf_id: str) -> None:  # noqa: D401
    if wf_id.startswith("_builtin_"):
        return
    if workflow_service.delete_user_workflow(wf_id):
        self._selected_workflow_id = None  # type: ignore[attr-defined]
        load_workflow_cards(self)
        if hasattr(self, "_status_var"):
            self._status_var.set("已刪除工作流：" + wf_id)


__all__ = ["build_handbook_tab", "load_workflow_cards", "select_workflow",
           "run_selected_workflow", "get_workflow", "delete_user_workflow",
           "HEAD_BG", "RULE", "FONT_MONO"]
