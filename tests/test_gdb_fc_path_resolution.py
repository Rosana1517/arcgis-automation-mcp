# -*- coding: utf-8 -*-
"""SPEC 09：GDB feature class 路徑解析測試。

驗證 _gdb_dir_name() 和 resolve_add_layer_source() 對以下格式都能正確處理：
  - .gdb/.mdb 根目錄            → legacy 端拒絕（真機實證 Layer() 開不了）
  - .gdb\\roads  folder-style FC → 回傳原路徑
  - .accdb 任何路徑              → 拒絕（ArcGIS 沒有這格式）
  - .shp/.lyr 非 GDB 路徑        → 回傳空字串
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


def test_legacy_resolve_gdb_root_is_rejected(tmp_path):
    """真機 2026-10-20：Layer('...\\foo.gdb') 拋
    ValueError: Object: CreateObject Layer invalid data source。"""
    gdb = tmp_path / "roads.gdb"
    gdb.mkdir()
    with pytest.raises(IOError, match="根目錄"):
        legacy_resolve(_make_mock_arcpy(), str(gdb))


def test_legacy_resolve_gdb_fc_returns_path(tmp_path):
    """庫內要素類在磁碟上不是獨立項目 → 靠 arcpy.Exists 判定。

    注意不能像舊版那樣用 fc.mkdir() 造目錄：真機的要素類不會是目錄，而且
    目錄在磁碟上真實存在，會被誤判成「資料庫根目錄」。
    """
    arcpy = _make_mock_arcpy()
    arcpy.Exists.return_value = True
    fc = str(tmp_path / "roads.gdb" / "roads")
    assert legacy_resolve(arcpy, fc) == fc


def test_legacy_resolve_gdb_nested_fc_returns_path(tmp_path):
    arcpy = _make_mock_arcpy()
    arcpy.Exists.return_value = True
    fc = str(tmp_path / "roads.gdb" / "polygons" / "buildings")
    assert legacy_resolve(arcpy, fc) == fc


def test_legacy_resolve_mdb_root_is_rejected(tmp_path):
    """真機 2026-10-20：Layer('...\\foo.mdb') 同樣拋 invalid data source。"""
    mdb = tmp_path / "roads.mdb"
    mdb.write_bytes(b"fake access file")
    with pytest.raises(IOError, match="根目錄"):
        legacy_resolve(_make_mock_arcpy(), str(mdb))


def test_legacy_resolve_accdb_root_is_rejected(tmp_path):
    """真機實證 CreatePersonalGDB 傳 .accdb 會靜默產出 .mdb → .accdb 永不成立。"""
    accdb = tmp_path / "roads.accdb"
    accdb.write_bytes(b"fake access file")
    with pytest.raises(IOError, match=r"不支援 \.accdb"):
        legacy_resolve(_make_mock_arcpy(), str(accdb))


def test_legacy_resolve_gdb_fc_when_filesystem_has_no_entry():
    """真機形狀：file GDB 的要素類在磁碟上不是獨立檔案（內容存在 a0000000X.gdbtable），
    os.path.exists 必為 False。真機 2026-10-19 實證：buffer 寫出 out.gdb/buf_gdb 後
    arcpy.Exists 為 True，但舊實作只看 os.path.exists → 誤判不存在，導致 .gdb\\FC
    這種 folder-style 路徑完全無法匯入。

    上面那幾個 test_legacy_resolve_gdb_fc_* 用 fc.mkdir() 造出目錄來冒充要素類，
    所以照不到這個缺口——這裡刻意不建任何目錄。
    """
    arcpy = _make_mock_arcpy()
    arcpy.Exists.return_value = True
    assert legacy_resolve(arcpy, r"C:\data\foo.gdb\roads") == r"C:\data\foo.gdb\roads"
    arcpy.Exists.assert_called_once()


def test_legacy_resolve_missing_dataset_still_raises():
    """arcpy 也說不存在時，仍要拒絕（不能因為放寬檢查就放行不存在的資料集）。"""
    arcpy = _make_mock_arcpy()
    arcpy.Exists.return_value = False
    with pytest.raises(IOError, match="不存在"):
        legacy_resolve(arcpy, r"C:\data\missing.gdb\roads")


# ── Pro：resolve_add_layer_source GDB 路徑 ───────────────────────────────────

def test_pro_resolve_gdb_root_returns_path(tmp_path):
    """Pro 端根目錄語意未驗證（本機無 Pro），維持原行為，缺口記錄在矩陣。"""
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


def test_pro_resolve_accdb_root_is_rejected(tmp_path):
    """與 legacy 同一契約：ArcGIS 全系列都沒有 .accdb 格式。"""
    accdb = tmp_path / "roads.accdb"
    accdb.mkdir()
    with pytest.raises(ValueError, match=r"\.accdb"):
        pro_resolve(_make_mock_arcpy(), str(accdb))
