# -*- coding: utf-8 -*-
"""`verify_status_report` 渲染層測試（FINDING-004，2026-10-30）。

`verify_status.py` 是 AGENTS.md R3 指定的唯一狀態真相來源，原本恰好 300 行、
零行餘裕——下一個人加一行就撞 `tests/test_file_size_limit.py` 的 300 行硬上限。
本檔守住兩件事：

1. 渲染層留在獨立模組裡，且**行為不變**（渲染文字不得回流到主腳本）。
2. 排除清單是單一真相來源：`precommit_gate` 與 `verify_status_report` 必須是
   同一個物件，而不是兩份「宣稱一致」的人工副本。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

import verify_status_report as vsr

ROOT = Path(__file__).resolve().parent.parent


def _load_precommit_gate():
    """`scripts/` 不在 pytest 的 pythonpath 裡，用路徑直接載入。"""
    path = ROOT / "scripts" / "precommit_gate.py"
    spec = importlib.util.spec_from_file_location("_precommit_gate_probe", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _kwargs(**over):
    base = dict(
        ts="2026-10-30 10:00:00",
        gp={"status": "NOT_PROBED"},
        full={"cmd": "pytest -q", "failed": 0, "passed": 1429, "skipped": 3,
              "deselected": 11, "failed_ids": [], "raw": ""},
        exe={"cmd": "pytest tests/test_dist_exe_smoke.py", "failed": 0, "passed": 8},
        flaky=[],
        full_cls={"deterministic": [], "flaky": []},
        parse_failed=False,
        excluded=True,
    )
    base.update(over)
    return base


def test_render_is_pure():
    """純函式：同樣輸入必得同樣輸出（渲染不得有隱藏狀態）。"""
    kw = _kwargs()
    assert vsr.render_markdown(**kw) == vsr.render_markdown(**kw)


def test_deselected_zero_raises_the_red_flag():
    """排除項沒生效＝marker 打錯字或 pytest 崩在收集階段，必須標紅。"""
    md = vsr.render_markdown(**_kwargs(full={"cmd": "pytest -q", "failed": 0,
                                             "passed": 0, "skipped": 0,
                                             "deselected": 0, "failed_ids": [],
                                             "raw": ""}))
    assert "🔴" in md
    assert "排除项没有生效" in md


def test_deselected_nonzero_has_no_red_flag():
    md = vsr.render_markdown(**_kwargs())
    assert "排除项没有生效" not in md
    assert "实际 deselected：11" in md


def test_deterministic_failures_are_listed():
    md = vsr.render_markdown(**_kwargs(
        full={"cmd": "pytest -q", "failed": 2, "passed": 10, "skipped": 0,
              "deselected": 11, "failed_ids": ["tests/a.py::x"], "raw": ""},
        full_cls={"deterministic": ["tests/a.py::x"], "flaky": []}))
    assert "🔴" in md
    assert "tests/a.py::x" in md


def test_parse_failure_is_not_rendered_as_zero_failures():
    """B-1 不變式：解析失敗不得渲染成「0 失敗」。"""
    md = vsr.render_markdown(**_kwargs(parse_failed=True))
    assert "宣判不可信" in md
    assert "🟢 确定性失败：0" not in md


def test_exe_guard_red_is_labelled_expected_not_regression():
    """EXE 護欄紅是預期（AGENTS.md R6），措辭不得被讀成回歸。"""
    md = vsr.render_markdown(**_kwargs(exe={"cmd": "pytest dist", "failed": 2,
                                            "passed": 6}))
    assert "预期" in md
    assert "不是回归" in md


def test_full_mode_states_that_nothing_was_excluded():
    md = vsr.render_markdown(**_kwargs(excluded=False))
    assert "全集" in md
    assert "会驱动真机 GP" in md


def test_gp_section_never_claims_a_fix():
    """GP 響應性只能報「當下狀態」，不得出現「已修復／已解決／自愈」的宣稱。

    判定用語意而非字串：渲染文字裡這三個詞只允許出現在**否定語境**
    （例如「永不使用…等詞」「不代表代碼已修復」）。逐行檢查：只要某一行
    出現禁用詞，那一行必須同時帶否定詞，否則就是違規宣稱。
    """
    md = vsr.render_markdown(**_kwargs(gp={"status": "STUCK", "reason": "timeout"}))
    assert "STUCK" in md
    banned = ("已修复", "已解決", "已解决", "自愈")
    negations = ("永不", "不代表", "不得")
    offenders = [
        ln for ln in md.splitlines()
        if any(b in ln for b in banned) and not any(n in ln for n in negations)
    ]
    assert not offenders, "以下行把 GP 瞬態寫成了已修復的宣稱：\n" + "\n".join(offenders)


def test_excluded_markers_have_a_single_source_of_truth():
    """precommit_gate 與 verify_status_report 必須是同一份清單，不是兩份副本。"""
    gate = _load_precommit_gate()
    assert gate.EXCLUDED_MARKERS is vsr.EXCLUDED_MARKERS
    assert vsr.EXCLUDED_MARKERS == ("realmachine", "gp", "dist_smoke")


def test_full_test_set_cmd_is_the_bare_pytest():
    """「測試全集」＝不帶路徑的 pytest；帶路徑會漏掉 124 項巢狀測試。"""
    assert vsr.FULL_TEST_SET_CMD == "pytest"


def test_markdown_rendering_does_not_return_to_verify_status():
    """渲染文字不得回流到 verify_status.py——它零餘裕的主因就是這段。"""
    src = (ROOT / "verify_status.py").read_text(encoding="utf-8")
    assert "状态快照（verify_status.py 生成" not in src
    assert "render_markdown" in src


def test_verify_status_keeps_headroom():
    """300 行是硬上限；verify_status.py 至少要留 20 行餘裕給下一個人。"""
    lines = len((ROOT / "verify_status.py").read_text(encoding="utf-8").splitlines())
    assert lines <= 280, f"verify_status.py 又有 {lines} 行，逼近 300 硬上限"


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__]))
