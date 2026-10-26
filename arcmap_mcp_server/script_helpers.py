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
    # 2026-10-20 與適配器端同步（真機實證）：
    #  1) .accdb 在 ArcGIS Desktop 10.4.1 不存在——CreatePersonalGDB 傳 .accdb
    #     會靜默產出 .mdb，所以任何 .accdb 路徑都解析不到資料集。
    #  2) 地理資料庫「根目錄」不是圖層，Layer() 對它一律拋
    #     ValueError: Object: CreateObject Layer invalid data source。
    # 兩者都要在呼叫 Layer() 前就給出看得懂的錯誤。訊息刻意用 ASCII：這段程式
    # 碼是嵌進 Py2.7 子行程執行的，中文 bytes 在錯誤回傳的 JSON 序列化上會炸
    # （已踩過 'ascii' codec can't decode 的坑）。
    lowered = data_path.lower()
    if ext == ".accdb" or ".accdb\\\\" in lowered or ".accdb/" in lowered:
        raise IOError(
            "add_layer does not support .accdb: ArcGIS Desktop 10.4.1 has no .accdb "
            "format (CreatePersonalGDB silently writes .mdb instead). Use .mdb or a "
            "file geodatabase (.gdb): " + data_path
        )
    if ext in (".gdb", ".mdb") and os.path.exists(data_path):
        raise IOError(
            "add_layer got a geodatabase root, which is not a layer. Pass the feature "
            "class inside it instead, e.g. <gdb>\\\\<feature class>: " + data_path
        )
    if ext in (".lyr", ".lyrx", ".shp", ".gdb", ".mdb"):
        return data_path
    if ext in (".kml", ".kmz"):
        name = os.path.splitext(os.path.basename(data_path))[0]
        out_dir = os.path.dirname(data_path) or "."
        arcpy.conversion.KMLToLayer(data_path, out_dir, name)
        lyrx = os.path.join(out_dir, name + ".lyr")
        if os.path.exists(lyrx):
            return lyrx
        return data_path
    return data_path

def _excel_table_base(table_path):
    # 剝掉 Excel 分頁語法（file.xls\\Sheet1$ -> file.xls），只認「副檔名緊接
    # 分隔符 + sheet」的形態，避免把合法目錄名（如 C:\\Sheets\\a.xls）誤切。
    lowered = table_path.lower()
    for ext in (".xlsx", ".xlsm", ".xlsb", ".xls", ".csv"):
        for sep in ("\\\\", "/"):
            idx = lowered.find(ext + sep + "sheet")
            if idx != -1:
                return table_path[:idx + len(ext)]
    return table_path

def _gp_preview_output(arcpy, output_path):
    # KF-024：propose 模式的 GP 輸出去向。
    # 正式 output_path 只在 confirm_commit 寫入；propose 改導向正式輸出的
    # _arcgis_preview 姊妹目錄，因此 (a) 同 spec 的 propose→commit 不再撞
    # ERROR 000725（輸出已存在），核准閘恢復可用；(b) 核准前磁碟上不會有
    # 正式產物，符合 SPEC S2「提交不可覆寫既有輸出」與「預覽成功後等待人工
    # 批准，批准才提交」。暫存目錄由正式路徑衍生，一定落在政策根內
    # （output_path 已過邊界檢查）。
    # 重複 propose 時先刪掉上一次的暫存產物，避免暫存路徑自身碰撞。
    head, tail = os.path.split(output_path)
    preview_dir = os.path.join(head, "_arcgis_preview")
    if not os.path.exists(preview_dir):
        os.makedirs(preview_dir)
    preview_out = os.path.join(preview_dir, tail)
    if arcpy.Exists(preview_out):
        arcpy.Delete_management(preview_out)
    return preview_out

def _add_xy_table(arcpy, df, change_spec):
    table_path = change_spec["table_path"]
    x_field = change_spec["x_field"]
    y_field = change_spec["y_field"]
    z_field = change_spec.get("z_field")
    spatial_reference = change_spec.get("spatial_reference")
    layer_name = change_spec.get("layer", "XYTableOutput")
    # 輸出目錄：顯式 output_dir / _arcgis_bridge_xy_output_dir 優先（與 adapter
    # 鏈一致）；否則退回 table 所在目錄（先剝分頁語法，否則 dirname 會落在
    # 檔名上、makedirs 直接失敗）。2026-10-15 真機實證：模板鏈 add_xy_table
    # 原本既忽略顯式輸出目錄、又對 Excel 分頁語法算錯 dirname。
    out_dir = (change_spec.get("output_dir")
               or change_spec.get("_arcgis_bridge_xy_output_dir")
               or os.path.join(os.path.dirname(_excel_table_base(table_path)),
                               "_xy_converted"))
    if not os.path.exists(out_dir):
        os.makedirs(out_dir)
    out_fc = os.path.join(out_dir, layer_name + ".shp")
    sr = arcpy.SpatialReference(spatial_reference)
    event_lyr = arcpy.MakeXYEventLayer_management(
        table_path, x_field, y_field, "xy_event_lyr", sr, z_field)
    arcpy.CopyFeatures_management(event_lyr, out_fc)
    new_layer = arcpy.mapping.Layer(out_fc)
    arcpy.mapping.AddLayer(df, new_layer)
    return "added xy table: " + layer_name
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
