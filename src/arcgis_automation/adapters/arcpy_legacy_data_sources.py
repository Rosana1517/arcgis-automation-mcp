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
# 說明跟 project_state.md 2026-08-29 紀錄）。2026-08-29 補充 .gdb/.mdb：
# ArcMap 的 arcpy.mapping.Layer() 接受地理資料庫路徑（folder-style，如
# C:\data\foo.gdb\roads），arcpy 會自動解析為 feature class，不需要特別轉換。
#
# 副檔名契約（add_layer）：
#   .lyr、.lyrx  → 直接 Layer()
#   .shp         → 直接 Layer()（ArcMap 原生支援）
#   .kml、.kmz   → KMLToLayer_conversion → .lyr
#   .gdb、.mdb   → 庫【內】的要素類路徑（C:\data\foo.gdb\roads）直接 Layer()
#   .accdb       → 明確拒絕（見下方 _ACCDB_MESSAGE，ArcMap 10.4.1 沒有這格式）
#   其餘         → 拋 IOError，訊息包含完整支援清單
#
# 2026-10-20 移除 .accdb 並禁止傳資料庫「根目錄」，兩者都是真機實證的失敗路徑：
#   a) CreatePersonalGDB_management("x.accdb") 回報成功，但磁碟上產出 x.mdb——
#      .accdb 這個名字會被靜默改寫成 .mdb，所以任何 .accdb 路徑都解析不到資料集。
#   b) Layer("...\foo.mdb") 與 Layer("...\foo.gdb") 一律拋
#      ValueError: Object: CreateObject Layer invalid data source。
#      舊版把根目錄原樣回傳，等於承諾了做不到的事，錯誤訊息還是 arcpy 的原始字串。
_DIRECT_LAYER_EXTENSIONS = (".lyr", ".lyrx")
_RAW_VECTOR_EXTENSIONS = (".shp",)
_KML_EXTENSIONS = (".kml", ".kmz")
_GDB_EXTENSIONS = (".gdb", ".mdb")
_ACCDB_EXTENSION = ".accdb"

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


def _dataset_exists(arcpy_module, path):
    """資料集是否存在——必須問 arcpy，不能只看檔案系統。

    file GDB 的要素類（如 `C:/data/foo.gdb/roads`）在磁碟上**不是獨立檔案**，
    實際內容存在 `a0000000X.gdbtable` 之類的內部檔裡，所以 `os.path.exists`
    對它永遠回 False。真機 2026-10-19 實證：buffer 寫出 `out.gdb/buf_gdb`
    之後 `arcpy.Exists()` 為 True，但 add_layer 卻回「data_path 不存在」，
    導致 `.gdb\\FC` 這種 folder-style 路徑完全無法匯入——與本函式下方
    docstring 宣告的支援範圍互相矛盾。
    """
    if os.path.exists(path):
        return True
    try:
        result = arcpy_module.Exists(path)
    except Exception:
        return False
    # 只信真正的布林／整數回傳：mock 物件的 Exists() 會回 truthy 的 Mock，
    # 若直接 bool() 會讓「資料集不存在」的防線在單測裡靜默失效。
    return bool(result) if isinstance(result, (bool, int)) else False


_ACCDB_MESSAGE = (
    "add_layer 不支援 .accdb：ArcGIS Desktop 10.4.1 的個人地理資料庫只有 .mdb。"
    "真機實證（2026-10-20）CreatePersonalGDB_management 傳 'x.accdb' 會回報成功，"
    "但磁碟上產出的是 'x.mdb'——.accdb 這個名字被靜默改寫，因此任何 .accdb 路徑都"
    "解析不到資料集。請改用 .mdb，或改用 file geodatabase（.gdb）：%s"
)


def _list_geodatabase_children(arcpy_module, path):
    """列出庫內要素類名，讓「傳了根目錄」的錯誤訊息可以直接照著改。

    用 arcpy.Describe(workspace).children 而不是 ListFeatureClasses——後者要靠
    arcpy.env.workspace 切換全域狀態，在 worker 子行程裡留下副作用不划算。
    任何失敗都回空清單，不讓「列不出來」蓋掉真正的錯誤原因。
    """
    try:
        children = arcpy_module.Describe(path).children
        return [c.name for c in children if getattr(c, "dataType", "") == "FeatureClass"]
    except Exception:
        return []


def _reject_geodatabase_root(arcpy_module, path):
    """地理資料庫根目錄不是圖層，必須在呼叫 Layer() 前就給出可行動的錯誤。

    判別方式：庫內要素類在磁碟上不是獨立項目（.gdb 的內容在 a0000000X.gdbtable，
    .mdb 的全部內容在那一個 Access 檔裡），所以 `os.path.exists` 只對「根目錄」
    為真。真機 2026-10-20 實證：mdb_root 與 gdb_root 的 os_exists 皆為 True 而
    Layer() 皆失敗；mdb_fc 與 gdb_fc 的 os_exists 皆為 False 而 Layer() 皆成功。
    """
    if not os.path.exists(path):
        return  # 是庫內要素類，交給 Layer() 解析
    available = _list_geodatabase_children(arcpy_module, path)
    raise IOError(
        "add_layer 的 data_path 指向地理資料庫根目錄，arcpy.mapping.Layer() 無法直接"
        "開啟它（真機實證：Layer('...\\foo.mdb') 與 Layer('...\\foo.gdb') 皆拋 "
        "ValueError: Object: CreateObject Layer invalid data source）。"
        "請改傳 <庫路徑>\\<要素類名>。此庫內可用要素類：%s" % (available,)
    )


def resolve_add_layer_source(arcpy_module, data_path):
    """把 add_layer 的 data_path 轉成 arcpy.mapping.Layer() 吃得下的路徑。

    支援的路徑格式：
      .lyr / .lyrx    → 直接 Layer()
      .shp            → 直接 Layer()（ArcMap 原生支援）
      .kml / .kmz     → KMLToLayer_conversion → .lyr
      .gdb\\roads / .mdb\\roads → 庫內要素類，原樣回傳（arcpy 自動解析）
      .gdb / .mdb 根目錄 → 拋 IOError 並列出庫內可用要素類
      .accdb 任何路徑 → 拋 IOError（ArcMap 10.4.1 沒有這格式）

    注意：地理資料庫**根目錄**不是圖層，`Layer()` 對它一律失敗；能開的只有庫內
    的要素類路徑。這點與舊版 docstring 的「會自動解析 folder-style 路徑」說法
    不同——自動解析只對「庫內要素類」成立，對根目錄不成立。
    """
    # .accdb 要在存在性檢查之前擋掉：傳 foo.accdb\towns 時 arcpy.Exists 也是 False，
    # 會變成一句誤導的「不存在」，掩蓋真正原因（這格式根本不存在）。
    if _gdb_dir_name(data_path) == _ACCDB_EXTENSION:
        raise IOError(_ACCDB_MESSAGE % data_path)

    if not _dataset_exists(arcpy_module, data_path):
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

    # .gdb/.mdb 的庫內要素類由 arcpy.mapping.Layer() 直接解析；根目錄則明確拒絕。
    if _gdb_dir_name(data_path):
        _reject_geodatabase_root(arcpy_module, data_path)
        return data_path

    raise IOError(
        "add_layer 的 data_path 副檔名不支援（只接受 .lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb）：%s"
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
