# -*- coding: utf-8 -*-
"""SPEC 11 — real_flow_cli._on_results 結果摘要輸出測試。"""
from __future__ import annotations


import pytest

from real_flow_cli import _on_results
from real_flow_core import FlowOutcome


def _make_errors(severities: list[str]) -> list[dict]:
    return [
        {"step": i + 1, "severity": s, "error_type": f"Err{i}", "message": f"msg{i}", "hint": f"hint{i}"}
        for i, s in enumerate(severities)
    ]


def test_success_outcome_prints_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    _on_results(FlowOutcome.SUCCESS, [])
    captured = capsys.readouterr()
    assert captured.err == ""


def test_partial_outcome_prints_severity_sorted_summary(capsys: pytest.CaptureFixture[str]) -> None:
    errors = _make_errors(["SEV4", "SEV1", "SEV2"])
    _on_results(FlowOutcome.PARTIAL, errors)
    captured = capsys.readouterr()
    # _error_summary 按 severity 升冪排列 → SEV1 < SEV2 < SEV4
    lines = [line for line in captured.err.splitlines() if line.startswith(("🔴", "🟠", "🔵"))]
    assert len(lines) == 3
    assert "SEV1" in lines[0]
    assert "SEV2" in lines[1]
    assert "SEV4" in lines[2]
    # 應含所有 hint
    assert "hint0" in captured.err
    assert "hint1" in captured.err
    assert "hint2" in captured.err


def test_failed_outcome_prints_generic_message(capsys: pytest.CaptureFixture[str]) -> None:
    _on_results(FlowOutcome.FAILED, [])
    captured = capsys.readouterr()
    assert "流程完全失敗" in captured.err
