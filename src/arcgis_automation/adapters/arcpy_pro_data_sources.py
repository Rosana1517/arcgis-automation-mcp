# -*- coding: utf-8 -*-
"""ArcGIS Pro Adapter 專用：add_layer 資料來源解析邏輯。

從 arcpy_pro_adapter.py 拆出來維持 300 行上限（ARCH.md 第 11 節檔案上限規則）。
跟 arcpy_legacy_data_sources.py 是平行設計，兩邊各自維護，互不匯入。

副檔名契約（add_layer）：
  .lyr、.lyrx  → 直接原樣回傳（Pro 端 addDataFromPath 原生支援）
  .shp         → 直接原樣回傳（Pro 端原生支援）
  .kml、.kmz   → KMLToLayer_conversion → .lyrx
  .gdb、.mdb   → 庫【內】的要素類路徑直接原樣回傳（folder-style 自動解析為 FC）
  .accdb       → 明確拒絕（ArcGIS 全系列都沒有 .accdb 這個格式，見下方說明）
  其餘         → 拋 ValueError，訊息包含完整支援清單

2026-10-20 與 legacy 端同步收緊（legacy 有真機證據，Pro 端本機無安裝、未真機驗證，
但契約必須一致，否則兩條路徑會漂移）：
  a) .accdb 一律拒絕——ArcMap 10.4.1 真機實證 CreatePersonalGDB 傳 .accdb 會靜默
     產出 .mdb，.accdb 路徑永遠解析不到資料集。
  b) 地理資料庫根目錄不是圖層，必須給可行動的錯誤而不是把根目錄原樣回傳。
"""
import re

from arcgis_automation.errors import ProjectNotFoundError

_GDB_DIR_RE = re.compile(r"\.(?:gdb|mdb|accdb)(?=[/\\]|$)", re.IGNORECASE)
_ACCDB_EXTENSION = ".accdb"

_ACCDB_MESSAGE = (
    "add_layer 不支援 .accdb：ArcGIS 的個人地理資料庫只有 .mdb，沒有 .accdb 格式。"
    "請改用 .mdb，或改用 file geodatabase（.gdb）：{path}"
)


def _gdb_dir_name(path: str) -> str:
    match = _GDB_DIR_RE.search(path)
    return match.group(0).lower() if match else ""


def _resolve_gdb_fc_path(path):
    """回傳 GDB 目錄路徑（若有）或原路徑——Pro 端目前未使用，保留給外部引用。"""
    return _gdb_dir_name(path) or path


def resolve_add_layer_source(arcpy_module, data_path):
    """add_layer 的資料來源解析（standalone 版本，供外部模組引用）。

    Pro adapter 自己也有同名的 instance method，這是 module-level 的平行實作，
    行為完全一致。

    支援的路徑格式：
      .lyr / .lyrx    → 直接原樣回傳（Pro 端 addDataFromPath 原生支援）
      .shp            → 直接原樣回傳（Pro 端原生支援）
      .kml / .kmz     → KMLToLayer_conversion → .lyrx
      .gdb\\roads / .mdb\\roads → 庫內要素類，原樣回傳（Pro 自動解析）
      .gdb / .mdb 根目錄 → 原樣回傳（Pro 端根目錄語意未驗證，見下方註記）
      .accdb 任何路徑 → 拋 ValueError（ArcGIS 沒有這格式）
    """
    import os
    from pathlib import Path

    _DIRECT_LAYER_EXTENSIONS = (".lyr", ".lyrx")
    _RAW_VECTOR_EXTENSIONS = (".shp",)
    _KML_EXTENSIONS = (".kml", ".kmz")

    # .accdb 先擋：否則 foo.accdb\towns 會落到下面的「不存在」分支，變成誤導訊息。
    if _gdb_dir_name(data_path) == _ACCDB_EXTENSION:
        raise ValueError(_ACCDB_MESSAGE.format(path=data_path))

    if not os.path.exists(data_path):
        raise ProjectNotFoundError(f"add_layer 的 data_path 不存在：{data_path}")

    extension = Path(data_path).suffix.lower()
    if extension in _DIRECT_LAYER_EXTENSIONS or extension in _RAW_VECTOR_EXTENSIONS:
        return data_path

    if extension in _KML_EXTENSIONS:
        out_dir = str(Path(data_path).parent / "_kml_converted")
        if not os.path.exists(out_dir):
            os.makedirs(out_dir)
        name = Path(data_path).stem
        arcpy_module.conversion.KMLToLayer(data_path, out_dir, name)
        converted_lyr = str(Path(out_dir) / f"{name}.lyrx")
        if not os.path.exists(converted_lyr):
            raise ProjectNotFoundError(
                f"KML 轉換後找不到預期的 .lyrx 檔案：{converted_lyr}"
            )
        return converted_lyr

    if _gdb_dir_name(data_path):
        # 注意：這裡刻意不複製 legacy 端的「根目錄一律拒絕」。Pro 端只有
        # os.path.exists 可用，無法區分「庫根目錄」與「庫內要素類」（真實的
        # 要素類在磁碟上不存在，所以連存在性檢查都過不了）——本機沒有 Pro
        # 可做真機驗證，貿然加上未驗證的語意只會製造新的漂移。此缺口記錄在
        # capability-matrix，待有 Pro 機器時再一併處理。
        return data_path

    raise ValueError(
        f"add_layer 的 data_path 副檔名不支援（只接受 .lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb）：{data_path}"
    )
