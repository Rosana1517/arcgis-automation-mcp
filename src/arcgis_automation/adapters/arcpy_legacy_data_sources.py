# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter 專用：add_layer 的資料來源解析邏輯。

（add_xy_table 的座標表格處理已拆到 arcpy_legacy_xy_table.py；本模組重新匯出
SpatialReferenceRequiredError / add_xy_table 維持原匯入路徑。）

跟 arcpy_legacy_adapter.py 一樣必須是 Python 2/3 相容語法（不用型別註解、
不用 f-string），最終要跑在 ArcMap 內建的 Python 2.7 環境下。
"""
from __future__ import unicode_literals

import os
import re

from arcgis_automation.adapters.arcpy_adapter_utils import _validate_where_clause
# KF-001 拆檔：add_xy_table / SpatialReferenceRequiredError 的實作搬到
# arcpy_legacy_xy_table.py，這裡重新匯出維持原匯入路徑不變。
from arcgis_automation.adapters.arcpy_legacy_xy_table import add_xy_table  # noqa: F401
from arcgis_automation.adapters.arcpy_legacy_xy_table import SpatialReferenceRequiredError  # noqa: F401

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


def apply_definition_query(layer, change_spec):
    """設定圖層 definitionQuery，不刪除資料。"""
    where_clause = change_spec.get("where_clause")
    if not where_clause:
        return {"summary": "", "unsupported_options": ["missing_where_clause"]}
    _validate_where_clause(where_clause)
    layer.definitionQuery = where_clause
    return {
        "summary": "definition_query on %s: %s" % (change_spec["layer"], where_clause),
        "unsupported_options": [],
    }
