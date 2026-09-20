# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter 專用：add_layer/add_xy_table 的資料來源解析邏輯。

從 arcpy_legacy_adapter.py 拆出來維持 300 行上限（ARCH.md 第 11 節檔案上限規則）。
只給 arcpy_legacy_adapter.py 用，刻意不共用給 Pro（兩個 Adapter 互不匯入對方，
見 ARCH.md 第 6 節模組劃分）——Pro 需要的同類邏輯獨立寫在
arcpy_pro_data_sources.py，兩邊各自維護。

跟 arcpy_legacy_adapter.py 一樣必須是 Python 2/3 相容語法（不用型別註解、
不用 f-string），最終要跑在 ArcMap 內建的 Python 2.7 環境下。
"""
from __future__ import unicode_literals

import os
import re

from arcgis_automation.adapters.arcpy_adapter_utils import _validate_where_clause

# add_layer 接受的格式，2026-08-29 從 .lyr-only 放寬——根查發現當初卡死是這台
# 開發機的授權子系統壞死，不是原始資料集本身有問題，已在授權正常的 ArcMap
# 10.4.1 機器上真機驗證過 .shp 直接呼叫安全（見 arcpy_legacy_adapter.py 模組
# 說明跟 project_state.md 2026-08-29 紀錄）。2026-08-29 補充 .gdb/.mdb/.accdb：
# ArcMap 的 arcpy.mapping.Layer() 接受地理資料庫路徑（folder-style，如
# C:\data\foo.gdb\roads），arcpy 會自動解析為 feature class，不需要特別轉換。
#
# 副檔名契約（add_layer）：
#   .lyr、.lyrx  → 直接 Layer()
#   .shp         → 直接 Layer()（ArcMap 原生支援）
#   .kml、.kmz   → KMLToLayer_conversion → .lyr
#   .gdb、.mdb、.accdb → 直接 Layer()（folder-style 自動解析為 FC）
#   其餘         → 拋 IOError，訊息包含完整支援清單
_DIRECT_LAYER_EXTENSIONS = (".lyr", ".lyrx")
_RAW_VECTOR_EXTENSIONS = (".shp",)
_KML_EXTENSIONS = (".kml", ".kmz")
_GDB_EXTENSIONS = (".gdb", ".mdb", ".accdb")

# add_xy_table 接受的座標表格格式，2026-08-29 新增。
_XY_TABLE_EXTENSIONS = (".xlsx", ".xls", ".csv")

# 匹配「路徑中的某一段」以 .gdb/.mdb/.accdb 結尾（含正斜線/反斜線/字串尾端）。
# 讓 C:\data\foo.gdb\roads 這種 folder-style FC 路徑也能正確識別，而不只支援
# C:\data\foo.gdb 這種指向資料庫根目錄的路徑。
_GDB_DIR_RE = re.compile(r"\.(?:gdb|mdb|accdb)(?=[/\\]|$)", re.IGNORECASE)


def _gdb_dir_name(path):
    """判斷 path 是否指向某 .gdb/.mdb/.accdb 目錄（或該目錄下的 feature class）。

    回傳匹配到的副檔名（帶點）或小寫字串；沒匹配到回傳空字串。
    範例：
      _gdb_dir_name("C:/data/foo.gdb")       → ".gdb"
      _gdb_dir_name("C:/data/foo.gdb/roads") → ".gdb"
      _gdb_dir_name("C:/data/foo.shp")       → ""
    """
    m = _GDB_DIR_RE.search(path)
    return m.group(0).lower() if m else ""


class SpatialReferenceRequiredError(Exception):
    """add_xy_table 沒有指定 spatial_reference（座標系統）。

    座標系統不能用猜的，猜錯的話每個點位都會偏移到錯的地方，而且技術上匯入
    完全不會報錯（看起來成功，實際上位置全錯）——這比直接失敗更危險，所以
    整個動作要在呼叫 arcpy 之前就明確拒絕，逼呼叫端把座標系統講清楚，不接受
    任何預設值。
    """


def xy_table_workbook_path(data_path):
    """Excel 的分頁路徑長這樣：`C:\\data\\file.xlsx\\Sheet1$`——`Sheet1$` 不是真的
    檔案系統路徑片段，`os.path.exists()` 直接檢查整串會永遠回傳 False。存在檢查
    前要先切掉分頁那一段，只驗證活頁簿本身存在；.csv 沒有這個問題，data_path
    本身就是真實檔案，原樣傳回。
    """
    lower = data_path.lower()
    for ext in (".xlsx", ".xls"):
        idx = lower.find(ext)
        if idx != -1:
            return data_path[: idx + len(ext)]
    return data_path


def resolve_add_layer_source(arcpy_module, data_path):
    """把 add_layer 的 data_path 轉成 arcpy.mapping.Layer() 吃得下的路徑。

    支援的路徑格式：
      .lyr / .lyrx    → 直接 Layer()
      .shp            → 直接 Layer()（ArcMap 原生支援）
      .kml / .kmz     → KMLToLayer_conversion → .lyr
      .gdb / .mdb / .accdb 根目錄 → 直接 Layer()
      .gdb\\roads     → folder-style FC 路徑，原樣回傳（arcpy 自動解析）

    .gdb/.mdb/.accdb 地理資料庫路徑也直接原樣回傳，
    arcpy.mapping.Layer() 在 ArcMap 10.x 會自動解析 folder-style 路徑。
    """
    if not os.path.exists(data_path):
        raise IOError("add_layer 的 data_path 不存在：%s" % data_path)

    extension = os.path.splitext(data_path)[1].lower()
    if extension in _DIRECT_LAYER_EXTENSIONS or extension in _RAW_VECTOR_EXTENSIONS:
        return data_path

    if extension in _KML_EXTENSIONS:
        out_dir = os.path.join(os.path.dirname(data_path), "_kml_converted")
        if not os.path.exists(out_dir):
            os.makedirs(out_dir)
        name = os.path.splitext(os.path.basename(data_path))[0]
        arcpy_module.conversion.KMLToLayer(data_path, out_dir, name)
        converted_lyr = os.path.join(out_dir, name + ".lyr")
        if not os.path.exists(converted_lyr):
            raise IOError(
                "KML 轉換後找不到預期的 .lyr 檔案（KMLToLayer_conversion 的輸出檔名"
                "規則可能跟預期不同）：%s" % converted_lyr
            )
        return converted_lyr

    # .gdb/.mdb/.accdb 由 arcpy.mapping.Layer() 直接解析，不需要轉換。
    if _gdb_dir_name(data_path):
        return data_path

    raise IOError(
        "add_layer 的 data_path 副檔名不支援（只接受 .lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb/.accdb）：%s"
        % data_path
    )


def add_xy_table(arcpy_module, df, change_spec):
    """把一份帶 X/Y（或經緯度）欄位的座標表格（Excel/CSV）轉成點圖層，加進地圖。

    座標系統（spatial_reference）是必填、不接受任何預設值——見
    SpatialReferenceRequiredError 的說明。輸出固定存成獨立的 .shp（不是
    暫時性的 event layer），放在來源檔案旁邊的 `_xy_converted` 子目錄，
    跟 KML 轉檔用同一種「同名重跑覆蓋」策略，存檔後圖層還在，不會因為
    程序結束就消失。
    """
    data_path = change_spec["data_path"]
    table_path = xy_table_workbook_path(data_path)
    extension = os.path.splitext(table_path)[1].lower()
    if extension not in _XY_TABLE_EXTENSIONS:
        raise IOError(
            "add_xy_table 的 data_path 副檔名不支援（只接受 .xlsx/.xls/.csv）：%s"
            % data_path
        )
    if not os.path.exists(table_path):
        raise IOError("add_xy_table 的 data_path 不存在：%s" % table_path)

    spatial_reference = change_spec.get("spatial_reference")
    if not spatial_reference:
        raise SpatialReferenceRequiredError(
            "add_xy_table 必須指定 spatial_reference（座標系統，例如 WKID "
            "整數 4326＝WGS84、3826＝TWD97 TM2），不接受任何預設值——猜錯"
            "座標系統會讓每個點位都偏移到錯的地方，而且不會報錯，比不匯入"
            "更危險：%s" % change_spec
        )

    layer_name = change_spec["layer"]
    out_dir = os.path.join(os.path.dirname(table_path), "_xy_converted")
    if not os.path.exists(out_dir):
        os.makedirs(out_dir)
    out_fc = os.path.join(out_dir, layer_name + ".shp")
    if not os.path.exists(os.path.dirname(out_fc)):
        os.makedirs(os.path.dirname(out_fc))

    sr = arcpy_module.SpatialReference(spatial_reference)
    arcpy_module.env.overwriteOutput = True
    # ArcMap 10.3 沒有 XYTableToPoint，改用 MakeXYEventLayer + CopyFeatures。
    # Excel 檔案（.xlsx/.xls）會在 Python 3 的 bridge adapter 端先轉成 CSV
    #（用 openpyxl 讀取指定 sheet），所以透過 bridge 呼叫時這裡收到的 data_path
    # 已經是不帶 \SheetN$ 分頁語法的 CSV 路徑；但這個函式本身仍要保留「傳給
    # arcpy 的是完整 data_path、只有存在檢查那步才切掉分頁語法用 table_path」
    # 這個設計（讓直接呼叫 ArcMapLegacyAdapter、不經 bridge 轉換的情境——例如
    # ArcMap 10.4+ 原生支援 Excel ODBC 分頁路徑——一樣能運作），不能兩步都用
    # table_path，那樣分頁語法會在傳給 arcpy 前就被吃掉。
    event_lyr = arcpy_module.MakeXYEventLayer_management(
        data_path, change_spec["x_field"], change_spec["y_field"],
        "xy_event_lyr", sr,
    )
    arcpy_module.CopyFeatures_management(event_lyr, out_fc)
    new_layer = arcpy_module.mapping.Layer(out_fc)
    arcpy_module.mapping.AddLayer(df, new_layer)
    return {
        "summary": "added xy table %s as layer %s" % (data_path, layer_name),
        "unsupported_options": [],
    }


def apply_definition_query(layer, change_spec):
    """設定圖層的 definitionQuery（WHERE 條件），篩選可見範圍。

    不刪除任何資料，只改變該圖層在地圖上的顯示內容。where_clause 為 None 或
    空字串時回報 unsupported_options 而不是直接失敗，讓 MCPTools 的
    propose_change 流程能把這個缺失回報給使用者。
    """
    where_clause = change_spec.get("where_clause")
    if not where_clause:
        return {"summary": "", "unsupported_options": ["missing_where_clause"]}
    _validate_where_clause(where_clause)
    layer.definitionQuery = where_clause
    return {
        "summary": "definition_query on %s: %s" % (change_spec["layer"], where_clause),
        "unsupported_options": [],
    }
