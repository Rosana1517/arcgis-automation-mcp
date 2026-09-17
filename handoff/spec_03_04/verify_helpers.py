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
import tempfile
import time

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(PROJ, "src"))
sys.path.insert(0, PROJ)

from arcgis_automation.engine_router import detect_environment  # noqa: E402

# 若外部指定了 ArcGIS Python 路徑（例如 10.4 真機專用 launcher），這裡覆蓋預設偵測。
# 設為 None 則改用 detect_environment() 自動偵測。
_arcpy_python_exe = None

HEREDIR = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HEREDIR, "fixtures")

PROOF_PATH = os.path.join(os.environ.get("TEMP", "/tmp"), "spec03_04_proof.json")


def set_arcpy_python_exe(path):
    """由外部 launcher 注入明確的 Python 路徑，避免 detect_environment() 抓錯機器。"""
    global _arcpy_python_exe
    _arcpy_python_exe = path


def _get_python_exe():
    return _arcpy_python_exe or detect_environment().python_exe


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
    r = run_in_arcmap(code, python_exe=_get_python_exe(), timeout_seconds=30)
    if r.status != "success":
        return None
    return r.data.get("count")


def read_points(shp_path, n=3):
    """讀取 shapefile 前 n 個點的 XY 座標（在 Python 2.7 worker 裡跑）。

    ArcPy 10.4 的 arcpy.da.SearchCursor 無法正確處理含非 ASCII 字元的路徑，
    因此改用 arcpy.env.workspace 設為檔案所在目錄，再以純檔名讀取。
    """
    from arcmap_mcp_server.runner import run_in_arcmap
    shp_dir = os.path.dirname(shp_path)
    shp_name = os.path.basename(shp_path)
    src_norm = shp_path.replace("\\", "/")
    dir_norm = shp_dir.replace("\\", "/")
    code = (
        "import arcpy, os\n"
        "arcpy.env.workspace = '%(dir)s'\n"
        "rows = []\n"
        "for row in arcpy.da.SearchCursor('%(name)s', ['SHAPE@XY']):\n"
        "    rows.append(list(row[0]))\n"
        "    if len(rows) >= %(n)s:\n"
        "        break\n"
        "set_result({'points': rows})\n"
    ) % {"dir": dir_norm, "name": shp_name, "n": n}
    r = run_in_arcmap(code, python_exe=_get_python_exe(), timeout_seconds=60)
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
    r = run_in_arcmap(code, python_exe=_get_python_exe(), timeout_seconds=15)
    if r.status != "success":
        return None
    return r.data.get("size")
