"""spec: arcgis-automation-v1-spec.md Child Issue #5，2026-08-29 新增 add_xy_table。

從 test_arcpy_legacy_adapter.py 拆出來——維持 300 行上限（ARCH.md 第 11 節），
這幾個測試專門測 Excel/CSV 座標表格轉點圖層這個新 action。

本機沒有 ArcMap 可測，用假的 arcpy.mapping/arcpy.management module 驗證邏輯。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import (
    ArcMapLegacyAdapter,
    SpatialReferenceRequiredError,
)


def _make_fake_arcpy():
    df = mock.Mock()
    fake_mapping = mock.Mock()
    fake_mapping.MapDocument.return_value = mock.Mock()
    fake_mapping.ListDataFrames.return_value = [df]

    fake_arcpy = mock.Mock()
    fake_arcpy.mapping = fake_mapping
    return fake_arcpy, fake_mapping, df


def test_add_xy_table_requires_spatial_reference(tmp_path):
    """座標系統不能用猜的——沒給就整個動作直接拒絕，不呼叫任何 arcpy 轉換函式。"""
    fake_arcpy, fake_mapping, _ = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    csv_path = tmp_path / "coords.csv"
    csv_path.write_bytes(b"x,y\n121.5,25.05\n")

    with pytest.raises(SpatialReferenceRequiredError):
        adapter.propose_change(
            "C:\\proj\\a.mxd",
            {
                "action": "add_xy_table",
                "layer": "pts",
                "data_path": str(csv_path),
                "x_field": "x",
                "y_field": "y",
            },
            str(tmp_path / "p.png"),
        )

    fake_arcpy.MakeXYEventLayer_management.assert_not_called()


def test_add_xy_table_with_csv_creates_point_layer(tmp_path):
    fake_arcpy, fake_mapping, df = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    csv_path = tmp_path / "coords.csv"
    csv_path.write_bytes(b"x,y\n121.5,25.05\n")
    out_fc = tmp_path / "_xy_converted" / "pts.shp"

    adapter.propose_change(
        "C:\\proj\\a.mxd",
        {
            "action": "add_xy_table",
            "layer": "pts",
            "data_path": str(csv_path),
            "x_field": "x",
            "y_field": "y",
            "spatial_reference": 4326,
        },
        str(tmp_path / "p.png"),
    )

    # ArcMap 10.3 沒有 XYTableToPoint（10.4+ 才有），改用 MakeXYEventLayer +
    # CopyFeatures 這組在 10.3 就存在的 API 組合——真機驗證見 project_state.md。
    fake_arcpy.SpatialReference.assert_called_once_with(4326)
    fake_arcpy.MakeXYEventLayer_management.assert_called_once_with(
        str(csv_path), "x", "y", "xy_event_lyr", fake_arcpy.SpatialReference.return_value
    )
    fake_arcpy.CopyFeatures_management.assert_called_once_with(
        fake_arcpy.MakeXYEventLayer_management.return_value, str(out_fc)
    )
    fake_mapping.Layer.assert_called_once_with(str(out_fc))
    fake_mapping.AddLayer.assert_called_once_with(df, fake_mapping.Layer.return_value)


def test_add_xy_table_with_excel_sheet_suffix_checks_workbook_existence(tmp_path):
    """Excel 分頁路徑長這樣：file.xlsx\\Sheet1$——存在檢查要驗證活頁簿本身
    （file.xlsx）存在，不是整串路徑當成檔案系統路徑去檢查。"""
    fake_arcpy, fake_mapping, df = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    xlsx_path = tmp_path / "coords.xlsx"
    xlsx_path.write_bytes(b"fake excel file")
    qualified_path = str(xlsx_path) + "\\Sheet1$"

    adapter.propose_change(
        "C:\\proj\\a.mxd",
        {
            "action": "add_xy_table",
            "layer": "pts",
            "data_path": qualified_path,
            "x_field": "x",
            "y_field": "y",
            "spatial_reference": 3826,
        },
        str(tmp_path / "p.png"),
    )

    # data_path 傳給 MakeXYEventLayer 時要保留完整的分頁限定路徑，只有存在檢查
    # 那一步才切掉 Sheet1$。
    fake_arcpy.MakeXYEventLayer_management.assert_called_once()
    called_args = fake_arcpy.MakeXYEventLayer_management.call_args[0]
    assert called_args[0] == qualified_path


def test_add_xy_table_with_nonexistent_workbook_raises(tmp_path):
    fake_arcpy, fake_mapping, _ = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(IOError):
        adapter.propose_change(
            "C:\\proj\\a.mxd",
            {
                "action": "add_xy_table",
                "layer": "pts",
                "data_path": str(tmp_path / "does-not-exist.xlsx") + "\\Sheet1$",
                "x_field": "x",
                "y_field": "y",
                "spatial_reference": 4326,
            },
            str(tmp_path / "p.png"),
        )

    fake_arcpy.MakeXYEventLayer_management.assert_not_called()


def test_add_xy_table_with_unsupported_extension_rejected(tmp_path):
    fake_arcpy, fake_mapping, _ = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    bad_path = tmp_path / "coords.txt"
    bad_path.write_bytes(b"x,y\n1,2\n")

    with pytest.raises(IOError):
        adapter.propose_change(
            "C:\\proj\\a.mxd",
            {
                "action": "add_xy_table",
                "layer": "pts",
                "data_path": str(bad_path),
                "x_field": "x",
                "y_field": "y",
                "spatial_reference": 4326,
            },
            str(tmp_path / "p.png"),
        )

    fake_arcpy.MakeXYEventLayer_management.assert_not_called()
