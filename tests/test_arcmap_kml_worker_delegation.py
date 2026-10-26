# -*- coding: utf-8 -*-
"""arcmap_buffer_worker 對 kml_export 的委派（tool_id 白名單擴容，2026-10-18）。"""
from __future__ import annotations

from arcgis_automation import arcmap_buffer_worker, arcmap_kml_worker


def test_execute_request_delegates_kml_export(monkeypatch):
    """tool_id=kml_export 必須委派給 kml_export_events（不落入 UNSUPPORTED_TOOL）。"""
    seen = {}

    def fake(request, arcpy_module, workspace_root=None, cancel_watch=None):
        seen["request"] = request
        return [{"delegated": True}]

    monkeypatch.setattr(arcmap_kml_worker, "kml_export_events", fake)
    request = {"run_id": "r1", "payload": {"tool_id": "kml_export", "arguments": {}}}
    events = arcmap_buffer_worker.execute_request(request, object())
    assert events == [{"delegated": True}]
    assert seen["request"] is request


def test_execute_request_rejects_unknown_tool():
    """白名單外的 tool_id 仍 fail-closed（UNSUPPORTED_TOOL），不誤跑。"""
    request = {"run_id": "r2", "payload": {"tool_id": "clip", "arguments": {}}}
    events = arcmap_buffer_worker.execute_request(request, object())
    assert events[1]["payload"]["normalized_error"] == "UNSUPPORTED_TOOL"
