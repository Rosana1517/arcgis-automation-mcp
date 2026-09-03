# -*- coding: utf-8 -*-
"""ensure_legacy_mxd_path / ensure_pro_aprx_path 的專屬測試。

2026-09-03 之前這支模組完全零測試覆蓋（不是零真機驗證——連 mock 測試都沒有）。
在本機 ArcMap 10.3 上實測發現 arcpy.mapping.MapDocument("NEW") 不合法後，改成
從使用者自備的種子檔案複製；這裡把該行為釘住，避免再次退化。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_adapter_utils import (
    MissingSeedProjectError,
    ensure_legacy_mxd_path,
    ensure_pro_aprx_path,
)

# tests/conftest.py 的 autouse fixture 已經把 ARCGIS_BLANK_MXD_SEED 指到一份
# 存在的空白種子檔案——這裡的測試都是在那個基礎上再各自覆寫或驗證細節。


def test_does_nothing_when_project_already_exists(tmp_path):
    project_path = tmp_path / "existing.mxd"
    project_path.write_bytes(b"already here")

    ensure_legacy_mxd_path(mock.Mock(), str(project_path))

    assert project_path.read_bytes() == b"already here"


def test_copies_seed_file_to_missing_project_path(tmp_path, monkeypatch):
    seed = tmp_path / "seed.mxd"
    seed.write_bytes(b"seed content")
    monkeypatch.setenv("ARCGIS_BLANK_MXD_SEED", str(seed))
    target = tmp_path / "out" / "new.mxd"

    ensure_legacy_mxd_path(mock.Mock(), str(target))

    assert target.read_bytes() == b"seed content"


def test_creates_missing_parent_directories(tmp_path):
    target = tmp_path / "a" / "b" / "c" / "new.mxd"

    ensure_legacy_mxd_path(mock.Mock(), str(target))

    assert target.is_file()


def test_raises_missing_seed_error_with_actionable_instructions(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_BLANK_MXD_SEED", str(tmp_path / "nope.mxd"))

    with pytest.raises(MissingSeedProjectError) as exc_info:
        ensure_legacy_mxd_path(mock.Mock(), str(tmp_path / "new.mxd"))

    message = str(exc_info.value)
    assert "File > New" in message
    assert "ARCGIS_BLANK_MXD_SEED" in message


def test_never_calls_map_document_new_on_the_arcpy_module(tmp_path):
    """arcpy.mapping.MapDocument("NEW") 在真機 ArcMap 上不合法（AssertionError），
    這個函式完全不該碰它。"""
    fake_arcpy = mock.Mock()

    ensure_legacy_mxd_path(fake_arcpy, str(tmp_path / "new.mxd"))

    fake_arcpy.mapping.MapDocument.assert_not_called()


def test_seed_env_var_takes_precedence_over_default_location(tmp_path, monkeypatch):
    custom_seed = tmp_path / "custom_seed.mxd"
    custom_seed.write_bytes(b"custom")
    monkeypatch.setenv("ARCGIS_BLANK_MXD_SEED", str(custom_seed))
    target = tmp_path / "new.mxd"

    ensure_legacy_mxd_path(mock.Mock(), str(target))

    assert target.read_bytes() == b"custom"


# ── ensure_pro_aprx_path：Pro 沒有真機可驗證，仍走既有的 mock 測試 ──────────


def test_pro_does_nothing_when_project_already_exists(tmp_path):
    project_path = tmp_path / "existing.aprx"
    project_path.write_bytes(b"already here")
    fake_arcpy = mock.Mock()

    ensure_pro_aprx_path(fake_arcpy, str(project_path))

    fake_arcpy.mp.ArcGISProject.assert_not_called()
    assert project_path.read_bytes() == b"already here"


def test_pro_creates_missing_parent_directory_before_save(tmp_path):
    fake_arcpy = mock.Mock()
    target = tmp_path / "deep" / "nested" / "new.aprx"

    ensure_pro_aprx_path(fake_arcpy, str(target))

    assert target.parent.is_dir()
    fake_arcpy.mp.ArcGISProject.assert_called_once_with("NEW")
    fake_arcpy.mp.ArcGISProject.return_value.saveACopy.assert_called_once_with(str(target))
