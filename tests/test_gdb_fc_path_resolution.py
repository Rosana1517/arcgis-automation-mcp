# -*- coding: utf-8 -*-
"""SPEC 09：GDB feature class 路徑解析測試。

驗證 _gdb_dir_name() 和 resolve_add_layer_source() 對以下格式都能正確處理：
  - .gdb/.mdb/.accdb 根目錄        → 回傳原路徑
  - .gdb\roads  folder-style FC   → 回傳原路徑
  - .shp/.lyr 非 GDB 路徑         → 回傳空字串
"""
from __future__ import annotations

import pytest
from unittest import mock

from arcgis_automation.adapters.arcpy_legacy_data_sources import (
    _gdb_dir_name as legacy_gdb_dir_name,
    resolve_add_layer_source as legacy_resolve,
)
from arcgis_automation.adapters.arcpy_pro_data_sources import (
    _gdb_dir_name as pro_gdb_dir_name,
    resolve_add_layer_source as pro_resolve,
)

# ── _gdb_dir_name 單元測試 ────────────────────────────────────────────────────

_GDB_DIR_CASES = [
    # (path, expected)
    (r"C:\data\foo.gdb",        ".gdb"),
    (r"C:\data\foo.gdb\roads",  ".gdb"),
    (r"C:\data\foo.gdb\nested\roads", ".gdb"),
    (r"C:\data\foo.gdb\a\b\c",  ".gdb"),
    (r"C:\data\foo.mdb",        ".mdb"),
    (r"C:\data\foo.mdb\buildings", ".mdb"),
    (r"C:\data\foo.accdb",      ".accdb"),
    (r"C:\data\foo.accdb\towns",   ".accdb"),
    # 斜線方向混用也要正確
    ("C:/data/foo.gdb/roads",   ".gdb"),
    # 非 GDB 路徑一律回傳空字串
    (r"C:\data\foo.shp",        ""),
    (r"C:\data\foo.lyr",        ""),
    (r"C:\data\foo.txt",        ""),
    (r"C:\data\foo.lyrx",       ""),
]


@pytest.mark.parametrize("path,expected", _GDB_DIR_CASES)
def test_legacy_gdb_dir_name(path, expected):
    assert legacy_gdb_dir_name(path) == expected, f"失敗於 {path!r}"


@pytest.mark.parametrize("path,expected", _GDB_DIR_CASES)
def test_pro_gdb_dir_name(path, expected):
    assert pro_gdb_dir_name(path) == expected, f"失敗於 {path!r}"


# ── Legacy：resolve_add_layer_source GDB 路徑 ────────────────────────────────

def _make_mock_arcpy():
    m = mock.Mock()
    m.conversion.KMLToLayer = mock.Mock()
    return m


def _write_file(tmp_path, name):
    p = tmp_path / name
    p.write_bytes(b"fake")
    return str(p)


def test_legacy_resolve_gdb_root_returns_path(tmp_path):
    gdb = tmp_path / "roads.gdb"
    gdb.mkdir()
    assert legacy_resolve(_make_mock_arcpy(), str(gdb)) == str(gdb)


def test_legacy_resolve_gdb_fc_returns_path(tmp_path):
    fc = tmp_path / "roads.gdb" / "roads"
    fc.mkdir(parents=True)
    assert legacy_resolve(_make_mock_arcpy(), str(fc)) == str(fc)


def test_legacy_resolve_gdb_nested_fc_returns_path(tmp_path):
    fc = tmp_path / "roads.gdb" / "polygons" / "buildings"
    fc.mkdir(parents=True)
    assert legacy_resolve(_make_mock_arcpy(), str(fc)) == str(fc)


def test_legacy_resolve_mdb_root_returns_path(tmp_path):
    mdb = tmp_path / "roads.mdb"
    mdb.mkdir()
    assert legacy_resolve(_make_mock_arcpy(), str(mdb)) == str(mdb)


def test_legacy_resolve_accdb_root_returns_path(tmp_path):
    accdb = tmp_path / "roads.accdb"
    accdb.mkdir()
    assert legacy_resolve(_make_mock_arcpy(), str(accdb)) == str(accdb)


# ── Pro：resolve_add_layer_source GDB 路徑 ───────────────────────────────────

def test_pro_resolve_gdb_root_returns_path(tmp_path):
    gdb = tmp_path / "roads.gdb"
    gdb.mkdir()
    assert pro_resolve(_make_mock_arcpy(), str(gdb)) == str(gdb)


def test_pro_resolve_gdb_fc_returns_path(tmp_path):
    fc = tmp_path / "roads.gdb" / "roads"
    fc.mkdir(parents=True)
    assert pro_resolve(_make_mock_arcpy(), str(fc)) == str(fc)


def test_pro_resolve_gdb_nested_fc_returns_path(tmp_path):
    fc = tmp_path / "roads.gdb" / "polygons" / "buildings"
    fc.mkdir(parents=True)
    assert pro_resolve(_make_mock_arcpy(), str(fc)) == str(fc)


def test_pro_resolve_mdb_root_returns_path(tmp_path):
    mdb = tmp_path / "roads.mdb"
    mdb.mkdir()
    assert pro_resolve(_make_mock_arcpy(), str(mdb)) == str(mdb)


def test_pro_resolve_accdb_root_returns_path(tmp_path):
    accdb = tmp_path / "roads.accdb"
    accdb.mkdir()
    assert pro_resolve(_make_mock_arcpy(), str(accdb)) == str(accdb)
