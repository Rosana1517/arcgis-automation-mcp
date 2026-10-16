# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter 擴充：編輯與資料結構操作（create_feature_class / add_field 等）。

承接 test_arcpy_legacy_adapter_geoprocessing.py；此檔案專測 editing action。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import (
    ArcMapLegacyAdapter,
    LayerNotFoundError,
)


def _make_fake_arcpy(layer_names):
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
    fake_arcpy.da = mock.Mock()
    fake_arcpy.da.Editor = mock.Mock()
    fake_arcpy.da.InsertCursor = mock.Mock()
    return fake_arcpy, fake_mapping, df, layers


def test_create_feature_class_calls_management_and_adds_layer(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    out_path = str(tmp_path / "zones.shp")

    result = adapter.propose_change(str(tmp_path / "a.mxd"), {"action": "create_feature_class", "output_path": out_path, "geometry_type": "POLYGON", "fields": [{"name": "zone_name", "type": "TEXT"}]}, str(tmp_path / "p.png"))

    assert result["success"] is True
    fake_arcpy.CreateFeatureclass_management.assert_called_once()
    call_args = fake_arcpy.CreateFeatureclass_management.call_args
    assert call_args[0][1] == "zones.shp"
    assert call_args[0][2] == "POLYGON"
    fake_mapping.Layer.assert_called_once_with(out_path)
    fake_mapping.AddLayer.assert_called_once()


def test_create_feature_class_rejects_non_shp_extension(tmp_path):
    fake_arcpy, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(ValueError, match="必須是 .shp 或 .gdb"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "create_feature_class", "output_path": str(tmp_path / "zones.xyz")},
            "C:\\tmp\\p.png",
        )


def test_create_feature_class_rejects_invalid_geometry_type(tmp_path):
    fake_arpy, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arpy)

    with pytest.raises(ValueError, match="不支援"):
        adapter.propose_change(str(tmp_path / "a.mxd"), {"action": "create_feature_class", "output_path": str(tmp_path / "z.shp"), "geometry_type": "CUBE"}, str(tmp_path / "p.png"))


def test_start_editing_calls_editor_and_operation(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["districts"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fc_layer = mock.Mock(dataSource=r"C:\data\districts.shp")
    fake_mapping.ListLayers.return_value = [fc_layer]

    mock_editor = mock.Mock()
    fake_arcpy.da.Editor.return_value = mock_editor

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "start_editing", "layer": "districts"},
        str(tmp_path / "p.png"),
    )

    assert result["success"] is True
    mock_editor.startEditing.assert_called_once()
    mock_editor.startOperation.assert_called_once()


def test_start_editing_layer_not_found_raises(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy([])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(LayerNotFoundError, match="missing"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "start_editing", "layer": "missing"},
            str(tmp_path / "p.png"),
        )


def test_add_field_calls_management_and_returns_success(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["districts"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fc_layer = mock.Mock(dataSource=r"C:\data\districts.shp")
    fake_mapping.ListLayers.return_value = [fc_layer]

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "add_field",
            "layer": "districts",
            "fields": [{"name": "area_sqm", "type": "DOUBLE", "alias": "面積"}],
        },
        str(tmp_path / "p.png"),
    )

    assert result["success"] is True
    fake_arcpy.AddField_management.assert_called_once()
    add_field_call = fake_arcpy.AddField_management.call_args
    assert add_field_call[0][1] == "area_sqm"
    assert add_field_call[0][2] == "DOUBLE"
    fake_arcpy.ChangeFieldAlias_management.assert_called_once()


def test_add_field_rejects_invalid_field_type(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["districts"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fc_layer = mock.Mock(dataSource=r"C:\data\districts.shp")
    fake_mapping.ListLayers.return_value = [fc_layer]

    with pytest.raises(ValueError, match="不支援"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_field", "layer": "districts", "fields": [{"name": "x", "type": "FLOAT"}]},
            str(tmp_path / "p.png"),
        )


def test_add_field_missing_layer_raises(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy([])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(LayerNotFoundError, match="missing"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_field", "layer": "missing", "fields": [{"name": "x", "type": "TEXT"}]},
            str(tmp_path / "p.png"),
        )


def test_export_to_excel_calls_conversion_and_returns_row_count(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["districts"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fc_layer = mock.Mock(dataSource=r"C:\data\districts.shp")
    fake_mapping.ListLayers.return_value = [fc_layer]
    fake_arcpy.GetCount_management.return_value.getOutput.return_value = "42"

    out_path = str(tmp_path / "out.xlsx")

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "export_to_excel",
            "layer": "districts",
            "output_path": out_path,
        },
        str(tmp_path / "p.png"),
    )

    assert result["success"] is True
    fake_arcpy.TableToExcel_conversion.assert_called_once()
    assert "42" in result["diff_summary"]


def test_export_to_excel_rejects_non_excel_extension(tmp_path):
    fake_arcpy, *_ = _make_fake_arcpy(["districts"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(ValueError, match="必須是 .xls 或 .xlsx"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "export_to_excel", "layer": "districts", "output_path": str(tmp_path / "out.csv")},
            "C:\\tmp\\p.png",
        )


def test_add_feature_inserts_geometry(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["districts"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fc_layer = mock.Mock(dataSource=r"C:\data\districts.shp")
    fake_mapping.ListLayers.return_value = [fc_layer]

    mock_cursor = mock.Mock()
    mock_cursor.insertRow.return_value = None
    fake_arcpy.da.InsertCursor.return_value = mock_cursor

    mock_editor = mock.Mock()
    fake_arcpy.da.Editor.return_value = mock_editor

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "add_feature",
            "layer": "districts",
            "points": [[121.5, 25.0]],
            "geometry_type": "POINT",
        },
        str(tmp_path / "p.png"),
    )

    assert result["success"] is True
    assert "inserted 1 features" in result["diff_summary"]
    mock_cursor.insertRow.assert_called_once()
    mock_editor.stopOperation.assert_called_once()
    mock_editor.stopEditing.assert_called_once_with(True)


def test_add_feature_missing_layer_raises(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy([])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(LayerNotFoundError, match="missing"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_feature", "layer": "missing", "points": [[1, 2]]},
            str(tmp_path / "p.png"),
        )


def test_calculate_field_calls_management(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["districts"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fc_layer = mock.Mock(dataSource=r"C:\data\districts.shp")
    fake_mapping.ListLayers.return_value = [fc_layer]

    mock_editor = mock.Mock()
    fake_arcpy.da.Editor.return_value = mock_editor

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "calculate_field",
            "layer": "districts",
            "field": "area_sqm",
            "expression": "!SHAPE.area!",
        },
        str(tmp_path / "p.png"),
    )

    assert result["success"] is True
    fake_arcpy.CalculateField_management.assert_called_once()
    calc_call = fake_arcpy.CalculateField_management.call_args
    assert calc_call[0][1] == "area_sqm"
    assert calc_call[0][2] == "!SHAPE.area!"
    mock_editor.stopOperation.assert_called_once()
    mock_editor.stopEditing.assert_called_once_with(True)


def test_add_legend_returns_unsupported_on_both_adapters(tmp_path):
    from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter

    # Legacy
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    legacy = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    legacy_result = legacy.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "add_legend"},
        str(tmp_path / "p.png"),
    )
    assert legacy_result["success"] is False
    assert "arcpy_mapping_no_add_legend" in legacy_result["unsupported_options"]

    # Pro
    fake_arcpy2 = mock.Mock()
    project = mock.Mock()
    active_map = mock.Mock()
    active_map.listLayers.return_value = [mock.Mock(name="roads")]
    project.listMaps.return_value = [active_map]
    project.listLayouts.return_value = [mock.Mock()]
    fake_arcpy2.mp.ArcGISProject.return_value = project

    pro = ArcPyProAdapter(arcpy_module=fake_arcpy2)
    pro_result = pro.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "add_legend"},
        str(tmp_path / "p.png"),
    )
    assert pro_result["success"] is False
    assert "arcpy_mapping_no_add_legend" in pro_result["unsupported_options"]
