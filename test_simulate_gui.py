# -*- coding: utf-8 -*-
"""模擬使用者操作，檢查 GUI 各個 Tab 與按鈕的正確性。"""
from __future__ import annotations
import sys
from pathlib import Path

# 同 real_flow_gui.py：先加 src/ 再 import
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import tkinter as tk
from unittest import mock

# Mock arcpy（若不存在）與 arcgis 以避開 GIS 依賴
for _mname in ("arcpy", "arcgis"):
    if _mname not in sys.modules:
        sys.modules[_mname] = mock.MagicMock()

from real_flow_gui_main import SmokeTestGUI  # noqa: E402
from gui_handlers import validate_inputs       # noqa: E402

root = tk.Tk()
root.withdraw()

gui = SmokeTestGUI(root)
root.deiconify()
root.update_idletasks()


def _visible(frame):
    try:
        info = frame.pack_info()
        return info.get("in") is not None
    except Exception:
        return False


def section(title: str) -> None:
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


# ── STEP 1 ──────────────────────────────────────────────────────────────────
section("STEP 1：初始狀態（自然語言 Tab）")
print(f"  _current_tab          = {getattr(gui, '_current_tab', None)!r}")
print(f"  _input_area_frame 可見 = {_visible(getattr(gui, '_input_area_frame', None))}")
print(f"  _task_frame        可見 = {_visible(getattr(gui, '_task_frame', None))}")
print(f"  _handbook_tab      可見 = {_visible(getattr(gui, '_handbook_tab', None))}")
print(f"  _custom_tab        可見 = {_visible(getattr(gui, '_custom_tab', None))}")
tab_btns = getattr(gui, "_tab_btns", [])
print(f"  _tab_btns 數量        = {len(tab_btns)}")
for btn in tab_btns:
    label = btn.cget("text") or getattr(btn, "_tab", "?")
    st = btn.cget("state")
    print(f"    [{label!r}] state={st!r}")

# ── STEP 2 ──────────────────────────────────────────────────────────────────
section("STEP 2：切換到「手冊工作流」Tab")
gui._switch_tab("handbook")
root.update_idletasks()

print(f"  _current_tab = {getattr(gui, '_current_tab', None)!r}")
print(f"  _input_area_frame 可見 = {_visible(getattr(gui, '_input_area_frame', None))}")
print(f"  _task_frame        可見 = {_visible(getattr(gui, '_task_frame', None))}")
print(f"  _handbook_tab    可見 = {_visible(getattr(gui, '_handbook_tab', None))}")
print(f"  _custom_tab      可見 = {_visible(getattr(gui, '_custom_tab', None))}")

cards = getattr(gui, "_workflow_cards", [])
print(f"  _workflow_cards 數量   = {len(cards)}")
for i, card in enumerate(cards[:5]):
    try:
        # 卡片結構：top_bar(Canvas) + content(Frame)；標題在 content 裡
        content = next((w for w in card.winfo_children()
                        if isinstance(w, tk.Frame)), None)
        if content:
            lbl = next((w for w in content.winfo_children()
                        if isinstance(w, tk.Label)), None)
            title = lbl.cget("text") if lbl else "?"
        else:
            title = "?"
    except Exception:
        title = "?"
    print(f"    [{i}] {title!r}")
if len(cards) > 5:
    print(f"    ... 其餘共 {len(cards) - 5} 張")

if cards:
    c0 = cards[0]
    children = list(c0.winfo_children())
    print(f"  第一張卡片子 widget 數量 = {len(children)}")
    for j, ch in enumerate(children[:6]):
        try:
            wtype = type(ch).__name__
            wtxt = ch.cget("text")
        except Exception:
            wtype = "?"
            wtxt = "?"
        print(f"    [{j}] {wtype:20s} text={wtxt!r}")

# ── STEP 3 ──────────────────────────────────────────────────────────────────
section("STEP 3：切換到「新增工作流」Tab")
gui._switch_tab("custom")
root.update_idletasks()
print(f"  _current_tab = {getattr(gui, '_current_tab', None)!r}")
print(f"  _custom_tab      可見 = {_visible(getattr(gui, '_custom_tab', None))}")
print(f"  _handbook_tab  可見 = {_visible(getattr(gui, '_handbook_tab', None))}")
print(f"  _task_frame    可見 = {_visible(getattr(gui, '_task_frame', None))}")

# ── STEP 4 ──────────────────────────────────────────────────────────────────
section("STEP 4：切回「自然語言」Tab")
gui._switch_tab("task")
root.update_idletasks()
print(f"  _current_tab = {getattr(gui, '_current_tab', None)!r}")
print(f"  _input_area_frame 可見 = {_visible(getattr(gui, '_input_area_frame', None))}")
print(f"  _task_frame        可見 = {_visible(getattr(gui, '_task_frame', None))}")
print(f"  _handbook_tab    可見 = {_visible(getattr(gui, '_handbook_tab', None))}")
print(f"  _custom_tab      可見 = {_visible(getattr(gui, '_custom_tab', None))}")

# ── STEP 5 ──────────────────────────────────────────────────────────────────
section("STEP 5：validate_inputs 測試")
gui._project_path_var = mock.Mock(**{"get.return_value": ""})
gui._image_var        = mock.Mock(**{"get.return_value": ""})
gui._output_var       = mock.Mock(**{"get.return_value": ""})
gui._data_sources     = []
gui._desc_box         = mock.Mock(**{"get.return_value": ""})

gui._current_tab = "task"; gui._selected_task_id = ""
err = validate_inputs(gui)
print(f"  [自然語言] 無任務            → {'✓' if err else '✗'} {err!r}")

gui._current_tab = "handbook"; gui._selected_workflow_id = ""
err = validate_inputs(gui)
print(f"  [手冊]     無工作流          → {'✓' if err else '✗'} {err!r}")

gui._current_tab = "handbook"; gui._selected_workflow_id = "wf_import_data"
err = validate_inputs(gui)
print(f"  [手冊]     有工作流          → {'✓' if not err else '✗'} {err!r}")

# ── STEP 6 ──────────────────────────────────────────────────────────────────
section("STEP 6：選取第一張工作流卡片")
gui._switch_tab("handbook")
root.update_idletasks()
cards2 = getattr(gui, "_workflow_cards", [])
print(f"  卡片數量 = {len(cards2)}")
if cards2:
    cards2[0].event_generate("<Button-1>")
    root.update_idletasks()
    sel = getattr(gui, "_selected_workflow_id", None)
    print(f"  選定 ID = {sel!r}")
    gui._selected_workflow_id = sel or ""
    err = validate_inputs(gui)
    print(f"  驗證    = {'✓ 通過' if not err else f'✗ {err}'}")
else:
    print("  ✗ 無卡片！")

# ── STEP 7 ──────────────────────────────────────────────────────────────────
section("STEP 7：檢查所有按鈕 state")
for btn in getattr(gui, "_tab_btns", []):
    st = btn.cget("state")
    label = btn.cget("text") or getattr(btn, "_tab", "?")
    print(f"  Tab [{label!r}] state={st!r}")

run_btn = getattr(gui, "_btn_run", None)
print(f"  _btn_run      state = {run_btn.cget('state')!r}" if run_btn else "  ✗ _btn_run 不存在")
clear_btn = getattr(gui, "_btn_clear", None)
print(f"  _btn_clear    state = {clear_btn.cget('state')!r}" if clear_btn else "  ✗ _btn_clear 不存在")
demo_btn = getattr(gui, "_btn_demo", None)
print(f"  _btn_demo     state = {demo_btn.cget('state')!r}" if demo_btn else "  ✗ _btn_demo 不存在")

# 檢查各卡片上的執行按鈕（按鈕在 content Frame 內，需遞迴查找）
if cards2:
    print("  卡片執行按鈕：")
    def _find_btn(widget):
        for w in widget.winfo_children():
            if isinstance(w, tk.Button) and "執行" in w.cget("text"):
                return w
            found = _find_btn(w)
            if found:
                return found
        return None
    for i, card in enumerate(cards2[:3]):
        run_btn = _find_btn(card)
        print(f"    卡片[{i}] {'▶ 執行按鈕存在' if run_btn else '找不到執行按鈕'}")

# ── 總結 ────────────────────────────────────────────────────────────────────
section("總結")
print("  請確認：")
print("  [STEP 2] 手冊 Tab 後 _input_area_frame 應不可見")
print("  [STEP 2] _handbook_tab 應可見，且 _workflow_cards 有資料")
print("  [STEP 4] 切回自然語言後 _input_area_frame 應重新可見")
print("  [STEP 6] 選卡後 _selected_workflow_id 應非空")
print("  [STEP 7] 所有按鈕 state 應為 normal")

root.destroy()
print("\ndone.")
