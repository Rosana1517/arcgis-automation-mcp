# -*- coding: utf-8 -*-
"""qgis_route 分流單元測試（雙棲 Phase 3b）：判斷與 server 形狀回傳，fake adapter。"""
from __future__ import annotations

import pytest

from arcmap_mcp_server import qgis_route


@pytest.mark.parametrize("path,expected", [
    ("proj.qgs", True), ("PROJ.QGZ", True),
    ("map.mxd", False), ("x.aprx", False), ("", False),
])
def test_is_qgis_project_by_extension(path, expected):
    assert qgis_route.is_qgis_project(path, env={}) is expected


def test_is_qgis_project_override_wins():
    assert qgis_route.is_qgis_project("map.mxd", env={"ARCGIS_ENGINE": "qgis"}) is True
    assert qgis_route.is_qgis_project("proj.qgs", env={"ARCGIS_ENGINE": "arcpy_legacy"}) is False


class _FakeAdapter:
    def __init__(self, result=None, exc=None):
        self._result = result or {}
        self._exc = exc

    def read_state(self, project_path):
        if self._exc:
            raise self._exc
        return self._result

    def propose_change(self, project_path, change_spec, preview_path):
        if self._exc:
            raise self._exc
        return self._result

    def confirm_commit(self, project_path, change_spec):
        if self._exc:
            raise self._exc
        return self._result


def test_read_state_wraps_success():
    out = qgis_route.read_state("p.qgs", adapter=_FakeAdapter({"layers": ["捷運"]}))
    assert out["status"] == "success" and out["layers"] == ["捷運"]


def test_read_state_wraps_error():
    out = qgis_route.read_state("p.qgs", adapter=_FakeAdapter(exc=ValueError("boom")))
    assert out["status"] == "error" and out["error"]["type"] == "ValueError"


def test_propose_change_wraps_success():
    out = qgis_route.propose_change(
        "p.qgs", {"action": "buffer"}, None,
        adapter=_FakeAdapter({"success": True, "diff_summary": "buffer ..."}))
    assert out["status"] == "success" and out["diff_summary"].startswith("buffer")


def test_confirm_commit_wraps_error():
    out = qgis_route.confirm_commit(
        "p.qgs", {"action": "buffer"}, adapter=_FakeAdapter(exc=RuntimeError("x")))
    assert out["status"] == "error" and out["error"]["type"] == "RuntimeError"


def test_confirm_commit_dry_run_does_not_execute():
    called = _FakeAdapter(exc=AssertionError("不該被呼叫"))
    out = qgis_route.confirm_commit("p.qgs", {"action": "clip"}, dry_run=True, adapter=called)
    assert out["status"] == "dry_run"
    assert out["commit_required_operations"] == ["clip"]
