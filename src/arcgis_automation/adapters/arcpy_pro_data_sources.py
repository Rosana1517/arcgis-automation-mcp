# -*- coding: utf-8 -*-
"""ArcGIS Pro Adapter 專用：add_layer 資料來源解析邏輯。

從 arcpy_pro_adapter.py 拆出來維持 300 行上限（ARCH.md 第 11 節檔案上限規則）。
跟 arcpy_legacy_data_sources.py 是平行設計，兩邊各自維護，互不匯入。

副檔名契約（add_layer）：
  .lyr、.lyrx  → 直接原樣回傳（Pro 端 addDataFromPath 原生支援）
  .shp         → 直接原樣回傳（Pro 端原生支援）
  .kml、.kmz   → KMLToLayer_conversion → .lyrx
  .gdb、.mdb、.accdb → 直接原樣回傳（folder-style 自動解析為 FC）
  其餘         → 拋 ValueError，訊息包含完整支援清單
"""
import re

from arcgis_automation.errors import ProjectNotFoundError

_GDB_DIR_RE = re.compile(r"\.(?:gdb|mdb|accdb)(?=[/\\]|$)", re.IGNORECASE)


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
      .gdb / .mdb / .accdb 根目錄 → 直接原樣回傳
      .gdb\\roads     → folder-style FC 路徑，原樣回傳（Pro 自動解析）
    """
    import os
    from pathlib import Path

    _DIRECT_LAYER_EXTENSIONS = (".lyr", ".lyrx")
    _RAW_VECTOR_EXTENSIONS = (".shp",)
    _KML_EXTENSIONS = (".kml", ".kmz")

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
        return data_path

    raise ValueError(
        f"add_layer 的 data_path 副檔名不支援（只接受 .lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb/.accdb）：{data_path}"
    )
