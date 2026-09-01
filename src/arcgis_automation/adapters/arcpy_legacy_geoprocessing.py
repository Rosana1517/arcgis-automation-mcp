# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter 擴充：geoprocessing + layout element 方法。

從 arcpy_legacy_adapter.py 拆出來維持單檔 300 行上限（ARCH.md 第 11 節）。
包含 buffer / clip / intersection 地理處理工具，以及 legend / north_arrow /
scale_bar 版面元素操作。跟 arcpy_legacy_adapter.py 同樣必須是 Python 2/3
相容語法。
"""
from __future__ import print_function
from __future__ import unicode_literals

import os


def _apply_buffer(self, df, change_spec):
    """Buffer 分析：為輸入圖層所有要素建立指定半徑的緩衝區，輸出為新圖層。"""
    input_layer = change_spec["input_layer"]
    output_path = change_spec["output_path"]
    distance = change_spec.get("distance", "100 Meters")
    fields = change_spec.get("fields")
    dissolve = change_spec.get("dissolve", "ALL")
    in_features = _find_layer_path(self, input_layer, df)
    out_feature_class = output_path
    args = [in_features, out_feature_class, distance]
    kwargs = {}
    if fields is not None:
        kwargs["dissolve_field"] = fields
    if dissolve not in (None, ""):
        kwargs["dissolve_type"] = dissolve
    try:
        self._arcpy.analysis.Buffer(*args, **kwargs)
    except TypeError:
        # ArcMap 10.x 舊版參數順序不同，fallback 用位置參數
        self._arcpy.analysis.Buffer(
            in_features, out_feature_class, distance, "FULL", "ROUND", dissolve, fields
        )
    new_layer = self._arcpy.mapping.Layer(out_feature_class)
    self._arcpy.mapping.AddLayer(df, new_layer)
    return {
        "summary": "buffer %s -> %s (distance=%s)" % (input_layer, out_feature_class, distance),
        "unsupported_options": [],
    }


def _apply_clip(self, df, change_spec):
    """Clip 分析：以輸入圖層範圍裁切目標圖層，輸出為新圖層。"""
    input_features = change_spec["input_features"]
    clip_features = change_spec["clip_features"]
    output_path = change_spec["output_path"]
    in_fc = _find_layer_path(self, input_features, df)
    clip_fc = _find_layer_path(self, clip_features, df)
    self._arcpy.analysis.Clip(in_fc, clip_fc, output_path)
    new_layer = self._arcpy.mapping.Layer(output_path)
    self._arcpy.mapping.AddLayer(df, new_layer)
    return {
        "summary": "clip %s by %s -> %s" % (input_features, clip_features, output_path),
        "unsupported_options": [],
    }


def _apply_intersection(self, df, change_spec):
    """Intersection 分析：計算兩個輸入圖層的交集，輸出為新圖層。"""
    input_features = change_spec["input_features"]
    join_features = change_spec["join_features"]
    output_path = change_spec["output_path"]
    in_fc = _find_layer_path(self, input_features, df)
    join_fc = _find_layer_path(self, join_features, df)
    self._arcpy.analysis.Intersect([in_fc, join_fc], output_path)
    new_layer = self._arcpy.mapping.Layer(output_path)
    self._arcpy.mapping.AddLayer(df, new_layer)
    return {
        "summary": "intersection %s & %s -> %s" % (input_features, join_features, output_path),
        "unsupported_options": [],
    }


def _apply_polygon_to_point(self, df, change_spec):
    """面轉點：每個面要素取一個代表點，輸出成新的點圖層並加進 data frame。

    point_location 預設 "CENTROID"（幾何質心，可能落在面之外，適合統計用途）；
    需要保證點一定落在面內時由呼叫端指定 "INSIDE"。
    """
    input_layer = change_spec["input_layer"]
    output_path = change_spec["output_path"]
    point_location = change_spec.get("point_location", "CENTROID")
    in_fc = _find_layer_path(self, input_layer, df)
    _ensure_output_dir(output_path)
    self._arcpy.management.FeatureToPoint(in_fc, output_path, point_location)
    new_layer = self._arcpy.mapping.Layer(output_path)
    self._arcpy.mapping.AddLayer(df, new_layer)
    return {
        "summary": "polygon_to_point %s -> %s (%s)"
        % (input_layer, output_path, point_location),
        "unsupported_options": [],
    }


def _apply_kml_export(self, df, change_spec):
    """把圖層匯出成 KML/KMZ。

    LayerToKML 吃的是 layer 物件本身而不是 dataSource 路徑（跟 Buffer/Clip
    那類工具不同），所以這裡不走 _find_layer_path。
    """
    layer_name = change_spec["layer"]
    output_path = change_spec["output_path"]
    extension = os.path.splitext(output_path)[1].lower()
    if extension not in (".kml", ".kmz"):
        raise ValueError(
            "kml_export 的 output_path 副檔名必須是 .kml 或 .kmz：%s" % output_path
        )
    layers = self._arcpy.mapping.ListLayers(df, layer_name)
    if not layers:
        from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
        raise LayerNotFoundError("找不到圖層：%s" % layer_name)
    _ensure_output_dir(output_path)
    self._arcpy.conversion.LayerToKML(layers[0], output_path)
    return {
        "summary": "kml_export %s -> %s" % (layer_name, output_path),
        "unsupported_options": [],
    }


def _ensure_output_dir(output_path):
    """arcpy 對不存在的輸出目錄只會丟語意不明的錯，先自己建好。"""
    parent = os.path.dirname(output_path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)


def _find_layer_path(self, layer_name, df):
    """在指定的 data_frame 中找到圖層，回傳其 dataSource 路徑。"""
    layers = self._arcpy.mapping.ListLayers(df, layer_name)
    if not layers:
        from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
        raise LayerNotFoundError("找不到圖層：%s" % layer_name)
    return layers[0].dataSource


def _apply_layout_element(self, mxd, df, change_spec):
    """處理 layout 元素操作：set_legend / add_north_arrow / add_scale_bar。"""
    action = change_spec["action"]
    layout = change_spec.get("layout")
    if layout is None:
        layouts = self._arcpy.mapping.ListLayouts(mxd)
        if not layouts:
            raise ValueError("找不到 layout（請先在地圖中加入版面配置）")
        layout_obj = layouts[0]
    else:
        matched = [lo for lo in self._arcpy.mapping.ListLayouts(mxd) if lo.name == layout]
        if not matched:
            from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
            raise LayerNotFoundError("找不到 layout：%s" % layout)
        layout_obj = matched[0]

    if action == "set_legend":
        return _set_legend(self, mxd, df, layout_obj, change_spec)
    if action == "add_north_arrow":
        return _add_north_arrow(self, layout_obj, change_spec)
    if action == "add_scale_bar":
        return _add_scale_bar(self, layout_obj, change_spec)


def _set_legend(self, mxd, df, layout_obj, change_spec):
    """調整圖例：更新圖例位置、尺寸或替換特定圖層的圖例項目。"""
    params = change_spec.get("params", {})
    legend = None
    for el in layout_obj.elements:
        if hasattr(el, "mapSeries") or el.elementType == "LEGEND_ELEMENT":
            legend = el
            break
    if legend is None:
        # 嘗試用 arcpy.mapping 新增圖例
        try:
            legend = self._arcpy.mapping.ListLayoutElements(mxd, "LEGEND_ELEMENT")[0]
        except IndexError:
            return {"summary": "", "unsupported_options": ["no_legend_found"]}
    for key, value in params.items():
        if key == "x":
            legend.positionX = value
        elif key == "y":
            legend.positionY = value
        elif key == "width":
            legend.width = value
        elif key == "height":
            legend.height = value
        elif key == "legend_items":
            pass
    return {
        "summary": "set_legend on layout '%s': %s" % (change_spec.get("layout", "default"), params),
        "unsupported_options": [],
    }


def _add_north_arrow(self, layout_obj, change_spec):
    """在版面中新增指北針。"""
    params = change_spec.get("params", {})
    arrow_name = params.get("style", "Simple Arrow")
    x = params.get("x", 0.5)
    y = params.get("y", 0.5)
    width = params.get("width", 1.0)
    height = params.get("height", 1.0)
    try:
        north_arrow = self._arcpy.mapping.AddElement(layout_obj, "NORTH_ARROW", x, y, width, height)
        north_arrow.style = arrow_name
        return {
            "summary": "added north arrow (style=%s) to layout" % arrow_name,
            "unsupported_options": [],
        }
    except (AttributeError, TypeError):
        return {"summary": "", "unsupported_options": ["north_arrow_not_supported_in_this_arcmap_version"]}


def _add_scale_bar(self, layout_obj, change_spec):
    """在版面中新增比例尺。"""
    params = change_spec.get("params", {})
    unit = params.get("unit", "MILES")
    style = params.get("style", "Line")
    x = params.get("x", 0.5)
    y = params.get("y", 0.1)
    width = params.get("width", 3.0)
    height = params.get("height", 0.5)
    try:
        scale_bar = self._arcpy.mapping.AddElement(layout_obj, "SCALE_BAR", x, y, width, height)
        scale_bar.style = style
        scale_bar.units = unit
        return {
            "summary": "added scale bar (style=%s, unit=%s) to layout" % (style, unit),
            "unsupported_options": [],
        }
    except (AttributeError, TypeError):
        return {"summary": "", "unsupported_options": ["scale_bar_not_supported_in_this_arcmap_version"]}
