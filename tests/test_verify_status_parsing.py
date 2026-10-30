# -*- coding: utf-8 -*-
"""`verify_status.py` 的失敗解析回歸測試（獨立審查 B-1）。

背景：`_FAILED_RE` 曾漏了 `re.M`，於是 pytest 輸出中段的 `FAILED ...` 行一律
抓不到 → `failed_ids=[]` → 快照把任何真實回歸渲染成「確定性失敗：0」。這支
腳本是 AGENTS.md R3/R8 指定的唯一真相來源，它失準就等於所有宣判失準。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import verify_status  # noqa: E402

# pytest -q 的真實尾段形狀：FAILED 行在中間，摘要行在最後。
_REAL_OUTPUT = """\
.....................................                                    [100%]
=================================== FAILURES ===================================
__ test_a __
FAILED tests/test_alpha.py::test_a
FAILED tests/test_beta.py::test_b - AssertionError: boom
2 failed, 37 passed, 1 skipped in 12.34s
"""


def test_failed_ids_are_parsed_from_multiline_output():
    """B-1 的主症狀：多行輸出裡每一條 FAILED 都要抓到。"""
    ids = verify_status._FAILED_RE.findall(_REAL_OUTPUT)
    assert ids == ["tests/test_alpha.py::test_a", "tests/test_beta.py::test_b"], ids


def test_parse_counts_still_reads_summary_line():
    failed, passed, skipped = verify_status._parse_counts(_REAL_OUTPUT)
    assert (failed, passed, skipped) == (2, 37, 1)


def test_missing_re_multiline_would_break_parsing():
    """變異測試：把 re.M 拿掉就必須抓不到（證明這個測試釘得住缺陷）。"""
    import re
    broken = re.compile(r"^FAILED\s+(\S+)")
    assert broken.findall(_REAL_OUTPUT) == []
    assert verify_status._FAILED_RE.findall(_REAL_OUTPUT) != []


def test_parse_failure_is_not_zero_failures():
    """B-1 的核心不變式：有 failed 卻沒有 id → 判定為「解析失敗」。"""
    assert verify_status._parse_failed({"failed": 2, "failed_ids": []}) is True
    assert verify_status._parse_failed({"failed": 2, "failed_ids": ["tests/x.py::t"]}) is False
    assert verify_status._parse_failed({"failed": 0, "failed_ids": []}) is False
    # pytest 崩潰時 failed=-1（_parse_counts 的哨兵）也不算解析失敗
    assert verify_status._parse_failed({"failed": -1, "failed_ids": []}) is False


def test_classify_splits_flaky_from_deterministic():
    cls = verify_status._classify_failures(
        ["tests/test_a.py::test_flaky_one", "tests/test_b.py::test_real"],
        ["test_flaky_one"])
    assert cls["deterministic"] == ["tests/test_b.py::test_real"]
    assert cls["flaky"] == ["tests/test_a.py::test_flaky_one"]


# ── P1-9：排除項必須可數、可追溯 ────────────────────────────────────────────

_WITH_DESELECT = "1291 passed, 3 skipped, 124 deselected in 42.10s\n"


def test_deselected_count_is_parsed():
    """`N deselected` 是「排除項真的生效」的唯一證據。"""
    assert verify_status._parse_deselected(_WITH_DESELECT) == 124


def test_missing_deselected_means_zero():
    """pytest 只在有排除時才印 deselected；沒印就是 0（快照會因此標紅）。"""
    assert verify_status._parse_deselected("10 passed in 1.00s") == 0


def test_deselected_token_does_not_pollute_counts():
    """`124 deselected` 不能害 `_parse_counts` 誤讀其他計數。"""
    assert verify_status._parse_counts(_WITH_DESELECT) == (0, 1291, 3)


def test_full_test_set_is_bare_pytest():
    """全集必須是不帶路徑的 `pytest`。

    `pytest tests/` 只吃 `testpaths` 的第一個根目錄，2026-10-29 實測少收 124 項
    巢狀測試（`arcmap_mcp_server/tests`）——那批測試因此長期不在狀態快照裡。
    """
    assert verify_status.FULL_TEST_SET_CMD == "pytest"


def test_excluded_markers_match_precommit_gate():
    """快照與 pre-commit 用同一套排除清單，否則又是「同一件事兩個真相」。"""
    sys.path.insert(0, str(ROOT / "scripts"))
    import precommit_gate  # noqa: E402

    assert verify_status.EXCLUDED_MARKERS == precommit_gate.EXCLUDED_MARKERS


def test_every_excluded_marker_is_registered_in_pyproject():
    """未註冊的 marker 會被 pytest 當成未知標記（`-W error` 下直接失敗）。"""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for marker in verify_status.EXCLUDED_MARKERS:
        assert f'"{marker}:' in pyproject, f"pyproject.toml 未註冊 marker：{marker}"


def test_realmachine_marker_still_exists_in_tests():
    """排除清單指向的 marker 若被改名，排除會靜默失效（deselected=0）。"""
    wired = (ROOT / verify_status.GP_WIRED_TEST).read_text(encoding="utf-8")
    assert "pytest.mark.realmachine" in wired
