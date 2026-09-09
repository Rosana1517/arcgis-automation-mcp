# -*- coding: utf-8 -*-
"""polygon_to_point 與 kml_export 兩個 action（Legacy 與 Pro 兩條路徑）。

2026-09-01 review 抓到 GUI 有「圖層轉換（面→點）」跟「座標轉換與 KML 匯出」
兩張任務卡，但後端完全沒有對應的 action，選了必定失敗；這裡補上實作的測試。

⚠️ mock.Mock() 會自動生出任何被存取的屬性，所以「呼叫到不存在的 arcpy API」
這種錯誤 mock 是抓不到的——這些測試驗證的是分派與參數傳遞，實際的 arcpy
函式名稱正確與否只能在真機驗證。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import (
    ArcMapLegacyAdapter,
    LayerNotFoundError,
)
from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter
from arcgis_automation.adapters.arcpy_pro_adapter import (
    LayerNotFoundError as ProLayerNotFoundError,
)


def _legacy_arcpy(layer_name, data_source):
    layer = mock.Mock(dataSource=data_source)
    layer.name = layer_name
    fake_mapping = mock.Mock()
    fake_mapping.MapDocument.return_value = mock.Mock()
    fake_mapping.ListDataFrames.return_value = [mock.Mock()]
    fake_mapping.ListLayers.return_value = [layer]
    fake_arcpy = mock.Mock()
    fake_arcpy.mapping = fake_mapping
    fake_arcpy.FeatureToPoint_management = mock.Mock()
    return fake_arcpy, fake_mapping


def _pro_project(layer_name, data_source):
    layer = mock.Mock(dataSource=data_source)
    layer.name = layer_name
    active_map = mock.Mock()
    active_map.listLayers.return_value = [layer]
    project = mock.Mock()
    project.listMaps.return_value = [active_map]
    project.listLayouts.return_value = [mock.Mock()]
    fake_arcpy = mock.Mock()
    fake_arcpy.mp.ArcGISProject.return_value = project
    return fake_arcpy, active_map, layer


# ── polygon_to_point ──────────────────────────────────────────────────────


def test_legacy_polygon_to_point_calls_feature_to_point_and_adds_layer(tmp_path):
    fake_arcpy, fake_mapping = _legacy_arcpy("districts", r"C:\data\districts.shp")
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    out = str(tmp_path / "out" / "pts.shp")

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "polygon_to_point", "input_layer": "districts", "output_path": out},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.FeatureToPoint_management.assert_called_once_with(
        r"C:\data\districts.shp", out, "CENTROID")
    fake_mapping.AddLayer.assert_called_once()
    assert result["success"] is True


def test_legacy_polygon_to_point_honours_explicit_point_location(tmp_path):
    fake_arcpy, _ = _legacy_arcpy("zones", r"C:\data\zones.shp")
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    out = str(tmp_path / "pts.shp")

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "polygon_to_point", "input_layer": "zones",
         "output_path": out, "point_location": "INSIDE"},
        str(tmp_path / "p.png"),
    )

    assert fake_arcpy.FeatureToPoint_management.call_args[0][2] == "INSIDE"


def test_legacy_polygon_to_point_creates_missing_output_directory(tmp_path):
    """arcpy 對不存在的輸出目錄只會丟語意不明的錯，adapter 要先建好。"""
    fake_arcpy, _ = _legacy_arcpy("districts", r"C:\data\districts.shp")
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    out_dir = tmp_path / "deep" / "nested"
    assert not out_dir.exists()

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "polygon_to_point", "input_layer": "districts",
         "output_path": str(out_dir / "pts.shp")},
        str(tmp_path / "p.png"),
    )

    assert out_dir.is_dir()


def test_legacy_polygon_to_point_reports_missing_layer(tmp_path):
    fake_arcpy, fake_mapping = _legacy_arcpy("districts", r"C:\d\x.shp")
    fake_mapping.ListLayers.return_value = []
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(LayerNotFoundError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "polygon_to_point", "input_layer": "nope",
             "output_path": str(tmp_path / "pts.shp")},
            str(tmp_path / "p.png"),
        )


def test_pro_polygon_to_point_calls_feature_to_point_and_adds_layer(tmp_path):
    fake_arcpy, active_map, _ = _pro_project("districts", r"C:\data\districts.shp")
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    out = str(tmp_path / "pts.shp")

    result = adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "polygon_to_point", "input_layer": "districts", "output_path": out},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.management.FeatureToPoint.assert_called_once_with(
        r"C:\data\districts.shp", out, "CENTROID")
    active_map.addDataFromPath.assert_called_once_with(out)
    assert result["success"] is True


def test_pro_polygon_to_point_reports_missing_layer(tmp_path):
    fake_arcpy, active_map, _ = _pro_project("districts", r"C:\d\x.shp")
    active_map.listLayers.return_value = []
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(ProLayerNotFoundError):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "polygon_to_point", "input_layer": "nope",
             "output_path": str(tmp_path / "pts.shp")},
            str(tmp_path / "p.png"),
        )


# ── kml_export ────────────────────────────────────────────────────────────


def test_legacy_kml_export_passes_the_layer_object_not_its_data_source(tmp_path):
    """LayerToKML 吃 layer 物件本身，傳 dataSource 路徑進去會失敗。"""
    fake_arcpy, fake_mapping = _legacy_arcpy("sites", r"C:\data\sites.shp")
    layer = fake_mapping.ListLayers.return_value[0]
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    out = str(tmp_path / "sites.kml")

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "kml_export", "layer": "sites", "output_path": out},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.conversion.LayerToKML.assert_called_once_with(layer, out)
    assert result["success"] is True


@pytest.mark.parametrize("extension", [".shp", ".pdf", ".png", ""])
def test_legacy_kml_export_rejects_non_kml_output(tmp_path, extension):
    fake_arcpy, _ = _legacy_arcpy("sites", r"C:\data\sites.shp")
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(ValueError, match="kml_export"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "kml_export", "layer": "sites",
             "output_path": str(tmp_path / ("out" + extension))},
            str(tmp_path / "p.png"),
        )
    fake_arcpy.conversion.LayerToKML.assert_not_called()


def test_pro_kml_export_passes_the_layer_object(tmp_path):
    fake_arcpy, _, layer = _pro_project("sites", r"C:\data\sites.shp")
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    out = str(tmp_path / "sites.kmz")

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "kml_export", "layer": "sites", "output_path": out},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.conversion.LayerToKML.assert_called_once_with(layer, out)


def test_pro_kml_export_rejects_non_kml_output(tmp_path):
    fake_arcpy, _, _ = _pro_project("sites", r"C:\data\sites.shp")
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(ValueError, match="kml_export"):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "kml_export", "layer": "sites",
             "output_path": str(tmp_path / "out.shp")},
            str(tmp_path / "p.png"),
        )
