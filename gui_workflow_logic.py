# -*- coding: utf-8 -*-
"""新建工作流頁：基本資訊 ＋ 節點 ＋ 連接 ＋ 儲存／載入。

2026-10-30 第二次重設計：版面由「一整條灰底表單」改為**三張白卡分區**
（基本資訊／節點／連接），節點與連接各自放在限高的捲動區內——舊版節點
一多就把整頁往下推，儲存按鈕被推到視窗外。動作列固定在頁面底部。

保留的對外介面（gui_workflow.py 與 gui_workflow_form.py 依賴）：
`_cw_id_var`、`_cw_name_var`、`_cw_desc_var`、`_cw_nodes`、`_cw_edges`、
`_nodes_frame`、`_edges_frame`、`_init_note`、`_custom_tab`
"""
from __future__ import annotations

import json
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from arcgis_automation.workflow import service as workflow_service
from arcgis_automation.workflow.models import Workflow, WorkflowEdge, WorkflowNode
from gui_style import action_button, card, field_row
from gui_theme import (
    ACCENT, BG, BORDER, FG, FONT_CJK, FONT_MONO, HEAD_BG, LIGHT, MUTED,
    RULE, SURFACE,
)
from gui_workflow_form import add_edge_row, add_node_row


def build_custom_tab(self) -> None:  # noqa: D401
    """建立新建工作流頁（主區內容，只建一次）。"""
    page = tk.Frame(self._main_area, bg=BG)
    self._custom_tab = page

    # ── 底部動作列（先 pack 到 side="bottom"：否則節點區 expand 會把它擠出視窗）──
    actions = tk.Frame(page, bg=BG)
    actions.pack(side="bottom", fill="x", padx=12, pady=(8, 10))
    action_button(actions, "儲存工作流", lambda: on_save_custom_clicked(self),
                  kind="primary", bold=True, font_size=10, padx=18, pady=7
                  ).pack(side="left")
    action_button(actions, "載入 JSON…", lambda: on_load_custom_clicked(self),
                  kind="secondary", padx=14, pady=7).pack(side="left", padx=(8, 0))
    action_button(actions, "清除表單", lambda: clear_custom_form(self),
                  kind="danger", padx=14, pady=7).pack(side="right")

    # ── 上半區：基本資訊（左）＋ 連接（右）並排，把垂直空間留給節點清單 ──
    top = tk.Frame(page, bg=BG)
    top.pack(fill="x", padx=12, pady=(10, 6))

    edge_card = tk.Frame(top, bg=BG, width=330)
    edge_card.pack(side="right", fill="y", padx=(8, 0))
    edge_card.pack_propagate(False)
    edge_head = tk.Frame(edge_card, bg=BG)
    edge_head.pack(fill="x")
    tk.Label(edge_head, text="連接（執行順序）", font=(FONT_CJK, 9, "bold"),
             fg=FG, bg=BG).pack(side="left")
    action_button(edge_head, "＋ 新增", lambda: on_add_edge_clicked(self),
                  kind="ghost", padx=8, pady=2).pack(side="right")
    edge_outer = card(edge_card)
    edge_outer.pack(fill="both", expand=True, pady=(4, 0))
    edge_body = edge_outer.body
    self._edges_frame = _scroll_area(edge_body, height=84)

    meta_card = tk.Frame(top, bg=BG)
    meta_card.pack(side="left", fill="both", expand=True)
    meta_outer = card(meta_card, "基本資訊", "ID 只允許英文字母、數字、底線與連字號")
    meta_outer.pack(fill="both", expand=True)
    meta = meta_outer.body
    self._cw_id_var = tk.StringVar()
    self._cw_name_var = tk.StringVar()
    self._cw_desc_var = tk.StringVar()
    field_row(meta, "工作流 ID", self._cw_id_var, label_width=12)
    field_row(meta, "名稱", self._cw_name_var, label_width=12)
    field_row(meta, "說明", self._cw_desc_var, label_width=12)

    # ── 節點（吃掉剩餘高度，內部可捲動）────────────────────────────────
    node_card = tk.Frame(page, bg=BG)
    node_card.pack(fill="both", expand=True, padx=12)
    node_head = tk.Frame(node_card, bg=BG)
    node_head.pack(fill="x")
    tk.Label(node_head, text="節點", font=(FONT_CJK, 9, "bold"), fg=FG,
             bg=BG).pack(side="left")
    action_button(node_head, "＋ 新增節點", lambda: add_node_row(self),
                  kind="ghost", padx=10, pady=3).pack(side="right")
    node_outer = card(node_card)
    node_outer.pack(fill="both", expand=True, pady=(4, 0))
    node_body = node_outer.body
    self._nodes_frame = _scroll_area(node_body, height=150)

    self._init_note = tk.Label(
        page, text="填寫上方基本資訊後，新增節點與連接，最後按「儲存工作流」。",
        font=(FONT_CJK, 9), fg=MUTED, bg=BG)

    self._cw_nodes = []  # type: ignore[attr-defined]
    self._cw_edges = []  # type: ignore[attr-defined]


def _scroll_area(parent: tk.Misc, *, height: int) -> tk.Frame:
    """在固定高度內建立可垂直捲動的容器，回傳內層 Frame（子元件放這裡）。"""
    canvas = tk.Canvas(parent, bg=SURFACE, height=height, highlightthickness=0,
                       bd=0)
    sb = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview,
                       style="App.Vertical.TScrollbar")
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    inner = tk.Frame(canvas, bg=SURFACE)
    win = canvas.create_window((0, 0), window=inner, anchor="nw")

    def _on_inner(_e=None) -> None:
        canvas.configure(scrollregion=canvas.bbox("all"))
    def _on_canvas(event) -> None:
        canvas.itemconfigure(win, width=event.width)
    inner.bind("<Configure>", _on_inner)
    canvas.bind("<Configure>", _on_canvas)

    def _wheel(event) -> None:
        if isinstance(event.widget, (tk.Text, tk.Listbox)):
            return
        canvas.yview_scroll(int(-1 * (event.delta or 0) / 120) or
                            (-1 if event.num == 4 else 1), "units")
    canvas.bind("<MouseWheel>", _wheel)
    canvas.bind("<Button-4>", _wheel)
    canvas.bind("<Button-5>", _wheel)
    return inner


def on_add_edge_clicked(self) -> None:  # noqa: D401
    node_ids = [n["id_var"].get() for n in self._cw_nodes]  # type: ignore[attr-defined]
    if len(node_ids) < 2:
        messagebox.showwarning("提醒", "請先新增至少兩個節點，才能建立連接。")
        return
    add_edge_row(self)


def on_save_custom_clicked(self) -> None:  # noqa: D401
    wf_id = self._cw_id_var.get().strip()
    wf_name = self._cw_name_var.get().strip()
    wf_desc = self._cw_desc_var.get().strip()
    if not wf_id or not wf_name:
        messagebox.showwarning("請填寫", "請填寫工作流 ID 與名稱。")
        return
    if not re.match(r"^[a-zA-Z0-9_\-]+$", wf_id):
        messagebox.showwarning("ID 格式錯誤",
                               "ID 只允許英文字母、數字、底線與連字號。")
        return

    nodes = []
    for item in self._cw_nodes:  # type: ignore[attr-defined]
        nid = item["id_var"].get().strip()
        if not nid:
            continue
        params_json = item["params_form"].get_params_json()
        try:
            params = json.loads(params_json) if params_json else {}
        except Exception:  # noqa: BLE001 — JSON 壞掉時存空參數，不擋儲存
            params = {}
        nodes.append(WorkflowNode(id=nid, type=item["type_var"].get(),
                                  label=item["label_var"].get().strip(),
                                  params=params))

    edges = []
    for item in self._cw_edges:  # type: ignore[attr-defined]
        src, tgt = item["src_var"].get(), item["tgt_var"].get()
        if src and tgt and src != tgt:
            edges.append(WorkflowEdge(id="e_" + str(len(edges) + 1),
                                      source=src, target=tgt))

    wf = Workflow(id=wf_id, name=wf_name, description=wf_desc,
                  nodes=nodes, edges=edges, version=1)
    try:
        workflow_service.save_user_workflow(wf)
    except ValueError as exc:
        messagebox.showerror("儲存失敗", str(exc))
        return
    messagebox.showinfo("儲存成功", "工作流「" + wf_name + "」已儲存。")
    clear_custom_form(self)
    # 存完立刻讓工作流頁的清單看得到它（否則使用者以為沒存進去）
    if hasattr(self, "_load_workflow_cards"):
        self._load_workflow_cards()
    if hasattr(self, "_status_var"):
        self._status_var.set("已儲存工作流：%s（%d 個節點）" % (wf_name, len(nodes)))


def on_load_custom_clicked(self) -> None:  # noqa: D401
    path = filedialog.askopenfilename(
        parent=self._root,  # type: ignore[attr-defined]
        title="選擇要載入的工作流 JSON 檔案",
        filetypes=[("工作流 JSON", "*.json"), ("所有檔案", "*.*")])
    if not path:
        return
    try:
        data = json.loads(open(path, encoding="utf-8").read())
        wf = Workflow.from_dict(data)
        self._cw_id_var.set(wf.id)
        self._cw_name_var.set(wf.name)
        self._cw_desc_var.set(wf.description)
        for n in self._cw_nodes:  # type: ignore[attr-defined]
            n["frame"].destroy()
        for e in self._cw_edges:  # type: ignore[attr-defined]
            e["frame"].destroy()
        self._cw_nodes.clear()  # type: ignore[attr-defined]
        self._cw_edges.clear()  # type: ignore[attr-defined]
        for node in wf.nodes:
            add_node_row(self, {"id": node.id, "type": node.type,
                                "label": node.label,
                                "params_json": json.dumps(node.params,
                                                          ensure_ascii=False)})
        for edge in wf.edges:
            add_edge_row(self, {"source": edge.source, "target": edge.target})
        messagebox.showinfo("載入成功", "已載入工作流「" + wf.name + "」。")
    except Exception as exc:  # noqa: BLE001
        messagebox.showerror("載入失敗", "無法讀取工作流檔案：" + str(exc))


def clear_custom_form(self) -> None:  # noqa: D401
    self._cw_id_var.set("")
    self._cw_name_var.set("")
    self._cw_desc_var.set("")
    for n in self._cw_nodes:  # type: ignore[attr-defined]
        n["frame"].destroy()
    for e in self._cw_edges:  # type: ignore[attr-defined]
        e["frame"].destroy()
    self._cw_nodes.clear()  # type: ignore[attr-defined]
    self._cw_edges.clear()  # type: ignore[attr-defined]


__all__ = ["build_custom_tab", "on_add_edge_clicked", "on_save_custom_clicked",
           "on_load_custom_clicked", "clear_custom_form",
           "ACCENT", "BORDER", "FONT_MONO", "HEAD_BG", "LIGHT", "RULE"]
