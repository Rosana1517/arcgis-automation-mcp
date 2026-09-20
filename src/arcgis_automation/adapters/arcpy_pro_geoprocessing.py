"""ArcGIS Pro Adapter 擴充：geoprocessing、編輯與圖層轉換 action。

從 arcpy_pro_adapter.py 拆出來維持單檔 300 行上限（ARCH.md 第 11 節）。
內容跟 arcpy_legacy_geoprocessing.py 對應，差別在 Pro 走 arcpy.mp
（active_map.listLayers() / addDataFromPath）而不是 arcpy.mapping。
"""
from __future__ import annotations

import os
from typing import Any

# Pro 這條路徑的 geoprocessing action 清單。arcpy_pro_adapter 匯入後併進
# _SUPPORTED_ACTIONS，避免兩邊各寫一份字串清單而漂移。
PRO_GEOPROCESSING_ACTIONS = frozenset(
    {"buffer", "clip", "intersection", "polygon_to_point", "kml_export"}
)

# 編輯動作（create_feature_class / start_editing / add_feature 等）與資料轉化動作
# （export_to_excel / add_field / calculate_field）。這些是 v1 擴充期新增的功能，
# 跟 geoprocessing 分開管理，讓未來要限制範圍時可以獨立調整。
PRO_EDITING_ACTIONS = frozenset(
    {
        "create_feature_class",
        "start_editing",
        "add_feature",
        "add_field",
        "calculate_field",
        "export_to_excel",
        "add_legend",
    }
)


def apply_geoprocessing(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> str:
    """分派 geoprocessing action，回傳 summary 字串（跟 Pro adapter 其他分支一致）。"""
    action = change_spec["action"]
    if action == "buffer":
        return _buffer(adapter, active_map, change_spec)
    if action == "clip":
        return _clip(adapter, active_map, change_spec)
    if action == "intersection":
        return _intersection(adapter, active_map, change_spec)
    if action == "polygon_to_point":
        return _polygon_to_point(adapter, active_map, change_spec)
    return _kml_export(adapter, active_map, change_spec)


def _layer_path(adapter: Any, active_map: Any, layer_name: str) -> str:
    """在目前地圖中找到圖層，回傳其 dataSource 路徑。"""
    from arcgis_automation.adapters.arcpy_pro_adapter import LayerNotFoundError

    for layer in active_map.listLayers():
        if layer.name == layer_name:
            return layer.dataSource
    raise LayerNotFoundError(f"找不到圖層：{layer_name}")


def _require_output_dir(output_path: str) -> None:
    """arcpy 對不存在的輸出目錄只會丟語意不明的錯，先自己建好。"""
    parent = os.path.dirname(output_path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)


def _buffer(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> str:
    input_layer = change_spec["input_layer"]
    output_path = change_spec["output_path"]
    distance = change_spec.get("distance", "100 Meters")
    dissolve = change_spec.get("dissolve", "ALL")
    fields = change_spec.get("fields")
    _require_output_dir(output_path)
    adapter._arcpy.analysis.Buffer(
        _layer_path(adapter, active_map, input_layer), output_path, distance,
        "FULL", "ROUND", dissolve, fields,
    )
    active_map.addDataFromPath(output_path)
    return f"buffer {input_layer} -> {output_path} (distance={distance})"


def _clip(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> str:
    input_features = change_spec["input_features"]
    clip_features = change_spec["clip_features"]
    output_path = change_spec["output_path"]
    _require_output_dir(output_path)
    adapter._arcpy.analysis.Clip(
        _layer_path(adapter, active_map, input_features),
        _layer_path(adapter, active_map, clip_features),
        output_path,
    )
    active_map.addDataFromPath(output_path)
    return f"clip {input_features} by {clip_features} -> {output_path}"


def _intersection(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> str:
    input_features = change_spec["input_features"]
    join_features = change_spec["join_features"]
    output_path = change_spec["output_path"]
    _require_output_dir(output_path)
    adapter._arcpy.analysis.Intersect(
        [_layer_path(adapter, active_map, input_features),
         _layer_path(adapter, active_map, join_features)],
        output_path,
    )
    active_map.addDataFromPath(output_path)
    return f"intersection {input_features} & {join_features} -> {output_path}"


def _polygon_to_point(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> str:
    """面轉點：每個面要素取一個代表點，輸出成新的點圖層並加進地圖。

    point_location 預設 "CENTROID"（幾何質心，可能落在面之外，適合統計用途）；
    需要保證點一定落在面內時由呼叫端指定 "INSIDE"。
    """
    input_layer = change_spec["input_layer"]
    output_path = change_spec["output_path"]
    point_location = change_spec.get("point_location", "CENTROID")
    _require_output_dir(output_path)
    adapter._arcpy.management.FeatureToPoint(
        _layer_path(adapter, active_map, input_layer), output_path, point_location,
    )
    active_map.addDataFromPath(output_path)
    return f"polygon_to_point {input_layer} -> {output_path} ({point_location})"


def _kml_export(adapter: Any, active_map: Any, change_spec: dict[str, Any]) -> str:
    """把圖層匯出成 KML/KMZ。

    LayerToKML 吃的是 layer 物件本身而不是 dataSource 路徑（跟其他
    geoprocessing 工具不同），所以這裡不走 _layer_path。
    """
    from arcgis_automation.adapters.arcpy_pro_adapter import LayerNotFoundError

    layer_name = change_spec["layer"]
    output_path = change_spec["output_path"]
    extension = os.path.splitext(output_path)[1].lower()
    if extension not in (".kml", ".kmz"):
        raise ValueError(
            f"kml_export 的 output_path 副檔名必須是 .kml 或 .kmz：{output_path}"
        )
    matched = [lo for lo in active_map.listLayers() if lo.name == layer_name]
    if not matched:
        raise LayerNotFoundError(f"找不到圖層：{layer_name}")
    _require_output_dir(output_path)
    adapter._arcpy.conversion.LayerToKML(matched[0], output_path)
    return f"kml_export {layer_name} -> {output_path}"
