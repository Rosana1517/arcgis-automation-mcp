# -*- coding: utf-8 -*-
"""任務清單（Listbox）與任務選取同步測試（2026-10-30 企業風改版）。

前身 test_gui_widgets_taskcard.py 測 _TaskCard 的 canvas 寬度同步；_TaskCard
已隨雙欄版面移除，任務選擇改為 Listbox。本檔鎖住新的同步契約：

  1. `_select_task(task_id)` 必須同步 Listbox 選取、說明文字與範例文字；
  2. `_clear_all()` 必須清掉 Listbox 選取與說明。

KF-009 的 Tk 可用性探測與瞬時 TclError 轉 skip 機制原封保留（那兩條是
測試設施的環境穩健性守門，與元件無關）。
"""
from __future__ import annotations

import tkinter as tk

import pytest

from arcgis_automation.gui_presets import TASKS

_TK_REASON = "此環境沒有可用的 Tk 顯示，略過 GUI 元件測試"


@pytest.fixture(scope="session")
def _tk_available():
    """Session 級 Tk 可用性探測（KF-009 根因 2）：不可用時全部一致 skip。"""
    try:
        probe = tk.Tk()
    except tk.TclError:
        return False
    probe.destroy()
    return True


def _create_root():
    """建立 headless Tk root；瞬時 TclError 轉 skip（KF-009 機制 4）。"""
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk 初始化瞬時失敗（KF-009 機制 4：負載下 ttk 腳本讀取失敗），略過 GUI 元件測試")
    r.withdraw()
    return r


@pytest.fixture
def root(_tk_available):
    if not _tk_available:
        pytest.skip(_TK_REASON)
    r = _create_root()
    yield r
    r.destroy()


@pytest.fixture
def app(root):
    """完整 SmokeTestGUI 實例（headless）：__init__ 不做環境探測，可安全建立。
    teardown 不做任何事——root 的銷毀統一由上層 root fixture 負責
    （destroy 會自動取消所有 pending after 回呼，避免雙重 destroy）。"""
    import real_flow_gui_main
    application = real_flow_gui_main.SmokeTestGUI(root)
    root.update_idletasks()
    yield application


def test_create_root_skips_on_transient_tclerror(monkeypatch):
    """KF-009 機制 4 迴歸：瞬時 TclError 必須轉 skip，不得成為 setup ERROR。"""
    import tkinter as tk

    def _raise(*_args, **_kwargs):
        raise tk.TclError("transient: couldn't read ttk/scale.tcl")

    monkeypatch.setattr(tk, "Tk", _raise)
    # outcome 例外會被 pytest 直接吃掉，必須手動 try/except（2026-10-15 實測）。
    try:
        _create_root()
    except pytest.skip.Exception:
        return
    raise AssertionError("transient TclError 必須轉為 skip（KF-009 機制 4）")


def test_task_list_shows_all_tasks(app):
    """清單必須列出全部任務、順序與 TASKS 一致（漏一項＝選不到該任務）。"""
    lb = app._task_listbox
    assert lb.size() == len(TASKS)
    for i, task in enumerate(TASKS):
        assert lb.get(i) == task["label"]


def test_select_task_syncs_listbox_and_desc(app):
    """_select_task 必須同步：Listbox 選取、說明文字、範例文字。"""
    target = TASKS[3]
    app._select_task(target["id"])
    sel = app._task_listbox.curselection()
    assert sel == (3,), f"Listbox 選取應為索引 3，實為 {sel}"
    assert app._selected_task_id == target["id"]
    assert app._task_desc_var.get() == target.get("desc", "")
    assert app._desc_box.get("1.0", "end").strip().startswith(
        target["example_text"][:12])


def test_select_task_rejection_restores_listbox(app, monkeypatch):
    """使用者拒絕換任務時，Listbox 選取必須還原回原任務（不能停在未同步狀態）。"""
    from tkinter import messagebox
    app._select_task(TASKS[0]["id"])
    # 讓描述框含「使用者自己打的內容」→ 觸發確認對話框
    app._desc_box.delete("1.0", "end")
    app._desc_box.insert("1.0", "我自己輸入的需求")
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: False)
    app._on_task_list_select.__self__  # 確認是綁定方法（存在性）
    # 模擬使用者點選第 5 項
    app._task_listbox.selection_clear(0, "end")
    app._task_listbox.selection_set(5)
    app._on_task_list_select()
    assert app._selected_task_id == TASKS[0]["id"], "拒絕後應保留原任務"
    assert app._task_listbox.curselection() == (0,), "拒絕後 Listbox 應還原到原任務"


def test_clear_all_clears_listbox(app):
    """_clear_all 必須清掉 Listbox 選取與說明文字。"""
    app._select_task(TASKS[2]["id"])
    assert app._task_listbox.curselection() == (2,)
    app._clear_all()
    assert not app._task_listbox.curselection()
    assert app._task_desc_var.get() == ""
    assert app._selected_task_id is None
