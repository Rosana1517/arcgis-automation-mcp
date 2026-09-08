# -*- coding: utf-8 -*-
"""建一份乾淨、只有 2 個圖層的測試 .mxd，給 SPEC 03 用。

⚠️ 前提：先跑 probe_gp_health.py 確認 GP 引擎健康，這支腳本本身就要呼叫
CreateFeatureclass_management，GP 沒好會卡死在這裡。

為什麼不直接用專案根目錄的 test_project.mxd：那份有 64 個圖層，2026-09-08
嘗試列圖層時在跑到一半卡死過（proof 檔停在某個 layer 的屬性存取），懷疑
裡面某個圖層資料來源壞掉（斷線的資料庫連線、缺失的網路路徑之類），跟這次
要驗證的東西無關。與其花時間定位那份 64 圖層 mxd 裡哪個圖層有問題，不如
建一份最小、乾淨、可控的 fixture，把變因降到最低。

建出來的內容：
    - 一個面圖層 polygons（3 個正方形面，各邊長已知，方便驗算
      FeatureToPoint 輸出的點數與落點）
    - 一個空的線圖層 lines（可選，kml_export 測試如果想測非 polygon
      幾何型別可以用；沒用到也無妨）

用法：
    python build_fixture_mxd.py
輸出：
    ./fixtures/spec03_fixture.mxd
"""
from __future__ import annotations

import os
import sys

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, PROJ)
sys.path.insert(0, os.path.join(PROJ, "src"))

from arcgis_automation.engine_router import detect_environment  # noqa: E402
from arcmap_mcp_server.runner import run_in_arcmap  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "fixtures")
SEED_MXD = os.path.join(PROJ, "blank_seed.mxd")


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    out_mxd = os.path.join(OUT_DIR, "spec03_fixture.mxd").replace("\\", "/")
    out_gdb = os.path.join(OUT_DIR, "spec03_data.gdb").replace("\\", "/")
    seed = SEED_MXD.replace("\\", "/")

    if not os.path.exists(SEED_MXD):
        print("[ERROR] 找不到 %s，需要種子 mxd 才能建 fixture。" % SEED_MXD)
        print("        可用專案既有的空白種子（開發機上通常存在），或先用")
        print("        ArcMap 手動存一份空白 .mxd 到這個路徑。")
        return 1

    code = (
        "import shutil\n"
        "shutil.copy2('%s', '%s')\n"
        "mxd = arcpy.mapping.MapDocument('%s')\n"
        "df = arcpy.mapping.ListDataFrames(mxd)[0]\n"
        "if not arcpy.Exists('%s'):\n"
        "    arcpy.CreateFileGDB_management('%s', 'spec03_data.gdb')\n"
        "fc = '%s/polygons'\n"
        "if arcpy.Exists(fc):\n"
        "    arcpy.Delete_management(fc)\n"
        "sr = arcpy.SpatialReference(4326)\n"
        "arcpy.CreateFeatureclass_management('%s', 'polygons', 'POLYGON', spatial_reference=sr)\n"
        "cursor = arcpy.da.InsertCursor(fc, ['SHAPE@'])\n"
        "squares = [\n"
        "    [(121.50,25.00),(121.51,25.00),(121.51,25.01),(121.50,25.01),(121.50,25.00)],\n"
        "    [(121.60,25.00),(121.61,25.00),(121.61,25.01),(121.60,25.01),(121.60,25.00)],\n"
        "    [(121.70,25.00),(121.71,25.00),(121.71,25.01),(121.70,25.01),(121.70,25.00)],\n"
        "]\n"
        "for coords in squares:\n"
        "    arr = arcpy.Array([arcpy.Point(x, y) for x, y in coords])\n"
        "    cursor.insertRow([arcpy.Polygon(arr, sr)])\n"
        "del cursor\n"
        "layer = arcpy.mapping.Layer(fc)\n"
        "arcpy.mapping.AddLayer(df, layer)\n"
        "mxd.save()\n"
        "del mxd\n"
        "set_result({'ok': True, 'polygon_count': 3, 'mxd': '%s'})\n"
    ) % (seed, out_mxd, out_mxd, out_gdb, os.path.dirname(out_gdb), out_gdb,
         out_gdb, out_mxd)

    env = detect_environment()
    r = run_in_arcmap(code, python_exe=env.python_exe, timeout_seconds=60)
    if r.status != "success":
        print("[FAIL]", r.error)
        return 1

    print("[OK] fixture 建好：%s" % out_mxd)
    print("     圖層名：polygons（3 個已知正方形面，FeatureToPoint 應輸出 3 個點）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
