# -*- coding: utf-8 -*-
"""GUI 第二次重設計（2026-10-30）的元件與節點計畫契約。

這一輪不是調色而是換架構（Canvas 自繪 → ttk 原生元件、三段式骨架、獨立
執行監控窗格）。執行監控**狀態機**的契約另外放在 `test_gui_exec_state.py`
（純邏輯、不開 Tk）。本檔鎖住其餘三件事：

1. `card()` 必須回傳**外框**。曾回傳內容容器，導致呼叫端 pack 的是內層，
   整張白卡從未進入版面（截圖驗證才抓到，主區只剩底色）。
2. 工具列分頁切換只 pack／unpack，且選取態跟著換（重建頁面會丟輸入）；
   動作列必須先 pack，否則會被 expand 的卡片壓成 1px。
3. `ordered_node_plan` 的列數與實際 progress_callback 次數對得上——列數錯了
   結果就會標到錯的列上，使用者看到的是「別的節點失敗了」。
"""
from __future__ import annotations

import tkinter as tk

import pytest

_TK_REASON = "此環境沒有可用的 Tk 顯示，略過 GUI 元件測試"


@pytest.fixture(scope="session")
def _tk_available():
    try:
        probe = tk.Tk()
    except tk.TclError:
        return False
    probe.destroy()
    return True


def _create_root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk 初始化瞬時失敗（KF-009 機制 4），略過 GUI 元件測試")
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
    import real_flow_gui_main
    application = real_flow_gui_main.SmokeTestGUI(root)
    root.update_idletasks()
    yield application


# ── 版面契約 ────────────────────────────────────────────────────────────────


def test_card_returns_outer_frame_with_body(root):
    """`card()` 回外框、內容掛 `.body`——回錯會讓整張白卡不進版面。"""
    from gui_style import card

    outer = card(root, "標題")
    assert hasattr(outer, "body"), "card() 必須把內容容器掛在回傳值的 .body"
    assert outer.body.master is outer
    assert outer.body is not outer
    assert outer.cget("highlightthickness") == 1, "外框必須有 1px 邊框才看得見"


def test_switch_tab_packs_only_the_selected_page(app):
    app._switch_tab("handbook")
    assert app._task_page.winfo_manager() == ""
    assert app._handbook_tab.winfo_manager() == "pack"
    assert app._custom_tab.winfo_manager() == ""

    app._switch_tab("custom")
    assert app._handbook_tab.winfo_manager() == ""
    assert app._custom_tab.winfo_manager() == "pack"


def test_switch_tab_updates_toolbar_selection(app):
    from gui_theme import ACCENT, TOOLBAR_BG

    app._switch_tab("custom")
    active = {item["name"]: item["btn"] for item in app._tab_btns}
    assert active["custom"].cget("bg") == ACCENT
    assert active["task"].cget("bg") == TOOLBAR_BG


def test_switch_tab_ignores_unknown_name(app):
    app._switch_tab("handbook")
    app._switch_tab("no-such-page")
    assert app._current_tab == "handbook"
    assert app._handbook_tab.winfo_manager() == "pack"


def test_action_row_is_packed_before_the_expanding_card(app):
    """動作列必須先 pack（side=bottom）。晚 pack 會被 expand 的卡片壓成 1px，
    「開始執行」直接從畫面上消失——2026-10-30 截圖走查抓到。"""
    row = app._btn_run.master
    page = row.master
    assert app._btn_run.winfo_manager() == "pack"
    slaves = page.pack_slaves()
    assert slaves.index(row) == 0, "動作列必須是頁面上第一個 pack 的子元件"


def test_nav_sidebar_keeps_agent_box_visible(app):
    """導覽欄的 AI 人格區塊必須留在版面內（曾被任務清單推出畫面外）。"""
    nav = app._task_listbox.master.master
    assert app._agent_frame.winfo_manager() == "grid"
    assert app._agent_frame.master is nav
    # 清單吃掉剩餘高度、AI 人格釘在下方：row1 必須有 weight
    assert nav.grid_rowconfigure(1)["weight"] == 1


# ── 執行監控面板（真實 widget）──────────────────────────────────────────────


def test_exec_panel_has_all_columns_and_tabs(app):
    assert tuple(app._exec_tree.cget("columns")) == (
        "no", "node", "type", "state", "elapsed", "detail")
    assert app._exec_notebook.index("end") == 2  # 訊息 / 原始日誌


def test_exec_begin_plan_fills_table_in_real_widget(app):
    plan = [{"label": "讀取", "type": "資料匯入"}, {"label": "緩衝", "type": "地理處理"}]
    app.exec_begin_plan(plan, "單元測試")
    children = app._exec_tree.get_children()
    assert len(children) == 2
    assert app._exec_tree.item(children[0], "values")[1] == "讀取"
    assert app._exec_title_var.get() == "單元測試"


def test_exec_clear_restores_placeholder(app):
    app.exec_begin_plan([{"label": "讀取", "type": ""}], "單元測試")
    app.exec_clear()
    rows = app._exec_tree.get_children()
    assert len(rows) == 1, "空表必須留一行說明，否則一大片空白像元件壞了"
    assert "尚未開始" in app._exec_tree.item(rows[0], "values")[1]
    assert app._exec_title_var.get() == "尚未開始"


# ── 節點計畫與執行順序的一致性 ──────────────────────────────────────────────


def _builtin_workflows():
    from arcgis_automation.workflow.presets import get_builtin_workflows
    return get_builtin_workflows()


def test_plan_covers_every_node_once():
    """列數必須等於節點數、id 不重不漏——少一列就會有結果標不到。"""
    from arcgis_automation.workflow.service import ordered_node_plan

    for wf in _builtin_workflows():
        plan = ordered_node_plan(wf)
        assert len(plan) == len(wf.nodes), "%s：計畫列數與節點數不符" % wf.id
        assert len({p["id"] for p in plan}) == len(plan), "%s：計畫有重複節點" % wf.id
        assert {p["id"] for p in plan} == {n.id for n in wf.nodes}, \
            "%s：計畫漏掉節點" % wf.id


def test_plan_order_matches_progress_callback_order():
    """計畫順序必須與 executor 的 progress_callback 完全一致。

    做法是拿離線示範真跑一遍（全 mock、不碰 ArcGIS、不呼叫 LLM），把回呼的
    label 依序記下來跟計畫比對。批次節點（batch_loop）的下游子節點只回報
    彙總結果，回呼次數會少於列數，所以只要求「不多於」。
    """
    from arcgis_automation.workflow.service import ordered_node_plan, run_workflow

    for wf in _builtin_workflows():
        labels = [p["label"] for p in ordered_node_plan(wf)]
        seen: list[str] = []
        run_workflow(wf, "C:/tmp/plan_check.mxd", real=False,
                     progress_callback=lambda _d, _t, label, _r: seen.append(label))
        assert len(seen) <= len(labels), "%s：回呼次數多於計畫列數" % wf.id
        assert seen == labels[:len(seen)], "%s：回呼順序與計畫順序不一致" % wf.id
        has_batch = any(n.type == "batch_loop" for n in wf.nodes)
        if not has_batch:
            assert seen == labels, "%s：非批次工作流的回呼與計畫不一致" % wf.id
