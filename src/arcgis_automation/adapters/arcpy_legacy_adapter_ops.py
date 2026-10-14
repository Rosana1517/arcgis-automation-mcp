# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter 的 symbol / raster 操作實作。

從 arcpy_legacy_adapter.py 拆出（KF-001 拆檔 7/8、8/8 之前的檔案尺寸釘）：
原本 set_symbology / calibrate_raster 是 ArcMapLegacyAdapter 的私有方法，
但兩者只用到 self._arcpy，不需要綁定實例，抽成模組層函式後主檔降到 300 行以下。

Python 2/3 相容語法（不用型別註解、不用 f-string）。RasterCalibrateError 與
_SUPPORTED_SYMBOLOGY_PARAM 的定義集中在本模組，再由 arcpy_legacy_adapter 重新
匯出，避免與主檔形成循環匯入（主檔匯入本模組、本模組不回頭匯入主檔）。
"""
from __future__ import unicode_literals


class RasterCalibrateError(Exception):
    """calibrate_raster 沒指定 spatial_reference（座標系統 WKID）。

    座標系統不能用猜的——猜錯的話每個點位都會偏移到錯的地方，而且技術上
    完全不會報錯（看起來成功，實際上位置全錯），比直接失敗更危險，所以整個
    動作要在呼叫 arcpy 之前就明確拒絕，逼呼叫端把座標系統講清楚。
    """
    pass


_SUPPORTED_SYMBOLOGY_PARAM = "symbology_layer_file"


def apply_symbology(arcpy_module, df, layer, change_spec):
    """set_symbology：只接受 symbology_layer_file 一種參數，其餘視為不支援選項。"""
    params = change_spec["params"]
    unsupported = sorted(k for k in params if k != _SUPPORTED_SYMBOLOGY_PARAM)
    if unsupported:
        return {"summary": "", "unsupported_options": unsupported}
    source_layer = arcpy_module.mapping.Layer(params[_SUPPORTED_SYMBOLOGY_PARAM])
    arcpy_module.mapping.UpdateLayer(df, layer, source_layer, True)
    return {
        "summary": "set_symbology on %s via %s"
        % (change_spec["layer"], params[_SUPPORTED_SYMBOLOGY_PARAM]),
        "unsupported_options": [],
    }


def calibrate_raster(arcpy_module, layer, change_spec):
    """calibrate_raster：座標系統為必填，不接受預設值（詳見 RasterCalibrateError）。"""
    spatial_reference = change_spec.get("spatial_reference")
    if not spatial_reference:
        raise RasterCalibrateError(
            "calibrate_raster 必須指定 spatial_reference（座標系統 WKID，例如 4326=WGS84、3826=TWD97 TM2），不接受預設值：%s"
            % change_spec
        )
    arcpy_module.management.DefineProjection(layer.dataSource, spatial_reference)
    return {
        "summary": "calibrate_raster on %s with WKID %s"
        % (change_spec["layer"], spatial_reference),
        "unsupported_options": [],
    }
