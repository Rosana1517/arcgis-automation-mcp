# -*- coding: utf-8 -*-
"""工作流 Tab 版面佈局：手冊工作流頁。"""
import tkinter as tk

from arcgis_automation.workflow.presets import get_builtin_workflows
from arcgis_automation.workflow.store import WorkflowStore
from arcgis_automation.workflow.node_types import NODE_TYPE_INFO

from gui_workflow_models import WorkflowCard
from gui_theme import (
    ACCENT as _ACC, BG as _BG, BORDER as _BDR, FG as _FG,
    LIGHT as _LIT, MUTED as _MUT,
)


def build_handbook_tab(self) -> None:  # noqa: D401
    tab = tk.Frame(self._container, bg=_BG)

    cat_bar = tk.Frame(tab, bg=_BG)
    cat_bar.pack(fill="x", padx=16, pady=(4, 4))
    tk.Label(cat_bar, text="類別篩選：",
             font=("Georgia", 9), fg=_MUT, bg=_BG).pack(side="left")
    self._cat_filter_var = tk.StringVar(value="全部")  # type: ignore[attr-defined]
    order = {"llm": 0, "data_input": 1, "geoprocessing": 2,
             "editing": 3, "display": 4, "layout": 5, "utility": 6, "agent": 7}
    cats = ["全部"] + sorted(
        set(NODE_TYPE_INFO.get(n, {}).get("category", "other") for n in NODE_TYPE_INFO),
        key=lambda c: order.get(c, 99))
    for cat in cats:
        label = {"全部": "全部", "llm": "AI 規劃", "data_input": "資料匯入",
                 "geoprocessing": "地理處理", "editing": "編輯操作",
                 "display": "圖層顯示", "layout": "版面輸出",
                 "utility": "工具節點", "agent": "專家驗證"}.get(cat, cat)
        tk.Radiobutton(cat_bar, text=label, variable=self._cat_filter_var,
                       value=cat, font=("Microsoft JhengHei", 8), fg=_FG, bg=_BG,
                       activebackground=_BG, activeforeground=_ACC,
                       selectcolor=_LIT, anchor="w", cursor="hand2",
                       command=self._load_workflow_cards
                       ).pack(side="left", padx=(4, 0), pady=2)

    self._cards_frame = tk.Frame(tab, bg=_BG)
    self._cards_frame.pack(fill="both", expand=True, padx=16, pady=(8, 0))

    self._workflow_cards = []  # type: ignore[attr-defined]
    self._selected_workflow_id = None  # type: ignore[attr-defined]
    self._handbook_tab = tab  # type: ignore[attr-defined]
    self._load_workflow_cards()


def load_workflow_cards(self) -> None:  # noqa: D401
    for w in getattr(self, "_workflow_cards", []):
        w.destroy()
    self._workflow_cards = []  # type: ignore[attr-defined]

    store = WorkflowStore()
    user_wfs = store.list_all()
    builtin_ids = {w.id for w in get_builtin_workflows()}
    all_wfs = list(user_wfs) + [
        w for w in get_builtin_workflows() if w.id not in {u.id for u in user_wfs}]

    cat = getattr(self, "_cat_filter_var", tk.StringVar(value="全部")).get()
    if cat != "全部":
        filtered = []
        for wf in all_wfs:
            for node in wf.nodes:
                if NODE_TYPE_INFO.get(node.type, {}).get("category", "") == cat:
                    filtered.append(wf)
                    break
        all_wfs = filtered

    if not all_wfs:
        empty = tk.Label(self._cards_frame,
                         text="這個類別還沒有工作流。",
                         font=("Microsoft JhengHei", 10), fg=_MUT, bg=_BG)
        empty.pack(pady=40)
        return

    cols = 3
    for col in range(cols):
        self._cards_frame.grid_columnconfigure(col, weight=1, uniform="wf_card")

    for i, wf in enumerate(all_wfs):
        is_builtin = wf.id in builtin_ids
        card = WorkflowCard(self._cards_frame, wf, self._select_workflow,
                            self._run_selected_workflow, self._delete_user_workflow,
                            is_builtin)
        card.grid(row=i // cols, column=i % cols, sticky="nsew", padx=6, pady=6)
        self._workflow_cards.append(card)

    rows = (len(all_wfs) + cols - 1) // cols
    for r in range(rows):
        self._cards_frame.grid_rowconfigure(r, weight=1)


def select_workflow(self, wf_id: str) -> None:  # noqa: D401
    self._selected_workflow_id = wf_id  # type: ignore[attr-defined]
    for card in self._workflow_cards:  # type: ignore[attr-defined]
        card.set_selected(card._wf.id == wf_id)
    if hasattr(self, "_status_var"):
        wf = next((w for w in self._workflow_cards if w._wf.id == wf_id), None)
        if wf is not None:
            self._status_var.set("已選擇工作流：" + wf._wf.name + "（"
                                 + str(len(wf._wf.nodes)) + " 個節點）")


def run_selected_workflow(self) -> None:  # noqa: D401
    wf_id = getattr(self, "_selected_workflow_id", None)
    if not wf_id:
        from tkinter import messagebox
        messagebox.showwarning("請先選工作流", "請在上方的卡片中選一個工作流。")
        return
    project_path_var = getattr(self, "_project_path_var", None)
    if project_path_var is not None:
        path = project_path_var.get().strip()
    else:
        path = ""
    if not path:
        from tkinter import messagebox
        messagebox.showwarning("缺少專案路徑",
                               "請先在「專案地圖檔案」欄位填上路徑。")
        return
    wf = get_workflow(self, wf_id)
    if wf is None:
        from tkinter import messagebox
        messagebox.showerror("找不到工作流", "工作流「" + wf_id + "」不存在。")
        return
    self._wf_running = True  # type: ignore[attr-defined]
    if self._btn_run:
        self._btn_run.configure(state="disabled", text="執行中\u2026請稍候")
        self._btn_demo.configure(state="disabled")
        self._btn_clear.configure(state="disabled")
    self._log_box.configure(state="normal")
    self._log_box.delete("1.0", "end")
    self._log_box.configure(state="disabled")
    import threading
    from gui_workflow import run_workflow_bg
    threading.Thread(target=run_workflow_bg,
                     args=(self, wf, path), daemon=True).start()


def get_workflow(self, wf_id: str):  # noqa: D401
    for wf in get_builtin_workflows():
        if wf.id == wf_id:
            return wf
    return WorkflowStore().load(wf_id)


def delete_user_workflow(self, wf_id: str) -> None:  # noqa: D401
    if wf_id.startswith("_builtin_"):
        return
    if WorkflowStore().delete(wf_id):
        self._selected_workflow_id = None  # type: ignore[attr-defined]
        load_workflow_cards(self)
        if hasattr(self, "_status_var"):
            self._status_var.set("已刪除工作流：" + wf_id)
