# -*- coding: utf-8 -*-
"""工作流節點/邊表單輔助函式。"""
import json
import tkinter as tk
import tkinter.scrolledtext as tkst
from typing import Any, Dict, List, Optional

from gui_workflow_models import make_node_type_options
from gui_theme import BG as _BG, FG as _FG, LIGHT as _LIT, MUTED as _MUT, RUST as _RUST, SURFACE as _SURFACE
from gui_theme import FONT_CJK as _F_CJK, FONT_MONO as _F_MONO
from arcgis_automation.workflow.node_types import NODE_TYPE_INFO

from gui_workflow_form_params import (
    _all_action_types,
    _field_label,
    _schema_keys,
)


class DynamicParamForm:
    """節點參數動態表單：下拉選單選動作 → 顯示相對應參數輸入欄位，
    並保留原始 JSON 編輯器作為進階備用。"""

    def __init__(self, parent: tk.Frame,
                 ntype_var: Optional[tk.StringVar] = None) -> None:
        self._parent = parent
        self._ntype_var = ntype_var if ntype_var is not None else tk.StringVar()
        self._mode_var = tk.StringVar(value="form")
        self._field_vars: dict[str, tk.StringVar] = {}
        self._param_frames: list[tk.Frame] = []
        self._json_frame: Optional[tk.Frame] = None
        self._json_text: Optional[tkst.ScrolledText] = None
        self._build_ui()

    # ── UI 建構 ────────────────────────────────────────────────

    def _build_ui(self) -> None:
        fr = self._parent
        fr.pack(fill="x", pady=(2, 0))

        top = tk.Frame(fr, bg=_BG)
        top.pack(fill="x")

        tk.Label(top, text="動作", font=("Microsoft JhengHei", 8),
                 fg=_MUT, bg=_BG).pack(side="left")

        opts = _all_action_types()
        vals = [o[0] for o in opts]
        self._ntype_cb = tk.OptionMenu(top, self._ntype_var, vals[0], *vals)
        self._ntype_cb.configure(font=("Microsoft JhengHei", 8),
                                  bg=_SURFACE, fg=_FG,
                                  activebackground=_LIT, activeforeground=_FG,
                                  width=16)
        self._ntype_cb.pack(side="left", padx=(2, 6))

        tk.Label(top, text="參數模式", font=("Microsoft JhengHei", 8),
                 fg=_MUT, bg=_BG).pack(side="left")
        tk.Radiobutton(top, text="表單", variable=self._mode_var, value="form",
                        font=("Microsoft JhengHei", 8), fg=_FG, bg=_BG,
                        selectcolor=_SURFACE,
                        command=self._toggle_mode).pack(side="left")
        tk.Radiobutton(top, text="JSON", variable=self._mode_var, value="json",
                        font=("Microsoft JhengHei", 8), fg=_FG, bg=_BG,
                        selectcolor=_SURFACE,
                        command=self._toggle_mode).pack(side="left", padx=(6, 0))

        self._ntype_var.trace_add("write", self._on_type_changed)
        self._build_param_fields()
        self._build_json_editor()
        self._show_mode("form")

    # ── 模式切換 ────────────────────────────────────────────────

    def _toggle_mode(self) -> None:
        self._show_mode(self._mode_var.get())

    def _show_mode(self, mode: str) -> None:
        if self._json_frame is not None:
            if mode == "form":
                self._json_frame.pack_forget()
            else:
                self._json_frame.pack(fill="x", pady=(4, 0))
        for pf in self._param_frames:
            if mode == "form":
                pf.pack(fill="x", pady=1)
            else:
                pf.pack_forget()

    # ── 動作類型變更 ─────────────────────────────────────────────

    def _on_type_changed(self, *_args: object) -> None:
        self._build_param_fields()
        if self._mode_var.get() == "form":
            self._show_mode("form")

    # ── 參數欄位 ────────────────────────────────────────────────

    def _build_param_fields(self) -> None:
        for pf in self._param_frames:
            pf.destroy()
        self._param_frames.clear()
        self._field_vars.clear()

        ntype = self._ntype_var.get()
        keys = _schema_keys(ntype)
        if not keys:
            return

        inner = tk.Frame(self._parent, bg=_BG)
        inner.pack(fill="x", pady=(2, 4))

        for key in keys:
            row = tk.Frame(inner, bg=_BG)
            row.pack(fill="x", pady=1)

            lbl = tk.Label(row, text=_field_label(key), font=("Microsoft JhengHei", 8),
                            fg=_MUT, bg=_BG, width=16, anchor="w")
            lbl.pack(side="left")

            var = tk.StringVar()
            ent = tk.Entry(row, textvariable=var, font=(_F_MONO, 8),
                            bg=_SURFACE, fg=_FG, relief="solid", bd=1,
                            highlightthickness=0)
            ent.pack(side="left", fill="x", expand=True, padx=(4, 0))

            self._field_vars[key] = var
            self._param_frames.append(row)

    # ── JSON 編輯器 ─────────────────────────────────────────────

    def _build_json_editor(self) -> None:
        self._json_frame = tk.Frame(self._parent, bg=_BG)
        self._json_frame.pack(fill="x", pady=(4, 0))
        tk.Label(self._json_frame, text="原始 JSON（進階）", font=("Microsoft JhengHei", 8),
                 fg=_MUT, bg=_BG).pack(anchor="w")
        self._json_text = tkst.ScrolledText(self._json_frame, height=4,
                                             font=(_F_MONO, 8),
                                             bg=_SURFACE, fg=_FG,
                                             relief="solid", bd=1,
                                             highlightthickness=0)
        self._json_text.pack(fill="x", pady=2)

    # ── 讀取 / 寫入 ─────────────────────────────────────────────

    def get_params_json(self) -> str:
        if self._mode_var.get() == "json" and self._json_text is not None:
            raw = self._json_text.get("1.0", "end-1c").strip()
            return raw if raw else "{}"
        params: dict[str, object] = {}
        ntype = self._ntype_var.get()
        keys = _schema_keys(ntype)
        for key in keys:
            val = self._field_vars.get(key)
            if val is not None:
                v = val.get().strip()
                if v:
                    params[key] = v
        return json.dumps(params, ensure_ascii=False)

    def set_node_data(self, node_data: Optional[dict]) -> None:
        nd = node_data or {}
        ntype = nd.get("type", "add_layer")
        self._ntype_var.set(ntype)
        raw_json = nd.get("params_json", "{}")
        try:
            params = json.loads(raw_json) if raw_json else {}
        except Exception:  # noqa: BLE001
            params = {}
        for key, var in self._field_vars.items():
            var.set(str(params.get(key, "")))
        if self._json_text is not None:
            self._json_text.delete("1.0", "end")
            self._json_text.insert("1.0", json.dumps(params, ensure_ascii=False, indent=2))


def add_node_row(self: Any, data: Optional[Dict[str, str]] = None) -> None:
    """在「新增工作流」Tab 的節點列表中新增一列。

    每個節點列包含：ID 欄位、類型下拉選單、標籤欄位、DynamicParamForm，以及刪除按鈕。
    """
    frame = tk.Frame(self._nodes_frame, bg=_BG)
    frame.pack(fill="x", pady=3)

    opts = make_node_type_options()
    type_vals = [o[0] for o in opts]

    id_var = tk.StringVar()
    default_type = "add_layer" if "add_layer" in type_vals else type_vals[0]
    type_var = tk.StringVar(value=default_type)
    label_var = tk.StringVar()

    tk.Label(frame, text="ID", font=("Microsoft JhengHei", 8),
             fg=_MUT, bg=_BG, width=6, anchor="w").pack(side="left")
    tk.Entry(frame, textvariable=id_var, font=(_F_MONO, 8),
             bg=_SURFACE, fg=_FG, relief="solid", bd=1,
             highlightthickness=0, width=14).pack(side="left", padx=(0, 4))

    tk.Label(frame, text="類型", font=("Microsoft JhengHei", 8),
             fg=_MUT, bg=_BG, width=6, anchor="w").pack(side="left")
    cb = tk.OptionMenu(frame, type_var, type_vals[0], *type_vals)
    cb.configure(font=("Microsoft JhengHei", 8), bg=_SURFACE, fg=_FG,
                 activebackground=_LIT, activeforeground=_FG, width=18)
    cb.pack(side="left", padx=(0, 4))

    tk.Label(frame, text="標籤", font=("Microsoft JhengHei", 8),
             fg=_MUT, bg=_BG, width=6, anchor="w").pack(side="left")
    tk.Entry(frame, textvariable=label_var, font=("Microsoft JhengHei", 8),
             bg=_SURFACE, fg=_FG, relief="solid", bd=1,
             highlightthickness=0, width=14).pack(side="left", padx=(0, 4))

    params_form = DynamicParamForm(frame, type_var)

    item: Dict[str, Any] = {
        "frame": frame,
        "id_var": id_var,
        "type_var": type_var,
        "label_var": label_var,
        "params_form": params_form,
    }
    tk.Button(frame, text="\u2715", font=("Microsoft JhengHei", 8),
              fg=_RUST, bg=_SURFACE, relief="solid", bd=1, cursor="hand2",
              command=lambda node_item=item: remove_node_row(self, node_item)).pack(
                  side="left", padx=(8, 0)
              )
    getattr(self, "_cw_nodes", []).append(item)  # type: ignore[attr-defined]
    if data:
        id_var.set(data.get("id", ""))
        type_var.set(data.get("type", "add_layer"))
        label_var.set(data.get("label", ""))
        params_form.set_node_data(data)


def add_edge_row(self: Any, data: Optional[Dict[str, str]] = None) -> None:
    """在「新增工作流」Tab 的連接列表中新增一列（來源 → 目標）。"""
    node_ids = [n["id_var"].get() for n in getattr(self, "_cw_nodes", [])]  # type: ignore[attr-defined]
    if len(node_ids) < 2:
        return

    frame = tk.Frame(self._edges_frame, bg=_BG)
    frame.pack(fill="x", pady=2)

    src_var = tk.StringVar()
    tgt_var = tk.StringVar()

    tk.Label(frame, text="來源", font=("Microsoft JhengHei", 8),
             fg=_MUT, bg=_BG, width=6, anchor="w").pack(side="left")
    src_cb = tk.OptionMenu(frame, src_var, *node_ids)
    src_cb.configure(font=("Microsoft JhengHei", 8), bg=_SURFACE, fg=_FG,
                     activebackground=_LIT, activeforeground=_FG, width=14)
    src_cb.pack(side="left", padx=(0, 4))

    tk.Label(frame, text="→", font=("Microsoft JhengHei", 8),
             fg=_MUT, bg=_BG).pack(side="left")

    tk.Label(frame, text="目標", font=("Microsoft JhengHei", 8),
             fg=_MUT, bg=_BG, width=6, anchor="w").pack(side="left")
    tgt_cb = tk.OptionMenu(frame, tgt_var, *node_ids)
    tgt_cb.configure(font=("Microsoft JhengHei", 8), bg=_SURFACE, fg=_FG,
                     activebackground=_LIT, activeforeground=_FG, width=14)
    tgt_cb.pack(side="left", padx=(0, 4))

    item: Dict[str, Any] = {"frame": frame, "src_var": src_var, "tgt_var": tgt_var}
    tk.Button(frame, text="\u2715", font=("Microsoft JhengHei", 8),
              fg=_RUST, bg=_SURFACE, relief="solid", bd=1, cursor="hand2",
              command=lambda edge_item=item: remove_edge_row(self, edge_item)
              ).pack(side="left", padx=(8, 0))
    getattr(self, "_cw_edges", []).append(item)  # type: ignore[attr-defined]
    if data:
        src_var.set(data.get("source", node_ids[0] if node_ids else ""))
        tgt_var.set(data.get("target", node_ids[-1] if len(node_ids) > 1 else ""))


def remove_node_row(self: Any, item: Optional[Dict[str, Any]] = None) -> None:
    """移除指定節點列；未指定時保留移除最後一列的相容行為。"""
    nodes: List[Dict[str, Any]] = getattr(self, "_cw_nodes", [])  # type: ignore[attr-defined]
    if nodes:
        target = item if item in nodes else nodes[-1]
        target["frame"].destroy()
        nodes.remove(target)


def remove_edge_row(self: Any, item: Optional[Dict[str, Any]] = None) -> None:
    """移除指定連接列；未指定時保留移除最後一列的相容行為。"""
    edges: List[Dict[str, Any]] = getattr(self, "_cw_edges", [])  # type: ignore[attr-defined]
    if edges:
        target = item if item in edges else edges[-1]
        target["frame"].destroy()
        edges.remove(target)
