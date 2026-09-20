# -*- coding: utf-8 -*-
"""gui_handlers.py 之前完全零測試覆蓋。

2026-09-20 code review 抓到：_pending_errors 只在 PARTIAL 時被寫入，從沒被
清除過——連續跑兩次，第一次 PARTIAL（有錯誤）、第二次 SUCCESS，第二次的
成功對話框會錯誤地附上第一次殘留的錯誤摘要，讓使用者誤以為明明成功的這輪
其實有問題。這裡鎖住 reset_progress／_show_result 都會正確歸零這個狀態。
"""
from __future__ import annotations

from unittest import mock

from gui_handlers import _show_result, reset_progress
from real_flow_core import FlowOutcome


def _fake_root_gui():
    root = mock.Mock()
    root._step_label = mock.Mock()
    root._progress_bar = mock.Mock()
    root._progress_fill = mock.Mock()
    root._step_counter = mock.Mock()
    return root


def test_reset_progress_clears_pending_errors():
    root = _fake_root_gui()
    root._pending_errors = [{"step": 1, "severity": "SEV2", "error_type": "X", "message": "m", "hint": ""}]
    reset_progress(root)
    assert root._pending_errors is None


def test_show_result_clears_pending_errors_after_display():
    root = _fake_root_gui()
    root._pending_errors = [{"step": 1, "severity": "SEV2", "error_type": "X", "message": "m", "hint": ""}]
    with mock.patch("tkinter.messagebox.showinfo"):
        _show_result(root, FlowOutcome.PARTIAL)
    assert root._pending_errors is None


def test_second_success_run_does_not_leak_first_run_errors():
    """核心回歸案例：PARTIAL → reset_progress（開始下一輪）→ SUCCESS，
    第二次彈窗不該看到第一次的錯誤摘要。"""
    root = _fake_root_gui()
    root._pending_errors = [{"step": 1, "severity": "SEV1", "error_type": "LicensingError",
                              "message": "授權失敗", "hint": ""}]

    reset_progress(root)  # 使用者按下「開始執行」，新一輪開始

    captured_bodies = []
    with mock.patch("tkinter.messagebox.showinfo",
                     side_effect=lambda title, body: captured_bodies.append(body)):
        _show_result(root, FlowOutcome.SUCCESS)

    assert len(captured_bodies) == 1
    assert "授權失敗" not in captured_bodies[0]
    assert "錯誤摘要" not in captured_bodies[0]
