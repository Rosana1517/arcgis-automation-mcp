# -*- coding: utf-8 -*-
"""realmachine_ops_verify：剩餘 7 個 action + GDB 匯入的真機驗收。

覆蓋：set_label / calibrate_raster / definition_query / polygon_to_point、GDB 要素類匯入。
（版面三項 set_legend / set_north_arrow / set_scale_bar 見 realmachine_layout_verify.py。）
驅動 Py3.9；真機 ArcMap 10.4.1 Py2.7。

工作區建在 .tmp 的 8.3 短路徑（全 ASCII）——Py2.7 對非 ASCII 路徑會寫壞 dataSource。
鐵律：不准假造；資產/ArcGIS 不可用→NOT_RUN；只有斷言失敗算 FAIL；退出碼 FAIL=1。

Py2.7 地雷（真機 2026-10-18 實證，見 arcmap_mcp_server/runner_template.py）：
 1) arcpy.da.*Cursor 只吃 bytes 路徑，unicode 一律 RuntimeError: cannot open。
 2) da.*Cursor 不能是該行程第一個 arcpy 呼叫（冷啟動同樣 cannot open）。
故 run_da() 一律先 arcpy.Exists(p) 暖機，且路徑 .encode('ascii')。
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
BASIS = "trace_points3"
SEED = os.path.join(REPO, "test_assets", "blank_seed.mxd")
CALIB = "calib_test"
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


def da_path(p):
    return "%r.encode('ascii')" % p


def read_mxd(ws, mxd, layer):
    """重開 mxd 讀圖層狀態（驗證 in-place 變更是否真的存檔）。

    注意：buffer/clip 這類 GP action 的參數叫 input_layer，但 set_label /
    definition_query / set_symbology 這類圖層屬性操作叫 layer——兩套契約不同，
    混用會炸 KeyError。
    """
    code = (u"import arcpy\n"
            u"p=%s\n"
            u"mxd=arcpy.mapping.MapDocument(%r)\n"
            u"arcpy.Exists(p)\n"
            u"all_names=[x.name for x in arcpy.mapping.ListLayers(mxd)]\n"
            u"ls=arcpy.mapping.ListLayers(mxd,%r)\n"
            u"if not ls:\n"
            u"    set_result({'ok':False,'why':'layer_not_found','layers':all_names})\n"
            u"else:\n"
            u"    l=ls[0]\n"
            u"    lc=l.labelClasses\n"
            u"    set_result({'ok':True,'showLabels':l.showLabels,\n"
            u"               'expression':getattr(lc[0],'expression',None) if len(lc) else None,\n"
            u"               'labelClassCount':len(lc),\n"
            u"               'definitionQuery':l.definitionQuery,\n"
            u"               'layers':all_names})\n"
            u"del mxd\n"
            % (da_path(mxd), mxd, layer))
    return run_py27(code)


def setup_ws():
    root = ascii_root()
    if not os.path.isdir(root):
        os.makedirs(root)
    work = tempfile.mkdtemp(prefix="ops-", dir=root)
    ws = os.path.join(work, "ws")
    os.makedirs(ws)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ws
    src = os.path.join(XY, BASIS)
    shp = os.path.join(ws, BASIS + ".shp")
    for ext in (".shp", ".dbf", ".shx", ".prj", ".cpg"):
        if os.path.exists(src + ext):
            shutil.copy2(src + ext, os.path.join(ws, BASIS + ext))
    # calibrate_raster 專用副本（改投影不能動 BASIS，op4 還要它）
    for ext in (".shp", ".dbf", ".shx", ".prj", ".cpg"):
        if os.path.exists(src + ext):
            shutil.copy2(src + ext, os.path.join(ws, CALIB + ext))
    mxd = os.path.join(ws, "seed.mxd")
    shutil.copy2(SEED, mxd)
    calib = os.path.join(ws, CALIB + ".shp")
    code = u"""
import arcpy
mxd = arcpy.mapping.MapDocument(%r)
mxd.relativePaths = False
df = arcpy.mapping.ListDataFrames(mxd)[0]
arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(%r), "TOP")
arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(%r), "TOP")
mxd.save()
arcpy.mapping.Layer(%r).saveACopy(%r)
try:
    arcpy.CreateFileGDB_management(%r, "out.gdb")
except Exception:
    pass
set_result({'layers': [l.name for l in arcpy.mapping.ListLayers(mxd, '', df)]})
del mxd
""" % (mxd, shp, calib, shp, os.path.join(ws, "trace.lyr"), ws)
    return ws, mxd, run_py27(code)


def main():
    from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter

    if not os.path.isfile(PY27) or not os.path.isfile(SEED):
        rec("prep", "NOT_RUN", "py27=%s seed=%s" % (os.path.isfile(PY27), os.path.isfile(SEED)))
        return report()
    ws, mxd, prep = setup_ws()
    ok = prep.status == "success" and BASIS in (prep.data or {}).get("layers", [])
    rec("prep", "PASS" if ok else "FAIL",
        "%s %s" % (prep.status, (prep.error or {}).get("message", "")[:140]))
    if not ok:
        return report()
    adapter = ArcMapLegacyBridgeAdapter(PY27, timeout_seconds=180)
    calib = os.path.join(ws, CALIB + ".shp")

    def case(name, fn):
        try:
            fn()
        except Exception as exc:
            rec(name, "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:160]))

    # op1 set_label：in-place，confirm-only；再重開 mxd 讀回驗證持久化
    def op1():
        r = adapter.confirm_commit(mxd, {"action": "set_label", "layer": BASIS,
                                         "params": {"expression": "[name]"}})
        d = (read_mxd(ws, mxd, BASIS).data or {})
        good = d.get("expression") == "[name]" and d.get("showLabels") is True
        rec("op1_set_label", "PASS" if good else "FAIL",
            "commit=%s read=%s" % (json.dumps(r, ensure_ascii=False)[:60],
                                   json.dumps(d, ensure_ascii=False)[:180]))
    case("op1_set_label", op1)

    # op2 calibrate_raster：改投影為 TWD97 TM2 (3826)，讀 factoryCode 驗證
    def op2():
        adapter.confirm_commit(mxd, {"action": "calibrate_raster", "layer": CALIB,
                                     "spatial_reference": 3826})
        res = run_py27(u"import arcpy\np=%s\narcpy.Exists(p)\n"
                       u"sr=arcpy.Describe(p).spatialReference\n"
                       u"set_result({'factoryCode':sr.factoryCode,'name':sr.name})\n"
                       % da_path(calib))
        d = res.data or {}
        good = d.get("factoryCode") == 3826
        rec("op2_calibrate_raster", "PASS" if good else "FAIL",
            "factoryCode=%s name=%r" % (d.get("factoryCode"), d.get("name")))

        # 負例：不帶 spatial_reference 必須拋錯（設計意圖，不可當成功）
        try:
            adapter.confirm_commit(mxd, {"action": "calibrate_raster", "layer": CALIB})
            rec("op2b_calibrate_requires_sr", "FAIL", "未拋錯卻返回成功")
        except Exception as exc:
            rec("op2b_calibrate_requires_sr", "PASS",
                "%s: %s" % (type(exc).__name__, str(exc)[:80]))
    case("op2_calibrate_raster", op2)

    # op3 definition_query：in-place，重開 mxd 讀回
    def op3():
        r = adapter.confirm_commit(mxd, {"action": "definition_query", "layer": BASIS,
                                         "where_clause": "Id = 0"})
        d = (read_mxd(ws, mxd, BASIS).data or {})
        good = (d.get("definitionQuery") or "").replace(" ", "") == "Id=0"
        rec("op3_definition_query", "PASS" if good else "FAIL",
            "commit=%s read=%s" % (json.dumps(r, ensure_ascii=False)[:60],
                                   json.dumps(d, ensure_ascii=False)[:180]))

        # 防注入負例
        try:
            adapter.confirm_commit(mxd, {"action": "definition_query", "layer": BASIS,
                                         "where_clause": "1=1; DROP TABLE x"})
            rec("op3b_dq_rejects_injection", "FAIL", "未拋錯卻返回成功")
        except Exception as exc:
            rec("op3b_dq_rejects_injection", "PASS",
                "%s: %s" % (type(exc).__name__, str(exc)[:80]))
    case("op3_definition_query", op3)

    # op4 polygon_to_point：先用 buffer 造多邊形（test_assets 無 polygon fc）
    def op4():
        poly = os.path.join(ws, "buf_poly.shp")
        pts = os.path.join(ws, "buf_pts.shp")
        adapter.confirm_commit(mxd, {"action": "buffer", "input_layer": BASIS,
                                     "distance": "100 Meters", "output_path": poly})
        res = run_py27(u"import arcpy\np=%s\narcpy.Exists(p)\n"
                       u"set_result({'exists':bool(arcpy.Exists(p)),"
                       u"'st':arcpy.Describe(p).shapeType,"
                       u"'n':int(arcpy.GetCount_management(p).getOutput(0))})\n"
                       % da_path(poly))
        d = res.data or {}
        if not d.get("exists") or d.get("st") != "Polygon":
            rec("op4_polygon_to_point", "FAIL",
                "buffer 前置失敗 exists=%s st=%s" % (d.get("exists"), d.get("st")))
            return
        if "buf_poly" not in (d.get("layers") or []):
            run_py27(u"import arcpy\nmxd=arcpy.mapping.MapDocument(%r)\n"
                     u"arcpy.mapping.AddLayer(arcpy.mapping.ListDataFrames(mxd)[0],"
                     u"arcpy.mapping.Layer(%r),\"TOP\")\nmxd.save()\n"
                     u"set_result({'layers':[l.name for l in arcpy.mapping.ListLayers(mxd)]})\n"
                     % (mxd, poly))
        adapter.confirm_commit(mxd, {"action": "polygon_to_point", "input_layer": "buf_poly",
                                     "output_path": pts})
        res2 = run_py27(u"import arcpy\np=%s\narcpy.Exists(p)\n"
                        u"set_result({'exists':bool(arcpy.Exists(p)),'st':arcpy.Describe(p).shapeType,"
                        u"'n':int(arcpy.GetCount_management(p).getOutput(0))})\n" % da_path(pts))
        d2 = res2.data or {}
        good = (d2.get("exists") and d2.get("st") == "Point" and d2.get("n") == d.get("n"))
        rec("op4_polygon_to_point", "PASS" if good else "FAIL",
            "poly_n=%s pts exists=%s st=%s n=%s"
            % (d.get("n"), d2.get("exists"), d2.get("st"), d2.get("n")))
    case("op4_polygon_to_point", op4)

    # fmt6 GDB 要素類匯入（上輪只驗過 GDB 輸出）
    def fmt6():
        gdb_fc = os.path.join(ws, "out.gdb", "buf_gdb")
        rb = adapter.confirm_commit(mxd, {"action": "buffer", "input_layer": BASIS,
                                          "distance": "50 Meters", "output_path": gdb_fc})
        chk = run_py27(u"import arcpy\np=%s\narcpy.Exists(p)\n"
                       u"set_result({'exists':bool(arcpy.Exists(p))})\n" % da_path(gdb_fc))
        if not (chk.data or {}).get("exists"):
            rec("fmt6_gdb_import", "FAIL",
                "buffer 未產出 FC：commit=%s msgs=%s"
                % (json.dumps(rb, ensure_ascii=False)[:80],
                   str((chk.error or {}).get("message", ""))[:80]))
            return
        before = run_py27(u"import arcpy\nmxd=arcpy.mapping.MapDocument(%r)\n"
                          u"set_result({'n':len(arcpy.mapping.ListLayers(mxd))})\n" % mxd)
        n0 = (before.data or {}).get("n")
        adapter.confirm_commit(mxd, {"action": "add_layer", "data_path": gdb_fc})
        after = run_py27(u"import arcpy\nmxd=arcpy.mapping.MapDocument(%r)\n"
                         u"ls=arcpy.mapping.ListLayers(mxd)\n"
                         u"set_result({'n':len(ls),'names':[l.name for l in ls]})\n"
                         % mxd)
        d = after.data or {}
        good = d.get("n") == (n0 + 1) and "buf_gdb" in (d.get("names") or [])
        rec("fmt6_gdb_import", "PASS" if good else "FAIL",
            "n %s -> %s names=%s" % (n0, d.get("n"), (d.get("names") or [])[-4:]))
    case("fmt6_gdb_import", fmt6)

    # op5/op6/op7 版面元素已獨立到 tests/realmachine_layout_verify.py：
    # blank_seed.mxd 沒有任何版面元素，需改用 test_assets/layout_seed.mxd 當種子。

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
