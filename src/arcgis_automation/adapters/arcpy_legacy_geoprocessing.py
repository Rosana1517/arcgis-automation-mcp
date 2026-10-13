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

from arcgis_automation.adapters.arcpy_adapter_utils import _ensure_output_dir
from arcgis_automation.adapters.arcpy_legacy_kml_fallback import generate_kml_from_layer


def _assert_output_available(arcpy_module, output_path):
    """ArcMap 工具預設拒絕覆寫既有輸出，包含 shapefile sidecars。"""
    candidates = [output_path]
    if os.path.splitext(output_path)[1].lower() == ".shp":
        base = os.path.splitext(output_path)[0]
        candidates.extend(base + suffix for suffix in (".dbf", ".shx", ".prj", ".cpg"))
    arcpy_exists = arcpy_module.Exists(output_path)
    if any(os.path.exists(path) for path in candidates) or (
        isinstance(arcpy_exists, bool) and arcpy_exists
    ):
        raise IOError("輸出已存在，拒絕覆寫：%s" % output_path)


def _apply_buffer(self, df, change_spec):
    """Buffer 分析：為輸入圖層所有要素建立指定半徑的緩衝區，輸出為新圖層。"""
    input_layer = change_spec["input_layer"]
    output_path = change_spec["output_path"]
    distance = change_spec.get("distance", "100 Meters")
    fields = change_spec.get("fields")
    dissolve = change_spec.get("dissolve", "ALL")
    in_features = _find_layer_path(self, input_layer, df)
    out_feature_class = output_path
    _assert_output_available(self._arcpy, out_feature_class)
    args = [in_features, out_feature_class, distance]
    kwargs = {}
    if fields is not None:
        kwargs["dissolve_field"] = fields
    if dissolve not in (None, ""):
        kwargs["dissolve_type"] = dissolve
    self._arcpy.env.overwriteOutput = False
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
    _assert_output_available(self._arcpy, output_path)
    self._arcpy.env.overwriteOutput = False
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
    _assert_output_available(self._arcpy, output_path)
    self._arcpy.env.overwriteOutput = False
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
    _assert_output_available(self._arcpy, output_path)
    self._arcpy.env.overwriteOutput = False
    self._arcpy.FeatureToPoint_management(in_fc, output_path, point_location)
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

    ⚠️ 真機限制：ArcMap 10.3 的 LayerToKML 無法處理任何 input type
    （shapefile、GDB FC、path string 一律回 ERROR 000814）。
    底層 KML engine 在此版本無效，改以 pure-Python 讀取座標 + ElementTree
    產生合法 KML 內容作為 fallback。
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
    lyr = layers[0]
    _ensure_output_dir(output_path)
    _assert_output_available(self._arcpy, output_path)
    self._arcpy.env.overwriteOutput = False

    # 優先嘗試原生的 LayerToKML（某些 ArcGIS 版本仍可運作）。
    try:
        self._arcpy.conversion.LayerToKML(lyr, output_path)
    except Exception:
        # LayerToKML 失敗（ArcMap 10.3 已知錯誤 000814），改用 pure-Python fallback。
        generate_kml_from_layer(self, lyr, output_path, extension)

    return {
        "summary": "kml_export %s -> %s" % (layer_name, output_path),
        "unsupported_options": [],
    }


def _find_layer_path(self, layer_name, df):
    """在指定的 data_frame 中找到圖層，回傳其 dataSource 路徑。"""
    layers = self._arcpy.mapping.ListLayers(df, layer_name)
    if not layers:
        from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
        raise LayerNotFoundError("找不到圖層：%s" % layer_name)
    return layers[0].dataSource




# ── 版面元素 ────────────────────────────────────────────────────────────────
#
# ⚠️ 2026-09-03 在本機 ArcMap 10.3 實測後重寫。原本的實作有三個錯誤，全部是
# 把 ArcGIS Pro（arcpy.mp）的觀念套到 ArcMap（arcpy.mapping）上：
#
#   1. arcpy.mapping.ListLayouts 不存在。「多個 layout」是 Pro 的概念，
#      一份 .mxd 只有唯一一個 page layout，所以沒有 layout 名稱要選。
#   2. arcpy.mapping.AddElement 不存在。ArcMap 的 arcpy【無法新增版面元素】，
#      只能列出並修改 .mxd 裡已經存在的，所以動作從 add_* 改名為 set_*。
#   3. 位置與尺寸屬性是 elementPositionX / elementPositionY / elementWidth /
#      elementHeight，不是 Pro 的 positionX / positionY / width / height。
#
# 合法的 element_type 只有六種（實測 ListLayoutElements 的錯誤訊息）：
#   MAPSURROUND_ELEMENT / GRAPHIC_ELEMENT / LEGEND_ELEMENT /
#   TEXT_ELEMENT / PICTURE_ELEMENT / DATAFRAME_ELEMENT
# 沒有 NORTH_ARROW_ELEMENT 或 SCALE_BAR_ELEMENT——指北針與比例尺都是
# MAPSURROUND_ELEMENT，只能靠元素的 name 分辨。

# params 的鍵 -> ArcMap 的實際屬性名
_ELEMENT_POSITION_ATTRS = {
    "x": "elementPositionX",
    "y": "elementPositionY",
    "width": "elementWidth",
    "height": "elementHeight",
}

# 沒給 element_name 時，用這些關鍵字去比對元素名稱來猜是哪一個 mapsurround
_MAPSURROUND_KEYWORDS = {
    "set_north_arrow": ("north", "arrow", "指北", "方位"),
    "set_scale_bar": ("scale", "比例"),
}

_MAPSURROUND_LABELS = {
    "set_north_arrow": "指北針",
    "set_scale_bar": "比例尺",
}


def _apply_layout_element(self, mxd, change_spec):
    """調整 .mxd 版面中【已經存在】的元素：set_legend / set_north_arrow / set_scale_bar。"""
    action = change_spec["action"]
    if action == "set_legend":
        return _set_legend(self, mxd, change_spec)
    return _set_mapsurround(self, mxd, change_spec)


def _apply_element_params(element, params, summary_label):
    """把 params 套到版面元素上，未知的鍵回報成 unsupported_options。"""
    applied = {}
    unsupported = []
    for key, value in params.items():
        attr = _ELEMENT_POSITION_ATTRS.get(key)
        if attr is not None:
            setattr(element, attr, value)
            applied[key] = value
        elif key == "title" and hasattr(element, "title"):
            element.title = value
            applied[key] = value
        else:
            unsupported.append(key)
    return {
        "summary": "%s on '%s': %s" % (summary_label, element.name, applied),
        "unsupported_options": sorted(unsupported),
    }


def _set_legend(self, mxd, change_spec):
    """調整既有圖例的位置、尺寸或標題。"""
    element_name = change_spec.get("element_name")
    legends = self._arcpy.mapping.ListLayoutElements(mxd, "LEGEND_ELEMENT")
    if element_name is not None:
        legends = [el for el in legends if el.name == element_name]
    if not legends:
        return {
            "summary": "",
            # ArcMap 無法用 arcpy 新增圖例，只能請使用者先在 .mxd 版面裡放好
            "unsupported_options": ["legend_not_found_in_layout"],
        }
    return _apply_element_params(legends[0], change_spec.get("params", {}), "set_legend")


def _set_mapsurround(self, mxd, change_spec):
    """調整既有的指北針或比例尺（兩者在 ArcMap 都是 MAPSURROUND_ELEMENT）。"""
    action = change_spec["action"]
    label = _MAPSURROUND_LABELS[action]
    element_name = change_spec.get("element_name")
    elements = self._arcpy.mapping.ListLayoutElements(mxd, "MAPSURROUND_ELEMENT")

    if element_name is not None:
        matched = [el for el in elements if el.name == element_name]
    else:
        keywords = _MAPSURROUND_KEYWORDS[action]
        matched = [
            el for el in elements
            if any(kw in (el.name or "").lower() for kw in keywords)
        ]

    if not matched:
        # 把版面裡實際有哪些元素一起回報，使用者才知道 element_name 該填什麼，
        # 而不是只看到一句「找不到」。
        available = [el.name for el in elements]
        return {
            "summary": "",
            "unsupported_options": [
                "%s_not_found_in_layout" % action,
                "available_mapsurround_elements=%s" % (available,),
            ],
        }
    return _apply_element_params(matched[0], change_spec.get("params", {}), label)
