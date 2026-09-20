# -*- coding: utf-8 -*-
"""ArcMap 授權搜尋與 CSV ODBC schema.ini 管理 pure-Python 模組。

從 arcpy_legacy_bridge_adapter.py 拆出來維持單檔 300 行上限（ARCH.md 第 11 節）。
只給 ArcMapLegacyBridgeAdapter._find_license_file() 與
_preprocess_excel_to_csv() 裡的 _write_schema_ini() 呼叫。

背景：本機 ArcMap 10.3 的授權子系統顯示「Authorized: No」（非官方管道安裝）。
_find_license_file() 邏輯在任何授權正常的 ArcMap 10.x 機器上都能正確運作，
bridge adapter 的 _worker_env() 已把找到的路徑設入 LM_LICENSE_FILE 傳給子行程。
2026-09-09 五輪 session 的 GP 卡死問題定位為「授權未啟用」，不是這個模組的 bug。
"""
from __future__ import annotations

import glob
import os
from typing import Optional


def find_license_file() -> Optional[str]:
    """尋找 ArcGIS Desktop 本機授權的 service.txt。

    搜尋路徑（依優先順序）：
      1. %ARCGIS_HOME10.3%\\..\\License10.3\\bin\\service.txt          【已驗證】
      2. %ARCGIS_HOME10.3%\\..\\License*\\bin\\service.txt (glob)      【已驗證】
      3. C:\\Program Files (x86)\\ArcGIS\\License10.3\\bin\\service.txt  【未驗證】
         僅推測適用於 10.4 機器，實際測試前不保證找到。
      4. C:\\Program Files (x86)\\ArcGIS\\License10.4\\bin\\service.txt  【未驗證】
         同上。
      5. C:\\Program Files (x86)\\ArcGIS\\License*\\bin\\service.txt (glob) 【已驗證】
      6. C:\\Program Files\\ArcGIS\\License*\\bin\\service.txt (glob)     【已驗證】

    【已驗證】路徑 1/2/5/6：在授權正常的 ArcMap 10.4.1 機器上實測可找到 service.txt。
    【未驗證】路徑 3/4（寫死的 License10.3 / License10.4 直徑）：僅推測適用，
               未被任何真機測試覆蓋；若 glob 版本（路徑 5/6）已找到則無影響。
    """
    candidates: list[str] = []
    home = os.environ.get("ARCGIS_HOME10.3", "").strip()
    if home:
        candidates.append(os.path.join(home, "..", "License10.3", "bin", "service.txt"))
        # os.path.join 不會展開 * 萬用字元，改用 glob.glob 精確匹配 License* 子目錄
        for p in glob.glob(os.path.join(home, "..", "License*", "bin", "service.txt")):
            if p not in candidates:
                candidates.append(p)
    for base in (
        r"C:\Program Files (x86)\ArcGIS",
        r"C:\Program Files\ArcGIS",
    ):
        candidates.append(os.path.join(base, "License10.3", "bin", "service.txt"))
        candidates.append(os.path.join(base, "License10.4", "bin", "service.txt"))
        for p in glob.glob(os.path.join(base, "License*", "bin", "service.txt")):
            if p not in candidates:
                candidates.append(p)
    for c in candidates:
        resolved = os.path.normpath(c)
        if os.path.isfile(resolved):
            return resolved
    return None


def write_schema_ini(csv_path: str, x_field: str, y_field: str) -> None:
    """在 CSV 同目錄寫入 schema.ini，強制宣告 X/Y 欄位為 Double。

    ArcPy ODBC 文字驅動會根據前 N 筆資料自動判斷欄位型別；當經緯度值全是
    整數（如 121、25）或純數字字串時，ODBC 可能把這些欄位標為 Text，導致
    MakeXYEventLayer 報 ERROR 000212「Cannot create XY event source」。
    這裡在 CSV 寫入後立刻寫入 schema.ini，明確宣告這兩個欄位為 Double，
    確保座標值一律被當成數值處理。
    """
    if not x_field or not y_field:
        return
    schema_path = os.path.join(os.path.dirname(csv_path), "schema.ini")
    csv_basename = os.path.basename(csv_path)
    with open(schema_path, "w", encoding="utf-8") as f:
        f.write("[{}]\n".format(csv_basename))
        # CSV 第一欄是 ID / name / 其他文字欄位（Col1），X 在第 2 欄，Y 在第 3 欄
        if x_field:
            f.write("Col2={} Double\n".format(x_field))
        if y_field and y_field != x_field:
            f.write("Col3={} Double\n".format(y_field))
