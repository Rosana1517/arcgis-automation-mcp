# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter 擴充：create_feature_class / add_field / add_feature / calculate_field / export_to_excel / start_editing，Python 2/3 相容。"""
from __future__ import print_function
from __future__ import unicode_literals

import os

from arcgis_automation.adapters.arcpy_adapter_utils import (
    _ensure_output_dir,
    _make_geometry,
    _normalize_coordinates,
    _validate_calc_expression,
    _validate_where_clause,
    _warm_up_arcpy,
)
from arcgis_automation.errors import GeoprocessingError


def _apply_export_to_excel(self, df, change_spec):
    """把圖層匯出成 Excel 檔案。"""
    layer_name = change_spec["layer"]
    output_path = change_spec["output_path"]
    where_clause = change_spec.get("where_clause")

    layers = self._arcpy.mapping.ListLayers(df, layer_name)
    if not layers:
        from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
        raise LayerNotFoundError("找不到圖層：%s" % layer_name)
    fc = layers[0].dataSource

    out_format = change_spec.get("output_format", "XLS")
    if out_format != "XLS":
        raise ValueError(
            "export_to_excel 在 ArcMap 10.4.1 只支援 XLS：%s" % out_format
        )
    # ArcMap 10.4.1 的 TableToExcel 只吃 .xls。真機 2026-10-18 實證：
    # 同一個資料集寫 .xls 成功（5632 B），寫 .xlsx 一律
    # ERROR 000814 Invalid file type —— .xlsx 是 ArcGIS Pro 的能力，
    # 這裡不能假裝支援（改名 .xls→.xlsx 會產出 Excel 打不開的檔案）。
    if not output_path.lower().endswith(".xls"):
        raise ValueError(
            "export_to_excel 在 ArcMap 10.4.1 只支援 .xls（TableToExcel 對 .xlsx 會回 "
            "ERROR 000814 Invalid file type，.xlsx 需 ArcGIS Pro 後端）：%s" % output_path
        )

    _ensure_output_dir(output_path)
    _validate_where_clause(where_clause)
    # TableToExcel_conversion 的簽名是 (in_table, out_excel_file,
    # use_field_alias_as_column_header=True, use_domain_and_subtype_description=False)
    # ——沒有 field_map / output_format 參數（那是 ArcGIS Pro 的觀念）。輸出格式由
    # 副檔名決定；fields 子集不被支援，需全欄位匯出。舊寫法把 field_map 當第 3 參、
    # "XLSX" 當第 4 參，真機報 ERROR 000800（參數值無效）。
    try:
        self._arcpy.TableToExcel_conversion(fc, output_path)
    except Exception as exc:
        raise GeoprocessingError("export_to_excel 失敗：%s" % exc)

    row_count = None
    try:
        row_count = int(self._arcpy.GetCount_management(fc).getOutput(0))
    except Exception:
        pass

    return {
        "summary": "export_to_excel %s -> %s (rows=%s)"
        % (layer_name, output_path, row_count),
        "unsupported_options": [],
    }


def _apply_add_field(self, df, change_spec):
    """在 feature class 上新增欄位。"""
    layer_name = change_spec["layer"]
    fields = change_spec["fields"]

    layers = self._arcpy.mapping.ListLayers(df, layer_name)
    if not layers:
        from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
        raise LayerNotFoundError("找不到圖層：%s" % layer_name)
    fc = layers[0].dataSource

    added = []
    for field in fields:
        name = field["name"]
        field_type = field["type"]
        if field_type not in ("TEXT", "DOUBLE", "LONG", "SHORT"):
            raise ValueError(
                "add_field 的 field.type 不支援：%s（支援 TEXT/DOUBLE/LONG/SHORT）"
                % field_type
            )
        alias = field.get("alias")
        try:
            self._arcpy.AddField_management(fc, name, field_type)
        except Exception as exc:
            raise GeoprocessingError(
                "add_field 新增欄位 '%s' 失敗：%s" % (name, exc)
            )
        if alias is not None:
            try:
                self._arcpy.ChangeFieldAlias_management(fc, name, alias)
            except Exception:
                pass
        added.append(name)

    return {"summary": "add_field on %s: %s" % (layer_name, added), "unsupported_options": []}


def _apply_calculate_field(self, df, change_spec):
    """計算一個欄位的值（支援 !字段!、!SHAPE.area! 等表達式）。"""
    layer_name = change_spec["layer"]
    field = change_spec["field"]
    expr = change_spec["expression"]
    _validate_calc_expression(expr)

    layers = self._arcpy.mapping.ListLayers(df, layer_name)
    if not layers:
        from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
        raise LayerNotFoundError("找不到圖層：%s" % layer_name)
    fc = layers[0].dataSource

    # CalculateField 對 shapefile / file gdb 可直接執行，不需要 Editor 會話。
    # 舊寫法用 MapDocument("CURRENT")（僅在 ArcMap 應用程式內有效）＋
    # MapDocument("") 的 fallback，在橋接/worker 子行程（無 ArcMap 會話）必炸
    # AssertionError: Invalid MXD filename（真機 2026-10-18 實證）。
    try:
        self._arcpy.CalculateField_management(fc, field, expr, "PYTHON")
    except Exception as exc:
        raise GeoprocessingError("calculate_field 失敗：%s" % exc)

    return {"summary": "calculate_field on %s.%s" % (layer_name, field), "unsupported_options": []}

def _apply_create_feature_class(self, df, change_spec):
    """建立新的 feature class 並加入地圖。"""
    output_path = change_spec["output_path"]
    fields = change_spec.get("fields", [])
    geometry_type = change_spec.get("geometry_type", "POLYGON").upper()

    if geometry_type not in ("POINT", "POLYGON", "LINE", "POLYLINE"):
        raise ValueError(
            "create_feature_class 的 geometry_type 不支援：%s（支援 POINT/POLYGON/LINE/POLYLINE）"
            % geometry_type
        )

    if not output_path.lower().endswith(".shp") and not output_path.lower().endswith(".gdb"):
        raise ValueError(
            "create_feature_class 的 output_path 副檔名必須是 .shp 或 .gdb：%s" % output_path
        )

    _ensure_output_dir(output_path)
    out_workspace = os.path.dirname(os.path.abspath(output_path))
    fc_name = os.path.basename(output_path)

    try:
        self._arcpy.CreateFeatureclass_management(out_workspace, fc_name, geometry_type)
    except Exception as exc:
        raise GeoprocessingError("create_feature_class 失敗：%s" % exc)

    for field in fields:
        name = field["name"]
        ftype = field["type"]
        if ftype not in ("TEXT", "DOUBLE", "LONG", "SHORT"):
            raise ValueError(
                "create_feature_class 的 field.type 不支援：%s" % ftype
            )
        try:
            self._arcpy.AddField_management(output_path, name, ftype)
        except Exception as exc:
            raise GeoprocessingError("add_field '%s' 失敗：%s" % (name, exc))

    new_layer = self._arcpy.mapping.Layer(output_path)
    self._arcpy.mapping.AddLayer(df, new_layer)
    return {"summary": "create_feature_class %s" % output_path, "unsupported_options": []}


def _apply_start_editing(self, df, change_spec):
    """開啟 feature class 的編輯階段。

    編輯階段（da.Editor）是 ArcMap **應用程式內**的概念：真機 2026-10-18 實證
    MapDocument("CURRENT") 在獨立 Py2.7 子行程必失敗（CreateObject cannot open
    map document），而 bridge / worker 每次都開新行程，會話本來就無法延續。
    因此明示不支援，而不是假裝成功。insert/calculate 類操作不需要編輯階段。
    """
    layer_name = change_spec["layer"]

    layers = self._arcpy.mapping.ListLayers(df, layer_name)
    if not layers:
        from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
        raise LayerNotFoundError("找不到圖層：%s" % layer_name)

    return {"summary": "", "unsupported_options": ["edit_session_requires_arcmap_application"]}


def _apply_add_feature(self, df, change_spec):
    """向圖層加入新要素（點 / 多邊形）。"""
    layer_name = change_spec["layer"]
    points = change_spec["points"]
    attributes = change_spec.get("attributes", {})
    geometry_type = change_spec.get("geometry_type", "POLYGON").upper()

    layers = self._arcpy.mapping.ListLayers(df, layer_name)
    if not layers:
        from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
        raise LayerNotFoundError("找不到圖層：%s" % layer_name)
    fc = layers[0].dataSource

    inserted_count = 0
    cursor = None
    # InsertCursor 對 shapefile / file gdb 可直接寫入，不需要 da.Editor 編輯階段
    # （那需要 ArcMap 會話，見 _apply_start_editing 的說明）。
    try:
        _warm_up_arcpy(self._arcpy, fc)
        attribute_fields = list(attributes.keys())
        cursor_fields = ["SHAPE@"] + attribute_fields

        cursor = self._arcpy.da.InsertCursor(fc, cursor_fields)
        for point_set in points:
            normalized = _normalize_coordinates(point_set, geometry_type)
            geometry = _make_geometry(normalized, geometry_type, self._arcpy)
            row = [geometry] + [attributes[name] for name in attribute_fields]
            cursor.insertRow(row)
            inserted_count += 1
    except Exception as exc:
        raise GeoprocessingError("add_feature 失敗：%s" % exc)
    finally:
        if cursor is not None:
            del cursor

    return {
        "summary": "add_feature on %s: inserted %d features"
        % (layer_name, inserted_count),
        "unsupported_options": [],
    }
