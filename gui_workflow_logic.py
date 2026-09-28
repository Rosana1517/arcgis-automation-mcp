# -*- coding: utf-8 -*-
"""工作流 Tab 版面佈局：新增工作流頁與執行邏輯。"""
import json
import re
import tkinter as tk
from tkinter import filedialog, messagebox

from arcgis_automation.workflow.models import Workflow, WorkflowNode, WorkflowEdge
from arcgis_automation.workflow.store import WorkflowStore
from gui_workflow_form import add_edge_row, add_node_row, remove_node_row
from gui_theme import (
    ACCENT as _ACC, BG as _BG, BORDER as _BDR, DARK as _DARK, FG as _FG,
    LIGHT as _LIT, MUTED as _MUT, RUST as _RUST, SURFACE as _SURFACE,
)


def build_custom_tab(self) -> None:  # noqa: D401
    tab = tk.Frame(self._container, bg=_BG)

    meta = tk.Frame(tab, bg=_BG)
    meta.pack(fill="x", padx=16, pady=(4, 4))
    tk.Label(meta, text="基本資訊",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG, anchor="w"
             ).pack(anchor="w")

    def _meta_row(label, var, width_hint=14):
        fr = tk.Frame(meta, bg=_BG)
        fr.pack(fill="x", pady=3)
        tk.Label(fr, text=label, width=width_hint, anchor="w",
                 font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG
                 ).pack(side="left")
        ent = tk.Entry(fr, textvariable=var,
                       font=("Courier New", 10), bg=_SURFACE, fg=_FG,
                       relief="solid", bd=1, highlightthickness=0)
        ent.pack(side="left", fill="x", expand=True, padx=(6, 4))
        return ent

    self._cw_id_var = tk.StringVar()
    self._cw_name_var = tk.StringVar()
    self._cw_desc_var = tk.StringVar()
    self._cw_id_entry = _meta_row("ID（英文/數字/底線）", self._cw_id_var, 18)
    self._cw_name_entry = _meta_row("名稱", self._cw_name_var, 18)
    fr_desc = tk.Frame(meta, bg=_BG)
    fr_desc.pack(fill="x", pady=3)
    tk.Label(fr_desc, text="說明", width=18, anchor="w",
             font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG
             ).pack(side="left")
    self._cw_desc_entry = tk.Entry(fr_desc, textvariable=self._cw_desc_var,
                                   font=("Microsoft JhengHei", 9),
                                   bg=_SURFACE, fg=_FG,
                                   relief="solid", bd=1, highlightthickness=0)
    self._cw_desc_entry.pack(side="left", fill="x", expand=True, padx=(6, 4))

    tk.Canvas(tab, height=1, bg=_BDR, highlightthickness=0, bd=0
              ).pack(fill="x", pady=(10, 0))

    node_hdr = tk.Frame(tab, bg=_BG)
    node_hdr.pack(fill="x", padx=16, pady=(10, 4))
    tk.Label(node_hdr, text="節點",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG, anchor="w"
             ).pack(side="left")
    tk.Button(node_hdr, text="\u23ea  新增節點",
              command=lambda: add_node_row(self),
              font=("Microsoft JhengHei", 9), fg=_ACC, bg=_LIT, relief="flat",
              cursor="hand2", bd=1, highlightthickness=1,
              highlightbackground=_BDR
              ).pack(side="right", padx=(8, 0))

    self._nodes_frame = tk.Frame(tab, bg=_BG)
    self._nodes_frame.pack(fill="both", expand=True, padx=16, pady=4)

    edge_hdr = tk.Frame(tab, bg=_BG)
    edge_hdr.pack(fill="x", padx=16, pady=(10, 4))
    tk.Label(edge_hdr, text="連接（節點間的執行順序）",
             font=("Georgia", 10, "bold"), fg=_ACC, bg=_BG, anchor="w"
             ).pack(side="left")
    tk.Button(edge_hdr, text="\u23ea  新增連接",
              command=lambda: on_add_edge_clicked(self),
              font=("Microsoft JhengHei", 9), fg=_ACC, bg=_LIT, relief="flat",
              cursor="hand2", bd=1, highlightthickness=1,
              highlightbackground=_BDR
              ).pack(side="right", padx=(8, 0))

    self._edges_frame = tk.Frame(tab, bg=_BG)
    self._edges_frame.pack(fill="x", padx=16, pady=4)

    btn_row = tk.Frame(tab, bg=_BG)
    btn_row.pack(fill="x", padx=16, pady=(12, 16))
    tk.Button(btn_row, text="\U0001f4be  儲存工作流",
              command=lambda: on_save_custom_clicked(self),
              font=("Georgia", 11, "bold"), fg="#ffffff", bg=_ACC,
              relief="flat", padx=20, pady=6, cursor="hand2",
              activebackground=_DARK, activeforeground="#ffffff"
              ).pack(side="left")
    tk.Button(btn_row, text="\U0001f4c2  載入已儲存的工作流",
              command=lambda: on_load_custom_clicked(self),
              font=("Microsoft JhengHei", 9), fg=_ACC, bg=_LIT, relief="flat",
              padx=12, pady=5, cursor="hand2",
              activebackground=_ACC, activeforeground="#ffffff"
              ).pack(side="left", padx=(10, 0))
    tk.Button(btn_row, text="清除表單",
              command=lambda: clear_custom_form(self),
              font=("Microsoft JhengHei", 9), fg=_RUST, bg=_SURFACE,
              relief="solid", bd=1, cursor="hand2",
              highlightthickness=1, highlightbackground=_BDR
              ).pack(side="right")

    self._init_note = tk.Label(tab,
                               text="請填寫上方基本資訊後，新增節點與連接，最後點擊「儲存工作流」。",
                               font=("Microsoft JhengHei", 9), fg=_MUT, bg=_BG)
    self._init_note.pack(pady=20)

    self._cw_nodes = []  # type: ignore[attr-defined]
    self._cw_edges = []  # type: ignore[attr-defined]
    self._custom_tab = tab  # type: ignore[attr-defined]


def on_add_node_clicked(self) -> None:  # noqa: D401
    add_node_row(self)


def on_remove_node_clicked(self) -> None:  # noqa: D401
    if self._cw_nodes:  # type: ignore[attr-defined]
        last = self._cw_nodes[-1]
        last["frame"].destroy()
        self._cw_nodes.pop()  # type: ignore[attr-defined]


def on_add_edge_clicked(self) -> None:  # noqa: D401
    node_ids = [n["id_var"].get() for n in self._cw_nodes]  # type: ignore[attr-defined]
    if len(node_ids) < 2:
        messagebox.showwarning("提醒", "請先新增至少兩個節點，才能建立連接。")
        return
    add_edge_row(self)


def on_remove_edge_clicked(self) -> None:  # noqa: D401
    if self._cw_edges:
        self._cw_edges[-1]["frame"].destroy()
        self._cw_edges.pop()  # type: ignore[attr-defined]


def on_save_custom_clicked(self) -> None:  # noqa: D401
    wf_id = self._cw_id_var.get().strip()
    wf_name = self._cw_name_var.get().strip()
    wf_desc = self._cw_desc_var.get().strip()
    if not wf_id or not wf_name:
        messagebox.showwarning("请填写", "請填寫工作流 ID 與名稱。")
        return
    if not re.match(r"^[a-zA-Z0-9_\-]+$", wf_id):
        messagebox.showwarning("ID 格式錯誤",
                               "ID 只允許英文字母、數字、底線與連字號。")
        return

    nodes = []
    for item in self._cw_nodes:  # type: ignore[attr-defined]
        nid = item["id_var"].get().strip()
        ntype = item["type_var"].get()
        nlabel = item["label_var"].get().strip()
        params_json = item["params_form"].get_params_json()
        if not nid:
            continue
        try:
            params = json.loads(params_json) if params_json else {}
        except Exception:
            params = {}
        nodes.append(WorkflowNode(id=nid, type=ntype, label=nlabel, params=params))

    edges = []
    for item in self._cw_edges:  # type: ignore[attr-defined]
        src = item["src_var"].get()
        tgt = item["tgt_var"].get()
        if src and tgt and src != tgt:
            edges.append(WorkflowEdge(id="e_" + str(len(edges) + 1),
                                      source=src, target=tgt))

    wf = Workflow(id=wf_id, name=wf_name, description=wf_desc,
                  nodes=nodes, edges=edges, version=1)
    try:
        WorkflowStore().save(wf)
        messagebox.showinfo("儲存成功", "工作流「" + wf_name + "」已儲存。")
        clear_custom_form(self)
    except ValueError as exc:
        messagebox.showerror("儲存失敗", str(exc))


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
    self._init_note.pack(pady=20)
