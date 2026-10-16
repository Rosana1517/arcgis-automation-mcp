# -*- coding: utf-8 -*-
"""KF-023：MCP tool 入口工作區邊界（server_boundary + 四個 tool 的接線）。

2026-10-15 真機實測發現：read_state / propose_change / confirm_commit 走
「模板 codegen → ArcMap 子行程」鏈，完全不經 adapter 的邊界檢查——root 外
的 project_path 與 output_path 都會被照做。修復在 tool 入口單點把關。
"""
from __future__ import annotations

from unittest import mock

import pytest

# server.py 頂層會 import FastMCP（mcp 套件在 .venv-mcp 才有）；沿用同目錄
# 既有測試的 mock 載入器（它同時把 src/ 加進 sys.path，供 server_boundary
# import arcgis_automation.workspace_paths）。
from test_arcmap_mcp_server_server import _make_server_module  # noqa: E402

server_module = _make_server_module()

from arcmap_mcp_server.server_boundary import guard_workspace_boundary  # noqa: E402

OUTSIDE = r"C:\Windows\System32\escape"


def test_guard_allows_paths_inside_workspace(tmp_path):
    assert guard_workspace_boundary(
        project_path=str(tmp_path / "a.mxd"),
        change_spec={"action": "export_layout",
                     "output_path": str(tmp_path / "out.pdf")},
    ) is None


def test_guard_denies_project_outside_workspace(tmp_path):
    error = guard_workspace_boundary(project_path=OUTSIDE + ".mxd")
    assert error is not None
    assert error["error"]["type"] == "WorkspaceBoundaryError"
    assert error["error"]["reason"] == "outside_workspace"
    assert error["error"]["role"] == "project_path"


def test_guard_denies_change_spec_output_outside_workspace(tmp_path):
    error = guard_workspace_boundary(
        change_spec={"action": "export_layout", "output_path": OUTSIDE + ".pdf"})
    assert error is not None
    assert error["error"]["role"] == "output_path"


def test_guard_denies_data_path_outside_workspace():
    error = guard_workspace_boundary(
        change_spec={"action": "add_layer", "data_path": OUTSIDE + ".shp"})
    assert error is not None
    assert error["error"]["role"] == "input_path"


def test_guard_denies_table_path_outside_workspace():
    """模板 codegen 的 add_xy_table 走 table_path，輸出寫到它的 dirname/_xy_converted。"""
    error = guard_workspace_boundary(
        change_spec={"action": "add_xy_table", "table_path": OUTSIDE + ".xls",
                     "x_field": "x", "y_field": "y"})
    assert error is not None
    assert error["error"]["role"] == "input_path"


def test_guard_allows_table_path_inside_workspace(tmp_path):
    assert guard_workspace_boundary(
        change_spec={"action": "add_xy_table",
                     "table_path": str(tmp_path / "t.xls"),
                     "x_field": "x", "y_field": "y"},
    ) is None


# ── 2026-10-16 獨立審查（Claude review）實證的兩個漏網欄位 ─────────────────

def test_guard_denies_output_dir_outside_workspace(tmp_path):
    """output_dir 直接是 shapefile 落點（_add_xy_table 會 os.makedirs 它）。

    2026-10-16 獨立審查實證：本輪讓兩條鏈的 add_xy_table 都讀
    change_spec["output_dir"]，但兩份 SPEC_PATH_KEYS 都沒有這個鍵——
    `{"table_path": <根內>, "output_dir": "C:\\evil"}` 可把產物寫到政策根外
    而不觸發任何檢查。屬本輪自傷，已補鍵並以此測試釘死。
    """
    error = guard_workspace_boundary(
        change_spec={"action": "add_xy_table",
                     "table_path": str(tmp_path / "t.xlsx") + "\\Sheet1$",
                     "output_dir": OUTSIDE,
                     "x_field": "x", "y_field": "y"})
    assert error is not None
    assert error["error"]["role"] == "output_path"


def test_guard_allows_output_dir_inside_workspace(tmp_path):
    assert guard_workspace_boundary(
        change_spec={"action": "add_xy_table",
                     "table_path": str(tmp_path / "t.xlsx") + "\\Sheet1$",
                     "output_dir": str(tmp_path / "out"),
                     "x_field": "x", "y_field": "y"},
    ) is None


def test_guard_denies_preview_path_outside_workspace(tmp_path):
    """preview_path 是 propose_change 的直接 tool 參數，ExportToPNG 會寫它。"""
    error = guard_workspace_boundary(project_path=str(tmp_path / "a.mxd"),
                                     preview_path=OUTSIDE + ".png")
    assert error is not None
    assert error["error"]["role"] == "output_path"


def test_guard_allows_preview_path_inside_workspace(tmp_path):
    assert guard_workspace_boundary(project_path=str(tmp_path / "a.mxd"),
                                    preview_path=str(tmp_path / "p.png")) is None


def test_propose_change_denies_outside_preview_path(tmp_path, monkeypatch):
    """接線驗證：propose_change 真的把 preview_path 送進守衛。"""
    monkeypatch.setattr(server_module.os.path, "isfile", lambda path: True)
    result = server_module.propose_change(
        project_path=str(tmp_path / "a.mxd"),
        change_spec={"action": "export_layout",
                     "output_path": str(tmp_path / "out.pdf")},
        preview_path=OUTSIDE + ".png")
    assert result["status"] == "error"
    assert result["error"]["type"] == "WorkspaceBoundaryError"
    assert result["error"]["role"] == "output_path"


def test_guard_fails_closed_when_root_unset(monkeypatch):
    monkeypatch.delenv("ARCGIS_WORKSPACE_ROOT", raising=False)
    error = guard_workspace_boundary(project_path=r"C:\any\project.mxd")
    assert error is not None
    assert error["error"]["reason"] == "root_unset"


def test_read_state_denies_outside_project(monkeypatch):
    monkeypatch.setattr(server_module.os.path, "isfile", lambda path: True)
    with mock.patch.object(server_module, "run_in_arcmap") as mock_run:
        result = server_module.read_state(OUTSIDE + ".mxd")
    assert result["status"] == "error"
    assert result["error"]["type"] == "WorkspaceBoundaryError"
    mock_run.assert_not_called()  # 拒絕必須早於任何子行程


def test_confirm_commit_denies_outside_output(tmp_path, monkeypatch):
    project = tmp_path / "a.mxd"
    project.write_bytes(b"fake")
    monkeypatch.setattr(server_module.os.path, "isfile", lambda path: True)
    with mock.patch.object(server_module, "run_in_arcmap") as mock_run:
        result = server_module.confirm_commit(
            str(project),
            {"action": "export_layout", "output_path": OUTSIDE + ".pdf"})
    assert result["status"] == "error"
    assert result["error"]["role"] == "output_path"
    mock_run.assert_not_called()


def test_propose_change_denies_outside_data_path(tmp_path, monkeypatch):
    project = tmp_path / "a.mxd"
    project.write_bytes(b"fake")
    monkeypatch.setattr(server_module.os.path, "isfile", lambda path: True)
    with mock.patch.object(server_module, "run_in_arcmap") as mock_run:
        result = server_module.propose_change(
            str(project), {"action": "add_layer", "data_path": OUTSIDE + ".shp"})
    assert result["status"] == "error"
    assert result["error"]["role"] == "input_path"
    mock_run.assert_not_called()


@pytest.mark.parametrize("tool", ["read_state", "list_layers_detailed"])
def test_read_only_tools_deny_outside_project(tool, monkeypatch):
    monkeypatch.setattr(server_module.os.path, "isfile", lambda path: True)
    with mock.patch.object(server_module, "run_in_arcmap") as mock_run:
        result = getattr(server_module, tool)(OUTSIDE + ".mxd")
    assert result["status"] == "error"
    assert result["error"]["type"] == "WorkspaceBoundaryError"
    mock_run.assert_not_called()
