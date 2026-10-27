# -*- coding: utf-8 -*-
"""env_bootstrap 的行程內環境變數備援（workspace_root / qgis_root）單元測試。"""
from __future__ import annotations

from arcmap_mcp_server.env_bootstrap import (
    apply_qgis_root_fallback,
    apply_workspace_root_fallback,
)


def test_qgis_root_fallback_sets_from_file_when_unset(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCGIS_QGIS_ROOT", raising=False)
    (tmp_path / "qgis_root.txt").write_text(
        "# 註解\n\nD:\\安裝位置\n", encoding="utf-8")
    apply_qgis_root_fallback(tmp_path)
    import os
    assert os.environ["ARCGIS_QGIS_ROOT"] == "D:\\安裝位置"


def test_qgis_root_fallback_does_not_override_existing(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_QGIS_ROOT", "E:\\already")
    (tmp_path / "qgis_root.txt").write_text("D:\\安裝位置\n", encoding="utf-8")
    apply_qgis_root_fallback(tmp_path)
    import os
    assert os.environ["ARCGIS_QGIS_ROOT"] == "E:\\already"


def test_qgis_root_fallback_noop_when_file_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCGIS_QGIS_ROOT", raising=False)
    apply_qgis_root_fallback(tmp_path)
    import os
    assert "ARCGIS_QGIS_ROOT" not in os.environ


def test_workspace_root_fallback_still_works(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCGIS_WORKSPACE_ROOT", raising=False)
    (tmp_path / "workspace_root.txt").write_text("C:\\ws\n", encoding="utf-8")
    apply_workspace_root_fallback(tmp_path)
    import os
    assert os.environ["ARCGIS_WORKSPACE_ROOT"] == "C:\\ws"


# ── P0-3：缺檔／空檔必須給出可採取行動的明確錯誤，不能默默失敗 ──────────────

def test_missing_workspace_file_reports_actionable_error(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ARCGIS_WORKSPACE_ROOT", raising=False)
    status = apply_workspace_root_fallback(tmp_path)
    err = capsys.readouterr().err
    assert status == "missing"
    assert "[arcmap_mcp_server] 設定錯誤" in err
    assert "workspace_root.txt.example" in err
    assert "fail closed" in err


def test_empty_qgis_file_reports_error(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ARCGIS_QGIS_ROOT", raising=False)
    (tmp_path / "qgis_root.txt").write_text("# 只有註解\n\n", encoding="utf-8")
    status = apply_qgis_root_fallback(tmp_path)
    err = capsys.readouterr().err
    assert status == "empty"
    assert "qgis_root.txt.example" in err
    assert "ArcGIS（.mxd）路徑不受影響" in err


def test_existing_env_short_circuits_without_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ARCGIS_QGIS_ROOT", "E:\\qgis")
    assert apply_qgis_root_fallback(tmp_path) == "env"
    assert capsys.readouterr().err == ""
