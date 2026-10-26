# -*- coding: utf-8 -*-
"""realmachine_format_verify：格式匯入/匯出真機驗收（KML/KMZ 匯入、GDB 輸出、JPG/TIFF 匯出）。
驅動 Py3.9；真機 ArcMap 10.4.1 Py2.7。工作區建在 .tmp 的 8.3 短路徑（全 ASCII）。
鐵律：不准假造；資產不可用→NOT_RUN；只有斷言失敗算 FAIL；退出碼 FAIL=1。
"""
from __future__ import print_function

import ctypes
import json
import os
import shutil
import sys
import tempfile
import traceback

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "src"))

PY27 = r"C:\Python27\ArcGIS10.4\python.exe"
XY = os.path.join(REPO, "test_assets", "_xy_converted")
BASIS = "trace_points3"
SEED = os.path.join(REPO, "test_assets", "blank_seed.mxd")
KML_SRC = os.path.join(REPO, "gui-redesign", "bridge", "workspace", "frontend_kml.kml")
KMZ_SRC = os.path.join(REPO, "gui-redesign", "bridge", "workspace", "frontend_kml.kmz")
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


def setup_ws():
    root = ascii_root()
    if not os.path.isdir(root):
        os.makedirs(root)
    ws = os.path.join(tempfile.mkdtemp(prefix="fmt-", dir=root), "ws")
    os.makedirs(ws)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ws
    src = os.path.join(XY, BASIS)
    shutil.copy2(src + ".shp", os.path.join(ws, BASIS + ".shp"))
    for ext in (".dbf", ".shx", ".prj", ".cpg"):
        if os.path.exists(src + ext):
            shutil.copy2(src + ext, os.path.join(ws, BASIS + ext))
    for src_path, name in ((KML_SRC, "import_kml.kml"), (KMZ_SRC, "import_kmz.kmz")):
        if os.path.isfile(src_path):
            shutil.copy2(src_path, os.path.join(ws, name))
    mxd = os.path.join(ws, "seed.mxd")
    shutil.copy2(SEED, mxd)
    shp = os.path.join(ws, BASIS + ".shp")
    code = u"""
import arcpy
mxd = arcpy.mapping.MapDocument(%r)
mxd.relativePaths = False
df = arcpy.mapping.ListDataFrames(mxd)[0]
arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(%r), "TOP")
mxd.save()
try:
    arcpy.CreateFileGDB_management(%r, "out.gdb")
except Exception:
    pass
set_result({'layers': [l.name for l in arcpy.mapping.ListLayers(mxd, '', df)]})
del mxd
""" % (mxd, shp, ws)
    return ws, mxd, shp, run_py27(code)


def layer_names(shp_mxd):
    res = run_py27(u"import arcpy\nmxd=arcpy.mapping.MapDocument(%r)\n"
                   u"set_result({'layers':[l.name for l in arcpy.mapping.ListLayers(mxd,'')]})\n"
                   u"del mxd\n" % shp_mxd)
    return (res.data or {}).get("layers", []) if res.status == "success" else []


def main():
    from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter

    if not os.path.isfile(PY27) or not os.path.isfile(SEED):
        rec("prep", "NOT_RUN", "py27=%s seed=%s" % (os.path.isfile(PY27), os.path.isfile(SEED)))
        return report()
    ws, mxd, shp, prep = setup_ws()
    ok = prep.status == "success" and BASIS in (prep.data or {}).get("layers", [])
    rec("prep", "PASS" if ok else "FAIL", "%s %s" % (prep.status, (prep.error or {}).get("message", "")[:140]))
    if not ok:
        return report()
    adapter = ArcMapLegacyBridgeAdapter(PY27, timeout_seconds=180)

    def case(name, fn):
        try:
            fn()
        except Exception as exc:
            rec(name, "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:160]))
            traceback.print_exc()

    # fmt1 KML 匯入（add_layer → KMLToLayer → .lyr）
    def fmt1():
        before = layer_names(mxd)
        adapter.confirm_commit(mxd, {"action": "add_layer", "data_path": os.path.join(ws, "import_kml.kml")})
        after = layer_names(mxd)
        good = len(after) > len(before)
        rec("fmt1_kml_import", "PASS" if good else "FAIL", "before=%s after=%s" % (before, after))
    case("fmt1_kml_import", fmt1)

    # fmt2 KMZ 匯入（base name 必須與 kml 不同，否則 KMLToLayer 輸出 import.gdb 撞已存在）
    def fmt2():
        before = layer_names(mxd)
        adapter.confirm_commit(mxd, {"action": "add_layer", "data_path": os.path.join(ws, "import_kmz.kmz")})
        after = layer_names(mxd)
        good = len(after) > len(before)
        rec("fmt2_kmz_import", "PASS" if good else "FAIL", "before=%d after=%d" % (len(before), len(after)))
    case("fmt2_kmz_import", fmt2)

    # fmt3 GDB 輸出（buffer → out.gdb/buf_trace）；adapter 的 input_layer 是「圖層名」非路徑
    def fmt3():
        target = os.path.join(ws, "out.gdb", "buf_trace")
        adapter.confirm_commit(mxd, {"action": "buffer", "input_layer": BASIS,
                                     "output_path": target,
                                     "distance": "100 Meters"})
        res = run_py27(u"import arcpy\nset_result({'exists': bool(arcpy.Exists(%r))})\n" % target)
        good = (res.data or {}).get("exists")
        rec("fmt3_gdb_output", "PASS" if good else "FAIL", "exists=%s" % good)
    case("fmt3_gdb_output", fmt3)

    # fmt4 JPG 匯出（export_layout）
    def fmt4():
        out = os.path.join(ws, "layout_out.jpg")
        adapter.confirm_commit(mxd, {"action": "export_layout", "output_path": out})
        good = os.path.isfile(out) and os.path.getsize(out) > 0
        rec("fmt4_jpg_export", "PASS" if good else "FAIL",
            "size=%s" % (os.path.getsize(out) if os.path.isfile(out) else None))
    case("fmt4_jpg_export", fmt4)

    # fmt5 TIFF 匯出（export_layout）；ArcGIS 會把 .tiff 正規化成 .tif，兩者都查
    def fmt5():
        out = os.path.join(ws, "layout_out.tiff")
        adapter.confirm_commit(mxd, {"action": "export_layout", "output_path": out})
        actual = out if os.path.isfile(out) else os.path.splitext(out)[0] + ".tif"
        good = os.path.isfile(actual) and os.path.getsize(actual) > 0
        rec("fmt5_tiff_export", "PASS" if good else "FAIL",
            "actual=%s size=%s" % (os.path.basename(actual), os.path.getsize(actual) if os.path.isfile(actual) else None))
    case("fmt5_tiff_export", fmt5)

    print("WORKSPACE: %s" % ws)
    return report()


def report():
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=1))
    print("SUMMARY: %d cases, %d FAIL" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
