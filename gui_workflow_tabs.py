# -*- coding: utf-8 -*-
"""工作流 Tab 版面佈局：手冊工作流頁。"""
import os
import tkinter as tk

from arcgis_automation.workflow.presets import get_builtin_workflows
from arcgis_automation.workflow import service as workflow_service
from arcgis_automation.workflow.node_types import NODE_TYPE_INFO

from gui_workflow_models import WorkflowCard
from gui_widgets import browse_project
from gui_theme import (
    FONT_CJK as _F_CJK, FONT_MONO as _F_MONO,
    ACCENT as _ACC, BG as _BG, BORDER as _BDR, FG as _FG,
    LIGHT as _LIT, MUTED as _MUT, RECESS as _RECESS, RULE as _RULE,
)


def build_handbook_tab(self) -> None:  # noqa: D401
    tab = tk.Frame(self._container, bg=_BG)

    # 說明橫幅：執行模式必須由使用者明確選擇，避免留空路徑誤進 mock。
    banner = tk.Label(
        tab,
        text=("選一個工作流卡片後按「▶ 執行」，進度與結果會顯示在下方「執行狀態」。\n"
              "請先選擇執行模式；真實模式需要 .mxd／.aprx，離線示範不會操作 ArcGIS。"),
        font=(_F_CJK, 9), fg=_MUT, bg=_LIT, justify="left", anchor="w",
        padx=12, pady=8)
    banner.pack(fill="x", padx=16, pady=(6, 2))

    def _wrap_banner(_e=None) -> None:
        banner.configure(wraplength=max(200, banner.winfo_width() - 24))
    banner.bind("<Configure>", _wrap_banner)

    mode = tk.Frame(tab, bg=_BG)
    mode.pack(fill="x", padx=16, pady=(4, 0))
    tk.Label(mode, text="執行模式：", width=16, anchor="w",
             font=(_F_CJK, 9, "bold"), fg=_MUT, bg=_BG).pack(side="left")
    self._wf_mode_var = tk.StringVar(value="real")  # type: ignore[attr-defined]
    for value, label in (("real", "真實 ArcGIS"), ("demo", "離線示範")):
        tk.Radiobutton(mode, text=label, variable=self._wf_mode_var, value=value,
                       font=(_F_CJK, 9), fg=_FG, bg=_BG,
                       activebackground=_BG, activeforeground=_ACC,
                       selectcolor=_LIT, anchor="w", cursor="hand2").pack(side="left", padx=(4, 12))

    # ArcGIS 專案欄位：真實模式必填；離線示範忽略此欄位。
    proj = tk.Frame(tab, bg=_BG)
    proj.pack(fill="x", padx=16, pady=(2, 2))
    tk.Label(proj, text="ArcGIS 專案（真實模式必填）：", width=24, anchor="w",
             font=(_F_CJK, 9, "bold"), fg=_MUT, bg=_BG).pack(side="left")
    self._wf_project_path_var = tk.StringVar()  # type: ignore[attr-defined]
    slot = tk.Frame(proj, bg=_RECESS, highlightthickness=1, highlightbackground=_RULE)
    slot.pack(side="left", fill="x", expand=True, padx=(6, 0), pady=3)
    tk.Entry(slot, textvariable=self._wf_project_path_var, font=(_F_CJK, 10),
             fg=_FG, bg=_RECESS, relief="flat", bd=0, highlightthickness=0
             ).pack(side="left", fill="x", expand=True, padx=8, pady=6)
    tk.Button(slot, text="瀏覽…",
              command=lambda: browse_project(self._wf_project_path_var, self._root),
              font=(_F_CJK, 9, "bold"), fg=_ACC, bg=_RECESS, relief="flat",
              cursor="hand2", bd=0, activebackground=_RECESS
              ).pack(side="right", padx=(0, 6))

    cat_bar = tk.Frame(tab, bg=_BG)
    cat_bar.pack(fill="x", padx=16, pady=(4, 4))
    tk.Label(cat_bar, text="類別篩選：",
             font=(_F_CJK, 9), fg=_MUT, bg=_BG).pack(side="left")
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

    user_wfs = workflow_service.list_user_workflows()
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
    # 模式由使用者明確選擇；不再以空白路徑隱式切換 mock。
    path_var = getattr(self, "_wf_project_path_var", None)
    path = path_var.get().strip() if path_var is not None else ""
    real = getattr(self, "_wf_mode_var", None) is None or self._wf_mode_var.get() == "real"
    if real:
        from tkinter import messagebox
        if not path.lower().endswith((".mxd", ".aprx")):
            messagebox.showwarning("專案路徑格式不對",
                                   "ArcGIS 專案必須是 .mxd 或 .aprx 檔案：\n" + path)
            return
        if not os.path.isfile(path):
            messagebox.showwarning("找不到專案檔",
                                   "找不到這個專案檔，請確認路徑：\n" + path
                                   + "\n請切換執行模式為「離線示範」才能不使用 ArcGIS。")
            return
    else:
        # 離線示範：mock 不會真的用到這個路徑，給暫存示範路徑避免空字串炸掉。
        import tempfile
        path = os.path.join(tempfile.gettempdir(), "arcgis_wf_demo", "demo.mxd")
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
    # 捲到「執行狀態」log，否則進度顯示在卡片下方被壓住，使用者看不到跑了什麼
    # （2026-09-28：使用者回報「不知道執行了什麼」）。
    log_frame = getattr(self, "_log_frame", None)
    if log_frame is not None and hasattr(self, "_scroll_to"):
        self._scroll_to(log_frame)
    # UI 更新交給 _run_workflow_bg（主執行緒建佇列＋輪詢器），worker 執行緒不碰 Tk。
    self._run_workflow_bg(wf, path, real=real)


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
