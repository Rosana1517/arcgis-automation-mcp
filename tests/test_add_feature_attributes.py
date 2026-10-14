# -*- coding: utf-8 -*-
"""add_feature 的 attributes 參數是否真的寫入 InsertCursor（Legacy + Pro 兩邊）。

2026-09-20 code review 抓到：spec 12 明講 add_feature 的 attributes 是
「可選，附帶屬性」（範例 {"name": "站點A", "id": 1}），但兩個 adapter 的實作
只把 attributes 讀出來就丟掉，InsertCursor 只帶幾何欄位，屬性值完全沒被寫入。
既有測試（test_arcpy_legacy/pro_adapter_editing.py）只測過不帶 attributes 的
POINT 情境，從沒驗證過這條路徑。另外發現 POLYGON/POLYLINE 時 geom_fields 會多
一個 SHAPE@JSON 欄位、但 row 只給一個幾何值，欄位數與值數不匹配——真機上這兩種
幾何型別的 add_feature 必炸，同樣沒被任何測試覆蓋過，這裡一併鎖住修正後的行為。
"""
from __future__ import annotations

from unittest import mock

from arcgis_automation.adapters.arcpy_legacy_adapter import ArcMapLegacyAdapter
from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter


def _legacy_adapter_with_layer(layer_name: str, data_source: str) -> tuple[ArcMapLegacyAdapter, mock.Mock, mock.Mock]:
    layer = mock.Mock()
    layer.name = layer_name
    layer.dataSource = data_source

    fake_mapping = mock.Mock()
    fake_mapping.MapDocument.return_value = mock.Mock()
    fake_mapping.ListDataFrames.return_value = [mock.Mock()]
    fake_mapping.ListLayers.return_value = [layer]

    fake_arcpy = mock.Mock()
    fake_arcpy.mapping = fake_mapping
    fake_arcpy.da = mock.Mock()
    fake_arcpy.da.Editor = mock.Mock()
    mock_cursor = mock.Mock()
    fake_arcpy.da.InsertCursor.return_value = mock_cursor
    return ArcMapLegacyAdapter(arcpy_module=fake_arcpy), fake_arcpy, mock_cursor


def _pro_adapter_with_layer(layer_name: str, data_source: str) -> tuple[ArcPyProAdapter, mock.Mock, mock.Mock]:
    layer = mock.Mock()
    layer.name = layer_name
    layer.dataSource = data_source

    active_map = mock.Mock()
    active_map.listLayers.return_value = [layer]

    project = mock.Mock()
    project.listMaps.return_value = [active_map]
    project.listLayouts.return_value = [mock.Mock()]

    fake_arcpy = mock.Mock()
    fake_arcpy.mp.ArcGISProject.return_value = project
    fake_arcpy.da = mock.Mock()
    mock_cursor = mock.Mock()
    fake_arcpy.da.InsertCursor.return_value = mock_cursor
    return ArcPyProAdapter(arcpy_module=fake_arcpy), fake_arcpy, mock_cursor


def test_legacy_add_feature_writes_attributes_into_cursor_row(tmp_path):
    adapter, fake_arcpy, mock_cursor = _legacy_adapter_with_layer("stations", r"C:\data\stations.shp")

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "add_feature",
            "layer": "stations",
            "points": [[121.5, 25.0]],
            "geometry_type": "POINT",
            "attributes": {"name": "站點A", "id": 1},
        },
        str(tmp_path / "p.png"),
    )

    fields_arg = fake_arcpy.da.InsertCursor.call_args[0][1]
    assert fields_arg == ["SHAPE@", "name", "id"]
    row_arg = mock_cursor.insertRow.call_args[0][0]
    assert row_arg[1:] == ["站點A", 1]


def test_pro_add_feature_writes_attributes_into_cursor_row(tmp_path):
    adapter, fake_arcpy, mock_cursor = _pro_adapter_with_layer("stations", r"C:\data\stations.shp")

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {
            "action": "add_feature",
            "layer": "stations",
            "points": [[121.5, 25.0]],
            "geometry_type": "POINT",
            "attributes": {"name": "站點A", "id": 1},
        },
        str(tmp_path / "p.png"),
    )

    fields_arg = fake_arcpy.da.InsertCursor.call_args[0][1]
    assert fields_arg == ["SHAPE@", "name", "id"]
    row_arg = mock_cursor.insertRow.call_args[0][0]
    assert row_arg[1:] == ["站點A", 1]


def test_legacy_add_feature_polygon_field_count_matches_row_length(tmp_path):
    """POLYGON 幾何：InsertCursor 欄位數必須跟 insertRow 的值數一致，否則真機必炸。"""
    adapter, fake_arcpy, mock_cursor = _legacy_adapter_with_layer("zones", r"C:\data\zones.shp")

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "add_feature",
            "layer": "zones",
            "points": [[[0, 0], [0, 1], [1, 1], [0, 0]]],
            "geometry_type": "POLYGON",
        },
        str(tmp_path / "p.png"),
    )

    fields_arg = fake_arcpy.da.InsertCursor.call_args[0][1]
    row_arg = mock_cursor.insertRow.call_args[0][0]
    assert len(fields_arg) == len(row_arg)


def test_pro_add_feature_polygon_field_count_matches_row_length(tmp_path):
    adapter, fake_arcpy, mock_cursor = _pro_adapter_with_layer("zones", r"C:\data\zones.shp")

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {
            "action": "add_feature",
            "layer": "zones",
            "points": [[[0, 0], [0, 1], [1, 1], [0, 0]]],
            "geometry_type": "POLYGON",
        },
        str(tmp_path / "p.png"),
    )

    fields_arg = fake_arcpy.da.InsertCursor.call_args[0][1]
    row_arg = mock_cursor.insertRow.call_args[0][0]
    assert len(fields_arg) == len(row_arg)
