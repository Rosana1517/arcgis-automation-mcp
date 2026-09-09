# -*- coding: utf-8 -*-
"""SPEC 03/04 真機驗證共用的 proof 檔與讀取輔助函式。

從 verify_spec03_04_realmachine.py 拆出來維持 300 行上限（ARCH.md 第 11 節，
test_file_size_limit.py 掃全專案根目錄下所有 .py，不只 src/）。
"""
from __future__ import print_function
from __future__ import unicode_literals

import json
import os
import sys
import time

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(PROJ, "src"))
sys.path.insert(0, PROJ)

from arcgis_automation.engine_router import detect_environment  # noqa: E402

HEREDIR = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HEREDIR, "fixtures")

PROOF_PATH = os.path.join(os.environ.get("TEMP", "/tmp"), "spec03_04_proof.json")


def log(step, result):
    """寫入 proof 檔（JSON append），方便事後交叉驗證。"""
    entry = {"ts": time.time(), "step": step, "result": result}
    existing = []
    if os.path.exists(PROOF_PATH):
        with open(PROOF_PATH, "r", encoding="utf-8") as f:
            try:
                existing = json.load(f)
            except Exception:
                existing = []
    existing.append(entry)
    with open(PROOF_PATH, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)
    print("[proof] %s -> %s" % (step, json.dumps(result, ensure_ascii=False)))


def rm_shp(shp_path):
    """刪除 shapefile 及其附属檔案（.shp/.shx/.dbf/.prj/.cpg/.sbn/.sbx/.xml 等）。"""
    base, ext = os.path.splitext(shp_path)
    for suffix in ["", ".shp", ".shx", ".dbf", ".prj", ".cpg", ".sbn", ".sbx",
                   ".mxds", ".mxdw", ".qpj", ".ixs", ".ain", ".aih", ".atx",
                   ".stat", ".fix", ".log", ".xml", ".sid", ".ntf", ".dat"]:
        p = base + suffix if suffix else shp_path
        try:
            if os.path.exists(p):
                os.remove(p)
        except OSError:
            pass


def point_count(shp_path):
    """用 arcpy.GetCount_management 讀 shapefile 要素數（在 Python 2.7 worker 裡跑）。"""
    from arcmap_mcp_server.runner import run_in_arcmap
    code = (
        "import arcpy\n"
        "count = arcpy.GetCount_management('%s').getOutput(0)\n"
        "set_result({'count': int(count)})\n"
    ) % shp_path.replace("\\", "/")
    env = detect_environment()
    r = run_in_arcmap(code, python_exe=env.python_exe, timeout_seconds=30)
    if r.status != "success":
        return None
    return r.data.get("count")


def read_points(shp_path, n=3):
    """讀取 shapefile 前 n 個點的 XY 座標（在 Python 2.7 worker 裡跑）。"""
    from arcmap_mcp_server.runner import run_in_arcmap
    code = (
        "import arcpy\n"
        "rows = []\n"
        "for row in arcpy.da.SearchCursor('%s', ['SHAPE@XY']):\n"
        "    rows.append(list(row[0]))\n"
        "    if len(rows) >= %d:\n"
        "        break\n"
        "set_result({'points': rows})\n"
    ) % (shp_path.replace("\\", "/"), n)
    env = detect_environment()
    r = run_in_arcmap(code, python_exe=env.python_exe, timeout_seconds=30)
    if r.status != "success":
        return None
    return r.data.get("points")


def read_kml_size(kml_path):
    """讀取 KML 檔案大小（在 Python 2.7 worker 裡跑）。"""
    from arcmap_mcp_server.runner import run_in_arcmap
    code = (
        "import os\n"
        "sz = os.path.getsize('%s') if os.path.exists('%s') else -1\n"
        "set_result({'size': sz})\n"
    ) % (kml_path.replace("\\", "/"), kml_path.replace("\\", "/"))
    env = detect_environment()
    r = run_in_arcmap(code, python_exe=env.python_exe, timeout_seconds=15)
    if r.status != "success":
        return None
    return r.data.get("size")
