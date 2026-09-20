# -*- coding: utf-8 -*-
"""SPEC 08：副檔名契約單元測試——驗證 resolve_add_layer_source() 對所有支援的
副檔名都直接回傳，對非法副檔名拋明確錯誤，並把支援清單寫進訊息。

Legacy（IOError）與 Pro（ValueError / FileNotFoundError）兩邊各自測試。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_data_sources import (
    _DIRECT_LAYER_EXTENSIONS,
    _GDB_EXTENSIONS,
    _KML_EXTENSIONS,
    _RAW_VECTOR_EXTENSIONS,
    resolve_add_layer_source as legacy_resolve,
)
from arcgis_automation.adapters.arcpy_pro_data_sources import (
    resolve_add_layer_source as pro_resolve,
)

# 兩邊共同的支援清單，用於錯誤訊息比對。
_SUPPORTED = ".lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb/.accdb"


def _make_mock_arcpy():
    m = mock.Mock()
    m.conversion.KMLToLayer = mock.Mock()
    return m


def _write_file(tmp_path, name):
    p = tmp_path / name
    p.write_bytes(b"fake")
    return str(p)


# ── Legacy：直接型資料 ────────────────────────────────────────────────────────

def test_legacy_lyr_returns_path_unchanged(tmp_path):
    p = _write_file(tmp_path, "roads.lyr")
    assert legacy_resolve(_make_mock_arcpy(), p) == p


def test_legacy_lyrx_returns_path_unchanged(tmp_path):
    p = _write_file(tmp_path, "roads.lyrx")
    assert legacy_resolve(_make_mock_arcpy(), p) == p


def test_legacy_shp_returns_path_unchanged(tmp_path):
    p = _write_file(tmp_path, "roads.shp")
    assert legacy_resolve(_make_mock_arcpy(), p) == p


# ── Legacy：KML/KMZ 轉換 ─────────────────────────────────────────────────────

def test_legacy_kml_calls_conversion_and_returns_lyr(tmp_path):
    kml_path = _write_file(tmp_path, "sample.kml")
    out_dir = tmp_path / "_kml_converted"
    out_dir.mkdir()
    (out_dir / "sample.lyr").write_bytes(b"converted")

    fake = _make_mock_arcpy()
    result = legacy_resolve(fake, kml_path)

    fake.conversion.KMLToLayer.assert_called_once_with(
        kml_path, str(out_dir), "sample"
    )
    assert result == str(out_dir / "sample.lyr")


def test_legacy_kmz_calls_conversion_and_returns_lyr(tmp_path):
    kmz_path = _write_file(tmp_path, "sample.kmz")
    out_dir = tmp_path / "_kml_converted"
    out_dir.mkdir()
    (out_dir / "sample.lyr").write_bytes(b"converted")

    fake = _make_mock_arcpy()
    result = legacy_resolve(fake, kmz_path)

    fake.conversion.KMLToLayer.assert_called_once_with(
        kmz_path, str(out_dir), "sample"
    )
    assert result == str(out_dir / "sample.lyr")


def test_legacy_kml_missing_output_raises_ioerror(tmp_path):
    kml_path = _write_file(tmp_path, "sample.kml")
    out_dir = tmp_path / "_kml_converted"
    out_dir.mkdir()
    # 故意不產生 .lyr，讓函式回報錯誤

    with pytest.raises(IOError, match="找不到"):
        legacy_resolve(_make_mock_arcpy(), kml_path)


# ── Legacy：GDB/MDB/ACCDB ────────────────────────────────────────────────────

@pytest.mark.parametrize("ext", (".gdb", ".mdb", ".accdb"))
def test_legacy_gdb_mdb_accdb_returns_path_unchanged(tmp_path, ext):
    d = tmp_path / f"roads{ext}"
    d.mkdir()
    assert legacy_resolve(_make_mock_arcpy(), str(d)) == str(d)


def test_legacy_gdb_fc_folder_style_returns_path_unchanged(tmp_path):
    fc = tmp_path / "roads.gdb" / "roads"
    fc.mkdir(parents=True)
    assert legacy_resolve(_make_mock_arcpy(), str(fc)) == str(fc)


# ── Legacy：非法副檔名 ───────────────────────────────────────────────────────

def test_legacy_unsupported_extension_raises_ioerror(tmp_path):
    p = _write_file(tmp_path, "file.xyz")
    with pytest.raises(IOError, match=_SUPPORTED):
        legacy_resolve(_make_mock_arcpy(), p)


def test_legacy_missing_file_raises_ioerror():
    with pytest.raises(IOError, match="不存在"):
        legacy_resolve(_make_mock_arcpy(), "/nonexistent/roads.lyr")


# ── Pro：直接型資料 ─────────────────────────────────────────────────────────

def test_pro_lyr_returns_path_unchanged(tmp_path):
    p = _write_file(tmp_path, "roads.lyr")
    assert pro_resolve(_make_mock_arcpy(), p) == p


def test_pro_lyrx_returns_path_unchanged(tmp_path):
    p = _write_file(tmp_path, "roads.lyrx")
    assert pro_resolve(_make_mock_arcpy(), p) == p


def test_pro_shp_returns_path_unchanged(tmp_path):
    p = _write_file(tmp_path, "roads.shp")
    assert pro_resolve(_make_mock_arcpy(), p) == p


# ── Pro：KML/KMZ 轉換 ────────────────────────────────────────────────────────

def test_pro_kml_calls_conversion_and_returns_lyrx(tmp_path):
    kml_path = _write_file(tmp_path, "sample.kml")
    out_dir = tmp_path / "_kml_converted"
    out_dir.mkdir()
    (out_dir / "sample.lyrx").write_bytes(b"converted")

    fake = _make_mock_arcpy()
    result = pro_resolve(fake, kml_path)

    fake.conversion.KMLToLayer.assert_called_once_with(
        kml_path, str(out_dir), "sample"
    )
    assert result == str(out_dir / "sample.lyrx")


def test_pro_kmz_calls_conversion_and_returns_lyrx(tmp_path):
    kmz_path = _write_file(tmp_path, "sample.kmz")
    out_dir = tmp_path / "_kml_converted"
    out_dir.mkdir()
    (out_dir / "sample.lyrx").write_bytes(b"converted")

    fake = _make_mock_arcpy()
    result = pro_resolve(fake, kmz_path)

    fake.conversion.KMLToLayer.assert_called_once_with(
        kmz_path, str(out_dir), "sample"
    )
    assert result == str(out_dir / "sample.lyrx")


# ── Pro：GDB/MDB/ACCDB ────────────────────────────────────────────────────────

@pytest.mark.parametrize("ext", (".gdb", ".mdb", ".accdb"))
def test_pro_gdb_mdb_accdb_returns_path_unchanged(tmp_path, ext):
    d = tmp_path / f"roads{ext}"
    d.mkdir()
    assert pro_resolve(_make_mock_arcpy(), str(d)) == str(d)


def test_pro_gdb_fc_folder_style_returns_path_unchanged(tmp_path):
    fc = tmp_path / "roads.gdb" / "roads"
    fc.mkdir(parents=True)
    assert pro_resolve(_make_mock_arcpy(), str(fc)) == str(fc)


# ── Pro：非法副檔名 ──────────────────────────────────────────────────────────

def test_pro_unsupported_extension_raises_valueerror(tmp_path):
    p = _write_file(tmp_path, "file.xyz")
    with pytest.raises(ValueError, match=_SUPPORTED):
        pro_resolve(_make_mock_arcpy(), p)


def test_pro_missing_file_raises_file_not_found():
    with pytest.raises(FileNotFoundError, match="不存在"):
        pro_resolve(_make_mock_arcpy(), "/nonexistent/roads.lyr")


# ── 契約：常數定義完整 ────────────────────────────────────────────────────────

def test_all_supported_extensions_defined_in_constants():
    """所有列在支援清單中的副檔名，都應該有對應的常數。"""
    all_exts = set()
    all_exts.update(_DIRECT_LAYER_EXTENSIONS)
    all_exts.update(_RAW_VECTOR_EXTENSIONS)
    all_exts.update(_KML_EXTENSIONS)
    all_exts.update(_GDB_EXTENSIONS)
    expected = {".lyr", ".lyrx", ".shp", ".kml", ".kmz", ".gdb", ".mdb", ".accdb"}
    assert all_exts == expected
