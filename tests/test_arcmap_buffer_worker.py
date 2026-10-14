# -*- coding: utf-8 -*-
"""arcmap_buffer_worker 的 workspace 路徑邊界測試（SA-01 / KF-015 / D-018）。

政策根 ARCGIS_WORKSPACE_ROOT 未設定→預設拒絕（WORKSPACE_ROOT_UNSET）；
input_layer 只在路徑形態時檢查（bare layer name 寬容）；output_path 一律
檢查。任何拒絕都必須在任何 arcpy 呼叫之前，事件序列恰為
ACCEPTED → ERROR → FINISHED{status: failed}。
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


def test_buffer_worker_runs_whitelisted_buffer_for_in_root_paths(tmp_path):
    root = str(tmp_path)
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "roads.shp"),
                  "output_path": str(tmp_path / "out.shp"),
                  "distance": _distance()}),
        arcpy, workspace_root=root)
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls == [(str(tmp_path / "roads.shp"), str(tmp_path / "out.shp"), "500 meter")]


def test_nested_in_root_paths_are_allowed(tmp_path):
    root = str(tmp_path)
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": str(tmp_path / "a" / "b" / "roads.shp"),
                  "output_path": str(tmp_path / "a" / "b" / "out.shp"),
                  "distance": _distance()}),
        arcpy, workspace_root=root)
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
    root = str(tmp_path)
    arcpy = FakeArcPy()
    events = execute_request(
        _request({"input_layer": "roads",
                  "output_path": str(tmp_path / "out.shp"),
                  "distance": _distance()}),
        arcpy, workspace_root=root)
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls == [("roads", str(tmp_path / "out.shp"), "500 meter")]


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
