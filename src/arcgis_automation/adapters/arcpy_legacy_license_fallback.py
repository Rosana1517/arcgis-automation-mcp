# -*- coding: utf-8 -*-
"""ArcMap 授權搜尋與 CSV ODBC schema.ini 管理 pure-Python 模組。

從 arcpy_legacy_bridge_adapter.py 拆出來維持單檔 300 行上限（ARCH.md 第 11 節）。
只給 ArcMapLegacyBridgeAdapter._find_license_file() 與
_preprocess_excel_to_csv() 裡的 _write_schema_ini() 呼叫。

⚠️ 重要：這台開發機的 ArcGIS Desktop Advanced 授權在 ArcGIS Administrator 顯示
「Authorized: No」，是結構性授權問題（非官方管道安裝）。_find_license_file()
的邏輯本身無害、不影響其他授權正常的機器運作，但已在獨立驗收中證實對本機
的 GP 卡死完全無效——即使設上 LM_LICENSE_FILE 指向 service.txt，第一個 GP
工具仍然無限期卡死（見 handoff/spec_03_04/HANDOFF.md「結論被推翻」章節）。
不要宣稱這個修法「解決了 GP 卡死」。
"""
from __future__ import annotations

import glob
import os


def find_license_file() -> str | None:
    """尋找 ArcGIS Desktop 本機授權的 service.txt。

    常見路徑（依優先順序）：
      1. ARCGIS_HOME10.3\\..\\License10.3\\bin\\service.txt
      2. C:\\Program Files (x86)\\ArcGIS\\License*\\bin\\service.txt
      3. C:\\Program Files\\ArcGIS\\License*\\bin\\service.txt

    ⚠️ 已證實對本機（Authorized: No）的 GP 卡死無效——即使設上 LM_LICENSE_FILE
    指向 service.txt，第一個 GP 工具仍會無限期卡死。授權正常的機器上是否有效
    未知，不宣稱能解決。
    """
    candidates: list[str] = []
    home = os.environ.get("ARCGIS_HOME10.3", "").strip()
    if home:
        candidates.append(os.path.join(home, "..", "License10.3", "bin", "service.txt"))
        candidates.append(os.path.join(home, "..", "License*", "bin", "service.txt"))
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

    ⚠️ 這個修法尚未經過真機驗證——GP 呼叫一直卡死，propose/confirm 流程從未
    走到 CSV 寫入階段。僅有程式碼層面合理性分析，不代表對實際 ERROR 000212
    有效。
    """
    if not x_field or not y_field:
        return
    schema_path = os.path.join(os.path.dirname(csv_path), "schema.ini")
    csv_basename = os.path.basename(csv_path)
    with open(schema_path, "w", encoding="ascii") as f:
        f.write("[{}]\n".format(csv_basename))
        # CSV 第一欄是 ID / name / 其他文字欄位（Col1），X 在第 2 欄，Y 在第 3 欄
        if x_field:
            f.write("Col2={} Double\n".format(x_field))
        if y_field and y_field != x_field:
            f.write("Col3={} Double\n".format(y_field))
