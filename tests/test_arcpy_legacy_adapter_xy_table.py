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
    # da.InsertCursor 是 context manager（with ... as cur），用 MagicMock 支援 __enter__
    fake_arcpy.da.InsertCursor.return_value = mock.MagicMock()
    # 新建 feature class 的既有欄位（去重用）；測試環境當作沒有內建欄
    fake_arcpy.ListFields.return_value = []
    return fake_arcpy, fake_mapping, df


def test_add_xy_table_requires_spatial_reference(tmp_path):
    """座標系統不能用猜的——沒給就整個動作直接拒絕，不呼叫任何 arcpy 轉換函式。"""
    fake_arcpy, fake_mapping, _ = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    csv_path = tmp_path / "coords.csv"
    csv_path.write_bytes(b"x,y\n121.5,25.05\n")

    with pytest.raises(SpatialReferenceRequiredError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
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
    """.csv 走快路：CreateFeatureclass + da.InsertCursor 直接建點，不呼叫
    病態慢的 MakeXYEventLayer（2026-09-29 真機實測 CSV 走 MakeXYEventLayer 要 30 分鐘）。"""
    fake_arcpy, fake_mapping, df = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    csv_path = tmp_path / "coords.csv"
    csv_path.write_bytes(b"x,y\n121.5,25.05\n")
    out_dir = tmp_path / "_xy_converted"
    out_fc = out_dir / "pts.shp"

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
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

    fake_arcpy.SpatialReference.assert_called_once_with(4326)
    # 快路：建點 feature class + 用 da.InsertCursor 寫入，不走 MakeXYEventLayer
    fake_arcpy.MakeXYEventLayer_management.assert_not_called()
    fake_arcpy.CreateFeatureclass_management.assert_called_once_with(
        str(out_dir), "pts.shp", "POINT",
        spatial_reference=fake_arcpy.SpatialReference.return_value,
    )
    fake_arcpy.da.InsertCursor.assert_called_once_with(str(out_fc), ["SHAPE@XY"])
    cur = fake_arcpy.da.InsertCursor.return_value.__enter__.return_value
    cur.insertRow.assert_called_once_with([(121.5, 25.05)])
    fake_mapping.Layer.assert_called_once_with(str(out_fc))
    fake_mapping.AddLayer.assert_called_once_with(df, fake_mapping.Layer.return_value)


def test_add_xy_table_csv_preserves_extra_columns_as_fields(tmp_path):
    """X/Y 以外的欄位要保留成屬性欄（欄名 shapefile 合法化、值寫入）。"""
    fake_arcpy, fake_mapping, df = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    csv_path = tmp_path / "coords.csv"
    csv_path.write_bytes(
        "id,name,X,Y\n7,\u53f0\u5317,121.5,25.05\n".encode("utf-8"))

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "add_xy_table", "layer": "pts", "data_path": str(csv_path),
            "x_field": "X", "y_field": "Y", "spatial_reference": 4326,
        },
        str(tmp_path / "p.png"),
    )

    added = [c.args[1] for c in fake_arcpy.AddField_management.call_args_list]
    assert added == ["id", "name"]
    cur = fake_arcpy.da.InsertCursor.return_value.__enter__.return_value
    assert fake_arcpy.da.InsertCursor.call_args.args[1] == ["SHAPE@XY", "id", "name"]
    cur.insertRow.assert_called_once_with([(121.5, 25.05), "7", "\u53f0\u5317"])


def test_add_xy_table_with_excel_sheet_suffix_checks_workbook_existence(tmp_path):
    """Excel 分頁路徑長這樣：file.xlsx\\Sheet1$——存在檢查要驗證活頁簿本身
    （file.xlsx）存在，不是整串路徑當成檔案系統路徑去檢查。"""
    fake_arcpy, fake_mapping, df = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    xlsx_path = tmp_path / "coords.xlsx"
    xlsx_path.write_bytes(b"fake excel file")
    qualified_path = str(xlsx_path) + "\\Sheet1$"

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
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
            str(tmp_path / "a.mxd"),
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


def test_bridge_csv_output_stays_outside_cleaned_temp_directory(tmp_path):
    """Bridge 產生的 CSV 可刪除，但永久點圖層要留在原始資料目錄。"""
    fake_arcpy, fake_mapping, df = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    bridge_dir = tmp_path / "bridge_temp"
    bridge_dir.mkdir()
    csv_path = bridge_dir / "coordinates.csv"
    csv_path.write_bytes(b"x,y\n121.5,25.05\n")
    source_dir = tmp_path / "source"
    expected_out_dir = source_dir / "_xy_converted"

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "add_xy_table",
            "layer": "pts",
            "data_path": str(csv_path),
            "x_field": "x",
            "y_field": "y",
            "spatial_reference": 4326,
            "_arcgis_bridge_xy_output_dir": str(source_dir),
        },
        str(tmp_path / "p.png"),
    )

    fake_arcpy.CreateFeatureclass_management.assert_called_once_with(
        str(expected_out_dir), "pts.shp", "POINT",
        spatial_reference=fake_arcpy.SpatialReference.return_value,
    )
    assert fake_mapping.Layer.call_args.args[0] == str(expected_out_dir / "pts.shp")


def test_add_xy_table_with_unsupported_extension_rejected(tmp_path):
    fake_arcpy, fake_mapping, _ = _make_fake_arcpy()
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    bad_path = tmp_path / "coords.txt"
    bad_path.write_bytes(b"x,y\n1,2\n")

    with pytest.raises(IOError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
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
