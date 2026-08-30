"""spec: arcgis-automation-v1-spec.md Child Issue #5（extensions）。

承接 test_arcpy_legacy_adapter.py：驗證 GDB/MDB/ACCDB 匯入、JPEG/TIFF 匯出、
calibrate_raster、set_label empty 等擴充功能測試（2026-08-29）。
"""
from __future__ import annotations

import os
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import (
    ArcMapLegacyAdapter,
)
from arcgis_automation.adapters.arcpy_legacy_data_sources import _gdb_dir_name


def _make_fake_arcpy(layer_names: list[str]):
    layers = []
    for n in layer_names:
        layer = mock.Mock()
        layer.name = n
        layer.labelClasses = [mock.Mock()]
        layers.append(layer)

    df = mock.Mock()
    fake_mapping = mock.Mock()
    fake_mapping.MapDocument.return_value = mock.Mock()
    fake_mapping.ListDataFrames.return_value = [df]
    fake_mapping.ListLayers.return_value = layers

    fake_arcpy = mock.Mock()
    fake_arcpy.mapping = fake_mapping
    return fake_arcpy, fake_mapping, df, layers


def test_add_layer_accepts_gdb_mdb_accdb_directly(tmp_path):
    """.gdb/.mdb/.accdb 地理資料庫路徑直接原樣傳給 arcpy.mapping.Layer()，
    ArcMap 10.x 會自動解析為 Feature Class，不需要額外轉換。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    for ext in (".gdb", ".mdb", ".accdb"):
        gdb_path = tmp_path / f"roads{ext}"
        gdb_path.mkdir()

        adapter.propose_change(
            "C:\\proj\\a.mxd",
            {"action": "add_layer", "data_path": str(gdb_path)},
            str(tmp_path / "p.png"),
        )

        fake_mapping.Layer.assert_called_once_with(str(gdb_path))
        fake_mapping.AddLayer.assert_called_once()
        fake_mapping.Layer.reset_mock()
        fake_mapping.AddLayer.reset_mock()


def test_export_layout_with_jpeg_output_path_calls_export_to_jpeg(tmp_path):
    """.jpg/.jpeg 支援——跟 .pdf/.png 同一套依副檔名分流邏輯。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value

    for ext in (".jpg", ".jpeg"):
        fake_mapping.ExportToJPEG.reset_mock()
        fake_mapping.ExportToPDF.reset_mock()
        adapter.propose_change(
            "C:\\proj\\a.mxd",
            {"action": "export_layout", "output_path": "C:\\out\\d" + ext},
            str(tmp_path / "p.png"),
        )
        fake_mapping.ExportToJPEG.assert_called_once_with(mxd, "C:\\out\\d" + ext)
        fake_mapping.ExportToPDF.assert_not_called()


def test_export_layout_with_tiff_output_path_calls_export_to_tiff(tmp_path):
    """.tiff/.tif 支援——跟 .pdf/.png 同一套依副檔名分流邏輯。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value

    for ext in (".tiff", ".tif"):
        fake_mapping.ExportToTIFF.reset_mock()
        fake_mapping.ExportToPDF.reset_mock()
        adapter.propose_change(
            "C:\\proj\\a.mxd",
            {"action": "export_layout", "output_path": "C:\\out\\d" + ext},
            str(tmp_path / "p.png"),
        )
        fake_mapping.ExportToTIFF.assert_called_once_with(mxd, "C:\\out\\d" + ext)
        fake_mapping.ExportToPDF.assert_not_called()


def test_gdb_dir_name_matches_root_and_fc_paths():
    """_gdb_dir_name 要同時辨識「資料庫根目錄」和「庫內 feature class」兩種格式。」"""
    cases = [
        (r"C:\data\foo.gdb",        ".gdb"),
        (r"C:\data\foo.gdb\roads",  ".gdb"),
        (r"C:\data\foo.gdb\nested\roads",  ".gdb"),
        (r"C:\data\foo.mdb",        ".mdb"),
        (r"C:\data\foo.mdb\buildings", ".mdb"),
        (r"C:\data\foo.accdb",      ".accdb"),
        (r"C:\data\foo.accdb\towns",   ".accdb"),
        ("C:/data/foo.gdb/roads",   ".gdb"),
        (r"C:\data\foo.shp",        ""),
        (r"C:\data\foo.lyr",        ""),
        (r"C:\data\foo.txt",        ""),
    ]
    for path, expected in cases:
        assert _gdb_dir_name(path) == expected, f"失敗於 {path!r}：期待 {expected!r}"


def test_add_layer_accepts_gdb_fc_path(tmp_path):
    """folder-style FC 路徑（C:\\data\\foo.gdb\\roads）也要直接原樣傳給 arcpy.mapping.Layer()。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    fc_path = str(tmp_path / "roads.gdb" / "roads")
    (tmp_path / "roads.gdb" / "roads").mkdir(parents=True)

    adapter.propose_change(
        "C:\\proj\\a.mxd",
        {"action": "add_layer", "data_path": fc_path},
        str(tmp_path / "p.png"),
    )

    fake_mapping.Layer.assert_called_once_with(fc_path)
    fake_mapping.AddLayer.assert_called_once()


def test_calibrate_raster_calls_define_projection_management(tmp_path):
    """calibrate_raster 使用 DefineProjection 為有 world file 的底圖補上投影定義。"""
    fake_arcpy, fake_mapping, _, layers = _make_fake_arcpy(["aerial_photo.jpg"])
    layers[0].dataSource = r"C:\data\aerial_photo.jpg"
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    result = adapter.propose_change(
        "C:\\proj\\a.mxd",
        {"action": "calibrate_raster", "layer": "aerial_photo.jpg", "spatial_reference": 3826},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.management.DefineProjection.assert_called_once_with(
        r"C:\data\aerial_photo.jpg", 3826
    )
    assert result["success"] is True
    assert result["unsupported_options"] == []
    assert "3826" in result["diff_summary"]


def test_calibrate_raster_missing_spatial_reference_raises(tmp_path):
    """calibrate_raster 未指定 spatial_reference 時應拋出 RasterCalibrateError。"""
    from arcgis_automation.adapters.arcpy_legacy_adapter import RasterCalibrateError

    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["aerial_photo.jpg"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(RasterCalibrateError, match="spatial_reference"):
        adapter.propose_change(
            "C:\\proj\\a.mxd",
            {"action": "calibrate_raster", "layer": "aerial_photo.jpg"},
            str(tmp_path / "p.png"),
        )

    fake_arcpy.management.DefineProjection.assert_not_called()


def test_set_label_with_empty_label_classes_returns_unsupported_options(tmp_path):
    """layer.labelClasses 為空 list 時 plan_operations 應明確回報 success=False。"""
    fake_arcpy, fake_mapping, _, layers = _make_fake_arcpy(["roads"])
    layers[0].labelClasses = []
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    result = adapter.propose_change(
        "C:\\proj\\a.mxd",
        {"action": "set_label", "layer": "roads", "params": {"expression": "[NAME]"}},
        str(tmp_path / "p.png"),
    )

    assert result["success"] is False
    assert "labelClasses_empty" in result["unsupported_options"]
    fake_mapping.ExportToPNG.assert_not_called()


def test_ensure_project_path_creates_missing_mxd(tmp_path, monkeypatch):
    """專案檔不存在時 read_state / propose_change / confirm_commit 前自動建空白 .mxd。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    orig_exists = os.path.exists
    monkeypatch.setattr("os.path.exists", lambda p: not p.endswith(".mxd"))
    try:
        adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
        new_mxd = str(tmp_path / "new.mxd")
        adapter.read_state(new_mxd)
        calls = [c[0][0] for c in fake_mapping.MapDocument.call_args_list]
        assert "NEW" in calls
        fake_mapping.MapDocument.return_value.saveACopy.assert_called_once()
    finally:
        monkeypatch.setattr("os.path.exists", orig_exists)
