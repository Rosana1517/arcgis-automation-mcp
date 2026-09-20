"""驗證 real_flow_core._record / _error_summary 的行為。

對應 agency-agents SRE 可觀測性模式：錯誤收集 + 結構化事後摘要，
讓 CLI/GUI 能解析並按 severity 優先處理。
"""
from arcgis_automation.errors import (
    GeoprocessingError,
)
from real_flow_core import _error_summary, _record


def test_record_collects_structured_dict():
    """_record 應把錯誤收進清單，格式含 step / severity / error_type / message / hint。"""
    collected = []
    exc = GeoprocessingError("ERROR 000840")
    _record(collected, 3, exc)

    assert len(collected) == 1
    entry = collected[0]
    assert entry["step"] == 3
    assert entry["severity"] == "SEV2"
    assert entry["error_type"] == "GeoprocessingError"
    assert entry["message"] == "ERROR 000840"
    assert entry["hint"] == exc.user_hint


def test_record_falls_back_for_plain_exception():
    """沒有 severity / message_key / user_hint 的普通例外也能被記錄。"""
    collected = []
    exc = RuntimeError("unexpected crash")
    _record(collected, 7, exc)

    assert len(collected) == 1
    assert collected[0]["step"] == 7
    assert collected[0]["severity"] == "SEV4"  # getattr 回傳預設值
    assert collected[0]["error_type"] == "RuntimeError"
    assert collected[0]["message"] == "unexpected crash"
    assert collected[0]["hint"] == ""


def test_summary_sorted_by_severity():
    """_error_summary 應依 severity 由重到輕排序（SEV1 在前）。"""
    errors = [
        {"step": 2, "severity": "SEV4", "error_type": "FileNotFoundError",
         "message": "no such file", "hint": "hint4"},
        {"step": 1, "severity": "SEV1", "error_type": "LicensingError",
         "message": "license invalid", "hint": "hint1"},
        {"step": 3, "severity": "SEV2", "error_type": "GeoprocessingError",
         "message": "gp failed", "hint": "hint2"},
    ]
    summary = _error_summary(errors)
    lines = summary.split("\n")

    # SEV1 應該在 SEV2 前面，SEV2 在 SEV4 前面
    sev1_idx = next(i for i, line in enumerate(lines) if "SEV1" in line)
    sev2_idx = next(i for i, line in enumerate(lines) if "SEV2" in line)
    sev4_idx = next(i for i, line in enumerate(lines) if "SEV4" in line)
    assert sev1_idx < sev2_idx < sev4_idx


def test_summary_contains_hints():
    """摘要應包含每個錯誤的 hint。"""
    errors = [
        {"step": 1, "severity": "SEV3", "error_type": "AdapterError",
         "message": "adapter broken", "hint": "check installation"},
    ]
    summary = _error_summary(errors)
    assert "check installation" in summary
    assert "adapter broken" in summary


def test_summary_empty_list_returns_empty_string():
    assert _error_summary([]) == ""


def test_summary_marks_severity_with_emoji():
    """每個 severity 級別應對應正確的 emoji 標記。"""
    errors = [
        {"step": 1, "severity": "SEV1", "error_type": "X", "message": "m", "hint": ""},
        {"step": 2, "severity": "SEV2", "error_type": "Y", "message": "m", "hint": ""},
        {"step": 3, "severity": "SEV3", "error_type": "Z", "message": "m", "hint": ""},
        {"step": 4, "severity": "SEV4", "error_type": "W", "message": "m", "hint": ""},
    ]
    summary = _error_summary(errors)
    assert "🔴" in summary
    assert "🟠" in summary
    assert "🟡" in summary
    assert "🔵" in summary


def test_summary_total_count():
    """摘要最後一行應顯示總失敗步驟數。"""
    errors = [
        {"step": 1, "severity": "SEV2", "error_type": "A", "message": "a", "hint": ""},
        {"step": 3, "severity": "SEV4", "error_type": "B", "message": "b", "hint": ""},
    ]
    summary = _error_summary(errors)
    assert "共 2 個步驟失敗" in summary
