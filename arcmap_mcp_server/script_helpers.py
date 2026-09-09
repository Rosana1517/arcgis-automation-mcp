# -*- coding: utf-8 -*-
"""ArcMap MCP Server 共享工具常數（Python 2/3 相容）。

此模組包含嵌進 ArcPy 腳本字串的 helper 程式碼與安全序列化函式。
scripts.py 和 test 皆由此匯入，避免單檔過長。
"""
from __future__ import annotations

import json

# 嵌入 ArcPy 腳本的內部 helper 函式（Python 2.7 相容，不用 f-string）
_ADD_LYR_SOURCE_HELPERS = """
def _resolve_add_layer_source(arcpy, data_path):
    if not data_path:
        return data_path
    ext = os.path.splitext(data_path)[1].lower()
    if ext in (".lyr", ".lyrx", ".shp", ".gdb", ".mdb", ".accdb"):
        return data_path
    if ext in (".kml", ".kmz"):
        name = os.path.splitext(os.path.basename(data_path))[0]
        out_dir = os.path.dirname(data_path) or "."
        arcpy.KMLToLayer_conversion(data_path, out_dir, name)
        lyrx = os.path.join(out_dir, name + ".lyr")
        if os.path.exists(lyrx):
            return lyrx
        return data_path
    return data_path

def _add_xy_table(arcpy, df, change_spec):
    table_path = change_spec["table_path"]
    x_field = change_spec["x_field"]
    y_field = change_spec["y_field"]
    z_field = change_spec.get("z_field")
    spatial_reference = change_spec.get("spatial_reference")
    out_layer_name = change_spec.get("out_layer_name", "XYTableOutput")
    # z_field 是 MakeXYEventLayer 自己的第 6 個參數，不需要（也沒有）另一個
    # 工具來補。原本這裡寫成 arcpy.Add XY Z Values_management(...)，函式名稱
    # 中間有空白，整個 helper 區塊都無法 compile，連帶讓
    # _resolve_add_layer_source 也一起失效。
    arcpy.MakeXYEventLayer_management(
        table_path, x_field, y_field, out_layer_name, spatial_reference, z_field)
    arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(out_layer_name))
    return "added xy table: " + out_layer_name
"""


def _safe_repr(obj: object) -> str:
    """把 dict/list/str 轉成字面值，便於嵌入 Python 2/3 相容的 ArcPy 腳本。

    用 json.dumps 保證字元正確轉義，不用 repr()（Python 2/3 行為不一致）。

    ⚠️ 一定要 ensure_ascii=True（預設）：產出純 ASCII + \\uXXXX 轉義。中文路徑
    （本專案根目錄就是「ArcGIS自動化操控」）若用 ensure_ascii=False 直接把中文位元組
    寫進腳本，經 Python3 → payload.json → ArcMap Python 2.7 的 compile(unicode 原始碼)
    邊界時，非 u 前綴的 str 字面值編碼會壞掉，arcpy 收到亂碼路徑 → "Invalid MXD
    filename."（2026-09-07 真機實證）。搭配 runner 注入的 unicode_literals，\\uXXXX
    會被當 unicode 解讀成正確中文。
    """
    return json.dumps(obj, ensure_ascii=True)
