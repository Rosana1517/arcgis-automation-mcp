# -*- coding: utf-8 -*-
"""realmachine_mcp_add_layer_verify：MCP 腳本路徑的 add_layer 真機驗收。

為什麼要另外一支：add_layer 有兩份平行實作——
  A) 適配器路徑  src/arcgis_automation/adapters/arcpy_legacy_data_sources.py
  B) MCP 腳本路徑 arcmap_mcp_server/script_helpers.py 的 _ADD_LYR_SOURCE_HELPERS
                  （由 script_confirm_commit.build_confirm_commit_code 內嵌生成）

`tests/realmachine_mdb_verify.py` 只證明 A 可用；B 先前只有「把字串 exec 出來」
的單元測試，**從未在真機 Py2.7 上跑過真正要執行的生成腳本**。本檔補上這一塊：
直接呼叫 build_confirm_commit_code() 取得 Py2.7 原始碼，丟進 run_in_arcmap 執行，
與 MCP server 實際下發的內容逐字相同（同一支 builder、同一個 runner）。

覆蓋（真機 2026-10-20 證實的兩個失敗路徑 + 兩個回歸）：
  mcp1 .mdb\\FC     → 匯入成功（唯一可用的個人地理資料庫形式）
  mcp2 .mdb 根目錄   → 必須拋 geodatabase root，不得落到 Layer() 的原始錯誤
  mcp3 .accdb       → 必須拋 does not support .accdb
  mcp4 .gdb\\FC      → 回歸：folder-style 要素類仍可匯入
  mcp5 .shp         → 回歸：原生向量檔仍可匯入

鐵律：不准假造；資產/ArcGIS 不可用→NOT_RUN；只有斷言失敗算 FAIL；退出碼 FAIL=1。
"""
from __future__ import print_function

import ctypes
import json
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "src"))

PY27 = r"C:\Python27\ArcGIS10.4\python.exe"
XY = os.path.join(REPO, "test_assets", "_xy_converted")
SEED = os.path.join(REPO, "test_assets", "blank_seed.mxd")
BASIS = "trace_points3"
RESULTS = []


def rec(case, status, reason=""):
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def ascii_root():
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetShortPathNameW(os.path.join(REPO, ".tmp"), buf, 260)
    return buf.value


def run_py27(code, timeout=180):
    from arcmap_mcp_server.runner import run_in_arcmap
    return run_in_arcmap(code, python_exe=PY27, timeout_seconds=timeout)


def build_mcp_code(mxd, data_path):
    """產出 MCP server 真正會下發的 Py2.7 腳本（與線上同一支 builder）。"""
    from arcmap_mcp_server.script_confirm_commit import build_confirm_commit_code
    return build_confirm_commit_code(
        {"action": "add_layer", "data_path": data_path, "_mxd_path": mxd}
    )


def layer_names(mxd):
    res = run_py27(u"import arcpy\nm=arcpy.mapping.MapDocument(%r)\n"
                   u"set_result({'names':[l.name for l in arcpy.mapping.ListLayers(m)]})\n"
                   u"del m\n" % mxd)
    return (res.data or {}).get("names") or []


def setup_ws():
    root = ascii_root()
    if not os.path.isdir(root):
        os.makedirs(root)
    ws = os.path.join(tempfile.mkdtemp(prefix="mcpa-", dir=root), "ws")
    os.makedirs(ws)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ws
    for ext in (".shp", ".dbf", ".shx", ".prj", ".cpg"):
        src = os.path.join(XY, BASIS + ext)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(ws, BASIS + ext))
    mxd = os.path.join(ws, "seed.mxd")
    shutil.copy2(SEED, mxd)
    code = (u"import arcpy, os\n"
            u"ws=%r\n"
            u"arcpy.CreatePersonalGDB_management(ws,'pg.mdb')\n"
            u"arcpy.CreateFeatureclass_management(os.path.join(ws,'pg.mdb'),'pts','POINT')\n"
            u"arcpy.CreateFileGDB_management(ws,'ref.gdb')\n"
            u"arcpy.CreateFeatureclass_management(os.path.join(ws,'ref.gdb'),'pts','POINT')\n"
            u"set_result({'mdb_fc':bool(arcpy.Exists(os.path.join(ws,'pg.mdb','pts'))),"
            u"'gdb_fc':bool(arcpy.Exists(os.path.join(ws,'ref.gdb','pts')))})\n" % ws)
    return ws, mxd, run_py27(code)


def main():
    if not os.path.isfile(PY27) or not os.path.isfile(SEED):
        rec("prep", "NOT_RUN", "py27=%s seed=%s" % (os.path.isfile(PY27), os.path.isfile(SEED)))
        return report()
    ws, mxd, prep = setup_ws()
    d = prep.data or {}
    ok = prep.status == "success" and d.get("mdb_fc") is True and d.get("gdb_fc") is True
    rec("prep", "PASS" if ok else "FAIL",
        "mdb_fc=%s gdb_fc=%s %s"
        % (d.get("mdb_fc"), d.get("gdb_fc"), (prep.error or {}).get("message", "")[:120]))
    if not ok:
        return report()
    mdb = os.path.join(ws, "pg.mdb")
    gdb = os.path.join(ws, "ref.gdb")

    def case(name, fn):
        try:
            fn()
        except Exception as exc:
            rec(name, "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:200]))

    def expect_success(case_name, data_path, expect_layer):
        before = layer_names(mxd)
        res = run_py27(build_mcp_code(mxd, data_path))
        after = layer_names(mxd)
        good = (res.status == "success" and (res.data or {}).get("success") is True
                and len(after) == len(before) + 1 and expect_layer in after)
        rec(case_name, "PASS" if good else "FAIL",
            "status=%s data=%s layers %d->%d %s"
            % (res.status, json.dumps(res.data, ensure_ascii=False)[:60],
               len(before), len(after), (res.error or {}).get("message", "")[:120]))

    def expect_error(case_name, data_path, marker):
        res = run_py27(build_mcp_code(mxd, data_path))
        msg = (res.error or {}).get("message", "")
        good = res.status == "error" and marker in msg
        rec(case_name, "PASS" if good else "FAIL",
            "status=%s msg=%s" % (res.status, msg[:200]))

    case("mcp1_add_mdb_fc", lambda: expect_success(
        "mcp1_add_mdb_fc", os.path.join(mdb, "pts"), "pts"))
    case("mcp2_reject_mdb_root", lambda: expect_error(
        "mcp2_reject_mdb_root", mdb, "geodatabase root"))
    case("mcp3_reject_accdb", lambda: expect_error(
        "mcp3_reject_accdb", os.path.join(ws, "x.accdb"), "does not support .accdb"))
    case("mcp4_add_gdb_fc", lambda: expect_success(
        "mcp4_add_gdb_fc", os.path.join(gdb, "pts"), "pts"))
    case("mcp5_add_shp", lambda: expect_success(
        "mcp5_add_shp", os.path.join(ws, BASIS + ".shp"), BASIS))

    print("WORKSPACE: %s" % ws)
    return report()


def report():
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    not_run = [r for r in RESULTS if r["status"] == "NOT_RUN"]
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=1))
    print("SUMMARY: %d cases, %d FAIL, %d NOT_RUN" % (len(RESULTS), len(failed), len(not_run)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
