# -*- coding: utf-8 -*-
"""ArcGIS Pro Adapter 擴充：編輯與資料結構操作。

從 arcpy_pro_adapter.py 拆出來維持單檔 300 行上限（ARCH.md 第 11 節）。
包含 create_feature_class / start_editing / add_feature / add_field /
calculate_field / export_to_excel 等功能。
"""
from __future__ import annotations

import os
from typing import Any

from arcgis_automation.adapters.arcpy_adapter_utils import (
    _require_output_dir,
    _make_geometry,
    _normalize_coordinates,
    _validate_calc_expression,
    _validate_where_clause,
)
from arcgis_automation.errors import GeoprocessingError


def apply_editing(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> dict[str, Any]:
    """分派 editing action，回傳 dict（含 summary + unsupported_options）。"""
    action = change_spec["action"]
    if action == "create_feature_class":
        return _create_feature_class(adapter, active_map, change_spec)
    if action == "start_editing":
        return _start_editing(adapter, active_map, change_spec)
    if action == "add_feature":
        return _add_feature(adapter, active_map, change_spec)
    if action == "add_field":
        return _add_field(adapter, active_map, change_spec)
    if action == "calculate_field":
        return _calculate_field(adapter, active_map, change_spec)
    if action == "export_to_excel":
        return _export_to_excel(adapter, active_map, change_spec)
    # add_legend 在此統一處理（不在上述分支裡），回傳 unsupported dict
    return {"summary": "", "unsupported_options": ["arcpy_mapping_no_add_legend"]}


def _layer_path(adapter: Any, active_map: Any, layer_name: str) -> str:
    """在目前地圖中找到圖層，回傳其 dataSource 路徑。"""
    from arcgis_automation.adapters.arcpy_pro_adapter import LayerNotFoundError

    for layer in active_map.listLayers():
        if layer.name == layer_name:
            return layer.dataSource
    raise LayerNotFoundError(f"找不到圖層：{layer_name}")


def _create_feature_class(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> dict[str, Any]:
    output_path = change_spec["output_path"]
    geometry_type = change_spec.get("geometry_type", "POLYGON").upper()
    spatial_reference = change_spec.get("spatial_reference")

    if geometry_type not in ("POINT", "POLYGON", "LINE", "POLYLINE"):
        raise ValueError(
            "create_feature_class 的 geometry_type 不支援：%s（支援 POINT/POLYGON/LINE/POLYLINE）"
            % geometry_type
        )
    if not output_path.lower().endswith(".shp") and not output_path.lower().endswith(".gdb"):
        raise ValueError(
            "create_feature_class 的 output_path 副檔名必須是 .shp 或 .gdb：%s" % output_path
        )
    _require_output_dir(output_path)

    try:
        args = [os.path.dirname(os.path.abspath(output_path)),
                os.path.basename(output_path),
                geometry_type]
        if spatial_reference is not None:
            sr = adapter._arcpy.SpatialReference(spatial_reference)
            kwargs = {"spatial_reference": sr}
        else:
            kwargs = {}
        adapter._arcpy.management.CreateFeatureclass(*args, **kwargs)
    except Exception as exc:
        raise GeoprocessingError("create_feature_class 失敗：%s" % exc) from exc

    fields = change_spec.get("fields", [])
    fc_path = output_path if output_path.lower().endswith(".shp") else output_path
    for field in fields:
        name = field["name"]
        ftype = field["type"]
        if ftype not in ("TEXT", "DOUBLE", "LONG", "SHORT"):
            raise ValueError("create_feature_class 的 field.type 不支援：%s" % ftype)
        try:
            adapter._arcpy.management.AddField(fc_path, name, ftype)
        except Exception as exc:
            raise GeoprocessingError("add_field '%s' 失敗：%s" % (name, exc)) from exc

    active_map.addDataFromPath(output_path)
    return {"summary": "create_feature_class %s" % output_path, "unsupported_options": []}


def _start_editing(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> dict[str, Any]:
    layer_name = change_spec["layer"]
    fc = _layer_path(adapter, active_map, layer_name)
    try:
        ws = os.path.dirname(fc)
        # Pro 端用 management.StartEditing 啟動會話
        adapter._arcpy.management.StartEditing(ws, False)
        adapter._arcpy.management.StartOperation()
    except Exception as exc:
        raise GeoprocessingError("start_editing 失敗：%s" % exc) from exc
    return {"summary": "start_editing %s" % layer_name, "unsupported_options": []}


def _add_feature(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> dict[str, Any]:
    layer_name = change_spec["layer"]
    points = change_spec["points"]
    attributes = change_spec.get("attributes", {})
    geometry_type = change_spec.get("geometry_type", "POLYGON").upper()
    fc = _layer_path(adapter, active_map, layer_name)

    inserted_count = 0
    editing_started = False
    try:
        ws = os.path.dirname(fc)
        adapter._arcpy.management.StartEditing(ws, False)
        editing_started = True
        adapter._arcpy.management.StartOperation()

        attribute_fields = list(attributes.keys())
        cursor_fields = ["SHAPE@"] + attribute_fields

        cursor = adapter._arcpy.da.InsertCursor(fc, cursor_fields)
        for point_set in points:
            normalized = _normalize_coordinates(point_set, geometry_type)
            geometry = _make_geometry(normalized, geometry_type, adapter._arcpy)
            row = [geometry] + [attributes[name] for name in attribute_fields]
            cursor.insertRow(row)
            inserted_count += 1
    except Exception as exc:
        raise GeoprocessingError("add_feature 失敗：%s" % exc) from exc
    finally:
        if editing_started:
            try:
                adapter._arcpy.management.StopOperation()
                adapter._arcpy.management.StopEditing(True)
            except Exception:
                pass

    return {
        "summary": "add_feature on %s: inserted %d features"
        % (layer_name, inserted_count),
        "unsupported_options": [],
    }


def _add_field(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> dict[str, Any]:
    layer_name = change_spec["layer"]
    fields = change_spec["fields"]
    fc = _layer_path(adapter, active_map, layer_name)

    added = []
    for field in fields:
        name = field["name"]
        ftype = field["type"]
        if ftype not in ("TEXT", "DOUBLE", "LONG", "SHORT"):
            raise ValueError(
                "add_field 的 field.type 不支援：%s（支援 TEXT/DOUBLE/LONG/SHORT）"
                % ftype
            )
        alias = field.get("alias")
        try:
            adapter._arcpy.management.AddField(fc, name, ftype)
        except Exception as exc:
            raise GeoprocessingError("add_field 新增欄位 '%s' 失敗：%s" % (name, exc)) from exc
        if alias is not None:
            try:
                adapter._arcpy.management.AlterField(fc, name, alias=alias)
            except Exception:
                pass
        added.append(name)

    return {"summary": "add_field on %s: %s" % (layer_name, added), "unsupported_options": []}


def _calculate_field(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> dict[str, Any]:
    layer_name = change_spec["layer"]
    field = change_spec["field"]
    expr = change_spec["expression"]
    fc = _layer_path(adapter, active_map, layer_name)
    expression_type = change_spec.get("expression_type", "PYTHON_9.3")
    _validate_calc_expression(expr)

    try:
        adapter._arcpy.management.CalculateField(fc, field, expr, expression_type)
    except Exception as exc:
        raise GeoprocessingError("calculate_field 失敗：%s" % exc) from exc

    return {"summary": "calculate_field on %s.%s" % (layer_name, field), "unsupported_options": []}


def _export_to_excel(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> dict[str, Any]:
    layer_name = change_spec["layer"]
    output_path = change_spec["output_path"]
    fields = change_spec.get("fields")
    where_clause = change_spec.get("where_clause")
    fc = _layer_path(adapter, active_map, layer_name)

    out_format = change_spec.get("output_format", "XLSX")
    if out_format not in ("XLS", "XLSX"):
        raise ValueError("export_to_excel 的 output_format 只接受 XLS 或 XLSX：%s" % out_format)
    if not output_path.lower().endswith((".xls", ".xlsx")):
        raise ValueError("export_to_excel 的 output_path 副檔名必須是 .xls 或 .xlsx：%s" % output_path)

    _require_output_dir(output_path)
    _validate_where_clause(where_clause)
    field_map = None
    if fields is not None:
        field_map = ";".join(fields)

    try:
        adapter._arcpy.conversion.TableToExcel(fc, output_path, field_map, out_format)
    except Exception as exc:
        raise GeoprocessingError("export_to_excel 失敗：%s" % exc) from exc

    row_count = None
    try:
        row_count = int(adapter._arcpy.GetCount_management(fc).getOutput(0))
    except Exception:
        pass

    return {
        "summary": "export_to_excel %s -> %s (rows=%s)" % (layer_name, output_path, row_count),
        "unsupported_options": [],
    }
