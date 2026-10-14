# -*- coding: utf-8 -*-
"""arcmap_buffer_worker 的 workspace 路徑邊界（SA-01 / KF-015 / D-018）與
distance 契約（SA-02 / KF-022 / D-019）測試。

政策根 ARCGIS_WORKSPACE_ROOT 未設定→預設拒絕（WORKSPACE_ROOT_UNSET）；
input_layer 只在路徑形態時檢查（bare layer name 寬容）；output_path 一律
檢查。distance：dict 缺鍵→VALIDATION_FAILED（schema 違反）、值域／單位違反
→INVALID_DISTANCE_*、舊字串 "500 Meters" 由轉換器接受。任何拒絕都必須在
任何 arcpy 呼叫之前，事件序列恰為 ACCEPTED → ERROR → FINISHED{status: failed}。
"""
from __future__ import annotations

import pytest

from arcgis_automation.arcmap_buffer_worker import execute_request


class FakeArcPy:
    def __init__(self, exists=False, fails=False):
        self.exists, self.fails, self.calls = exists, fails, []
    def Exists(self, path):
        return self.exists
    def Buffer_analysis(self, source, output, distance):
        self.calls.append((source, output, distance))
        if self.fails:
            raise RuntimeError("gp failed")


def _request(arguments):
    return {"run_id": "r", "payload": {"tool_id": "buffer", "arguments": arguments}}


def _distance():
    return {"value": 500, "unit": "meter"}


def _assert_denied(events, code):
    assert [event["event_type"] for event in events] == ["ACCEPTED", "ERROR", "FINISHED"]
    assert events[1]["payload"] == {"normalized_error": code}
    assert events[2]["payload"] == {"status": "failed"}


def _run(tmp_path, distance=_distance(), root=None):
    """工作區內路徑 + 指定 distance 跑一次；回傳 (fake arcpy, events)。"""
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": str(tmp_path / "out.shp"),
                  "distance": distance}),
        arcpy, workspace_root=str(tmp_path) if root is None else root)
    return arcpy, events


def test_buffer_worker_runs_whitelisted_buffer_for_in_root_paths(tmp_path):
    arcpy, events = _run(tmp_path)
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls == [(str(tmp_path / "roads.shp"), str(tmp_path / "out.shp"), "500 Meters")]


def test_nested_in_root_paths_are_allowed(tmp_path):
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "a" / "b" / "roads.shp"),
                  "output_path": str(tmp_path / "a" / "b" / "out.shp"),
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls != []


def test_rejects_input_layer_outside_workspace_root(tmp_path):
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": "C:/Windows/System32/x.shp",
                  "output_path": str(tmp_path / "out.shp"),
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    _assert_denied(events, "INPUT_PATH_OUTSIDE_WORKSPACE")
    assert arcpy.calls == []


def test_rejects_output_path_outside_workspace_root(tmp_path):
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": "C:/Windows/System32/out.shp",
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    _assert_denied(events, "OUTPUT_PATH_OUTSIDE_WORKSPACE")
    assert arcpy.calls == []


def test_denies_when_workspace_root_unset(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCGIS_WORKSPACE_ROOT", raising=False)
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": str(tmp_path / "out.shp"),
                  "distance": _distance()}),
        arcpy)
    _assert_denied(events, "WORKSPACE_ROOT_UNSET")
    assert arcpy.calls == []


def test_rejects_traversal_output_path(tmp_path):
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": str(tmp_path / ".." / "escape.shp"),
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    _assert_denied(events, "OUTPUT_PATH_OUTSIDE_WORKSPACE")
    assert arcpy.calls == []


def test_rejects_output_path_on_other_drive(tmp_path):
    root_drive = str(tmp_path)[0].upper()
    other_drive = "E:" if root_drive == "D" else "D:"
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": other_drive + "/x/out.shp",
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    _assert_denied(events, "OUTPUT_PATH_OUTSIDE_WORKSPACE")
    assert arcpy.calls == []


def test_rejects_unc_output_path(tmp_path):
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": "\\\\srv\\share\\x.shp",
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    _assert_denied(events, "OUTPUT_PATH_OUTSIDE_WORKSPACE")
    assert arcpy.calls == []


def test_bare_layer_name_is_allowed_for_input_layer(tmp_path):
    """迴歸：bare layer name（如 "roads"）不指向檔案系統位置，寬容不擋。"""
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": "roads",
                  "output_path": str(tmp_path / "out.shp"),
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls == [("roads", str(tmp_path / "out.shp"), "500 Meters")]


@pytest.mark.parametrize("bad_value", [42, None, ["a"], {"a": 1}])
def test_non_string_input_or_output_is_validation_failed(tmp_path, bad_value):
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": bad_value,
                  "output_path": str(tmp_path / "out.shp"),
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    _assert_denied(events, "VALIDATION_FAILED")
    assert arcpy.calls == []

    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": bad_value,
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    _assert_denied(events, "VALIDATION_FAILED")
    assert arcpy.calls == []


def test_rejects_existing_output_without_running_arcpy(tmp_path):
    arcpy = FakeArcPy(exists=True)
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": str(tmp_path / "out.shp"),
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path))
    _assert_denied(events, "OUTPUT_EXISTS")
    assert arcpy.calls == []


# ── distance 契約（SA-02 / KF-022 / D-019）─────────────────────────────────


def test_distance_missing_unit_key_is_validation_failed(tmp_path):
    """D-019：缺鍵是 schema 違反（不是語意違反）→VALIDATION_FAILED。"""
    arcpy, events = _run(tmp_path, {"value": 500})
    _assert_denied(events, "VALIDATION_FAILED")
    assert arcpy.calls == []


def test_distance_missing_value_key_is_validation_failed(tmp_path):
    arcpy, events = _run(tmp_path, {"unit": "meter"})
    _assert_denied(events, "VALIDATION_FAILED")
    assert arcpy.calls == []


@pytest.mark.parametrize("bad_distance", [["500", "Meters"], 500, None, True])
def test_non_dict_non_string_distance_is_invalid_value(tmp_path, bad_distance):
    arcpy, events = _run(tmp_path, bad_distance)
    _assert_denied(events, "INVALID_DISTANCE_VALUE")
    assert arcpy.calls == []


def test_legacy_string_distance_is_accepted(tmp_path):
    """D-019 轉換器迴歸：LLM/presets/adapters/MCP 四處產出的 "500 Meters" 必須成功。"""
    arcpy, events = _run(tmp_path, "500 Meters")
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls == [(str(tmp_path / "roads.shp"),
                            str(tmp_path / "out.shp"), "500 Meters")]


def test_legacy_string_kilometers_is_accepted(tmp_path):
    arcpy, events = _run(tmp_path, "100 Kilometers")
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls[-1][2] == "100 Kilometers"


def test_bool_distance_value_is_invalid_value(tmp_path):
    """bool 是 int 子類，必須先擋——否則 True 會變成距離 1。"""
    arcpy, events = _run(tmp_path, {"value": True, "unit": "meter"})
    _assert_denied(events, "INVALID_DISTANCE_VALUE")
    assert arcpy.calls == []


@pytest.mark.parametrize("bad_value", [0, -100, 0.0, "0", "-100"])
def test_zero_or_negative_distance_is_invalid_value(tmp_path, bad_value):
    arcpy, events = _run(tmp_path, {"value": bad_value, "unit": "meter"})
    _assert_denied(events, "INVALID_DISTANCE_VALUE")
    assert arcpy.calls == []


@pytest.mark.parametrize("bad_value", ["1e-7", "abc", "1e-07"])
def test_scientific_notation_or_non_numeric_string_is_invalid_value(tmp_path, bad_value):
    arcpy, events = _run(tmp_path, {"value": bad_value, "unit": "meter"})
    _assert_denied(events, "INVALID_DISTANCE_VALUE")
    assert arcpy.calls == []


def test_unit_outside_whitelist_is_invalid_unit(tmp_path):
    arcpy, events = _run(tmp_path, {"value": 500, "unit": "feet"})
    _assert_denied(events, "INVALID_DISTANCE_UNIT")
    assert arcpy.calls == []


def test_injection_looking_unit_is_invalid_unit(tmp_path):
    arcpy, events = _run(tmp_path, {"value": 500, "unit": "meter; --foo"})
    _assert_denied(events, "INVALID_DISTANCE_UNIT")
    assert arcpy.calls == []


@pytest.mark.parametrize("unit", ["Meter", "meters", "METERS"])
def test_unit_case_variants_are_accepted(tmp_path, unit):
    """防誤殺：白名單比對前先 strip().lower()，大小寫與寬鬆複數都放行。"""
    arcpy, events = _run(tmp_path, {"value": 500, "unit": unit})
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls[-1][2] == "500 Meters"


def test_numeric_string_value_is_accepted(tmp_path):
    """防誤殺：{"value": "500"} 這種 JSON 常見的數值字串必須放行。"""
    arcpy, events = _run(tmp_path, {"value": "500", "unit": "meters"})
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls[-1][2] == "500 Meters"


@pytest.mark.parametrize("bad_string", ["500Meters", "500 Meters extra", "", "abc"])
def test_unparseable_string_distance_is_invalid_value(tmp_path, bad_string):
    arcpy, events = _run(tmp_path, bad_string)
    _assert_denied(events, "INVALID_DISTANCE_VALUE")
    assert arcpy.calls == []


def test_missing_distance_key_is_validation_failed(tmp_path):
    """既有行為迴歸釘樁：required-keys 檢查先於邊界與距離契約。"""
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": str(tmp_path / "out.shp")}),
        arcpy, workspace_root=str(tmp_path))
    _assert_denied(events, "VALIDATION_FAILED")
    assert arcpy.calls == []
