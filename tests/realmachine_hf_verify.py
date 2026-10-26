# -*- coding: utf-8 -*-
"""realmachine_hf_verify：高頻 action 真機驗收（export_to_excel / create_feature_class /
add_field / calculate_field / set_symbology）。驅動 Py3.9；真機 ArcMap 10.4.1 Py2.7。

工作區建在 .tmp 的 8.3 短路徑（全 ASCII）——Py2.7 對非 ASCII 路徑會寫壞 dataSource。
鐵律：不准假造；資產/ArcGIS 不可用→NOT_RUN；只有斷言失敗算 FAIL；退出碼 FAIL=1。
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
    """Py2.7 arcpy.da.*Cursor 有兩個地雷（真機 2026-10-18 實證）：

    1) 只吃 str(bytes) 路徑——unicode 路徑必 RuntimeError: cannot open
       （ListFields/Describe 則接受 unicode）。
    2) 不能是該行程的「第一個 arcpy 呼叫」——冷啟動時 da 游標同樣回
       cannot open，先跑一次 arcpy.Exists/ListFields 就正常。
    runner 會注入 unicode_literals，故字面值必成 unicode，需顯式 encode 回
    bytes；工作區已保證 8.3 全 ASCII，encode('ascii') 安全。"""
    return "%r.encode('ascii')" % p


def setup_ws():
    root = ascii_root()
    if not os.path.isdir(root):
        os.makedirs(root)
    work = tempfile.mkdtemp(prefix="hf-", dir=root)
    ws = os.path.join(work, "ws")
    os.makedirs(ws)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ws
    src = os.path.join(XY, BASIS)
    shutil.copy2(src + ".shp", os.path.join(ws, BASIS + ".shp"))
    for ext in (".dbf", ".shx", ".prj", ".cpg"):
        if os.path.exists(src + ext):
            shutil.copy2(src + ext, os.path.join(ws, BASIS + ext))
    mxd = os.path.join(ws, "seed.mxd")
    shutil.copy2(SEED, mxd)
    shp = os.path.join(ws, BASIS + ".shp")
    lyr = os.path.join(ws, "trace.lyr")
    code = u"""
import arcpy
mxd = arcpy.mapping.MapDocument(%r)
mxd.relativePaths = False
df = arcpy.mapping.ListDataFrames(mxd)[0]
arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(%r), "TOP")
mxd.save()
arcpy.mapping.Layer(%r).saveACopy(%r)
try:
    arcpy.CreateFileGDB_management(%r, "out.gdb")
except Exception:
    pass
set_result({'layers': [l.name for l in arcpy.mapping.ListLayers(mxd, '', df)]})
del mxd
""" % (mxd, shp, shp, lyr, ws)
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
    shp = os.path.join(ws, BASIS + ".shp")

    def case(name, fn):
        try:
            fn()
        except Exception as exc:
            rec(name, "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:160]))
            traceback.print_exc()

    # hf1 export_to_excel：propose 隔離到 preview，confirm 寫正式 xls
    # 註：ArcMap 10.4.1 的 TableToExcel 只支援 .xls（.xlsx 回 ERROR 000814）
    def hf1():
        xls = os.path.join(ws, "hf_out.xls")
        preview = os.path.join(ws, "hf_xls_preview.xls")
        adapter.propose_change(mxd, {"action": "export_to_excel", "layer": BASIS,
                                     "output_path": xls, "_preview_mode": True,
                                     "_preview_output_path": preview},
                               os.path.join(ws, "hf_xls.png"))
        adapter.confirm_commit(mxd, {"action": "export_to_excel", "layer": BASIS,
                                     "output_path": xls})
        good = os.path.isfile(xls) and os.path.getsize(xls) > 0
        rec("hf1_export_to_excel", "PASS" if good else "FAIL",
            "size=%s" % (os.path.getsize(xls) if os.path.isfile(xls) else None))
    case("hf1_export_to_excel", hf1)

    # hf2 create_feature_class（confirm-only，避免 propose 先建後 confirm 撞已存在）
    def hf2():
        fc = os.path.join(ws, "hf_new.shp")
        adapter.confirm_commit(mxd, {"action": "create_feature_class", "output_path": fc,
                                     "geometry_type": "POINT",
                                     "fields": [{"name": "NAME", "type": "TEXT"}]})
        res = run_py27(u"import arcpy\nset_result({'exists': bool(arcpy.Exists(%r))})\n" % fc)
        good = (res.data or {}).get("exists")
        rec("hf2_create_feature_class", "PASS" if good else "FAIL", "exists=%s" % good)
    case("hf2_create_feature_class", hf2)

    # hf3 add_field（in-place 編輯，confirm-only）
    def hf3():
        adapter.confirm_commit(mxd, {"action": "add_field", "layer": BASIS,
                                     "fields": [{"name": "VERIFY_FLD", "type": "TEXT"}]})
        res = run_py27(u"import arcpy\nset_result({'fields':[f.name for f in arcpy.ListFields(%r)]})\n" % shp)
        names = (res.data or {}).get("fields", [])
        good = "VERIFY_FLD" in names
        rec("hf3_add_field", "PASS" if good else "FAIL", "has_field=%s tail=%s" % (good, names[-4:]))
    case("hf3_add_field", hf3)

    # hf4 calculate_field（需 hf3 先建欄位）
    def hf4():
        adapter.confirm_commit(mxd, {"action": "calculate_field", "layer": BASIS,
                                     "field": "VERIFY_FLD", "expression": "'ok'"})
        res = run_py27(u"import arcpy\np=%s\n"
                       u"arcpy.Exists(p)\n"
                       u"vals=[r[0] for r in arcpy.da.SearchCursor(p,['VERIFY_FLD'])]\n"
                       u"set_result({'vals':vals,'n':len(vals)})\n" % da_path(shp))
        d = res.data or {}
        vals = d.get("vals") or []
        good = res.status == "success" and bool(vals) and all(v == "ok" for v in vals)
        rec("hf4_calculate_field", "PASS" if good else "FAIL",
            "n=%s sample=%s err=%s" % (d.get("n"), vals[:3], (res.error or {}).get("message", "")[:100]))
    case("hf4_calculate_field", hf4)

    # hf5 set_symbology（用 trace.lyr 作符號來源；in-memory 套用，propose+confirm 皆可）
    def hf5():
        spec = {"action": "set_symbology", "layer": BASIS,
                "params": {"symbology_layer_file": os.path.join(ws, "trace.lyr")}}
        adapter.propose_change(mxd, spec, os.path.join(ws, "hf_sym.png"))
        r = adapter.confirm_commit(mxd, spec)
        good = bool(r.get("success", True)) and not r.get("unsupported_options")
        rec("hf5_set_symbology", "PASS" if good else "FAIL", json.dumps(r, ensure_ascii=False)[:140])
    case("hf5_set_symbology", hf5)

    # ed1 add_feature（in-place 寫入，confirm-only 避免 propose 先插一次）
    def ed1():
        before = run_py27(u"import arcpy\np=%s\narcpy.Exists(p)\n"
                          u"set_result({'n':int(arcpy.GetCount_management(p).getOutput(0))})\n"
                          % da_path(shp))
        n0 = (before.data or {}).get("n")
        adapter.confirm_commit(mxd, {"action": "add_feature", "layer": BASIS,
                                     "points": [[121.5, 25.0]],
                                     "geometry_type": "POINT"})
        after = run_py27(u"import arcpy\np=%s\narcpy.Exists(p)\n"
                         u"set_result({'n':int(arcpy.GetCount_management(p).getOutput(0))})\n"
                         % da_path(shp))
        n1 = (after.data or {}).get("n")
        good = n0 is not None and n1 == n0 + 1
        rec("ed1_add_feature", "PASS" if good else "FAIL", "n %s -> %s" % (n0, n1))
    case("ed1_add_feature", ed1)

    # ed2 start_editing：編輯階段需 ArcMap 會話，應明示不支援而非假裝成功
    def ed2():
        r = adapter.propose_change(mxd, {"action": "start_editing", "layer": BASIS},
                                   os.path.join(ws, "hf_se.png"))
        opts = r.get("unsupported_options") or []
        good = r.get("success") is False and "edit_session_requires_arcmap_application" in opts
        rec("ed2_start_editing", "PASS" if good else "FAIL",
            json.dumps(r, ensure_ascii=False)[:140])
    case("ed2_start_editing", ed2)

    print("WORKSPACE: %s" % ws)
    return report()


def report():
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=1))
    print("SUMMARY: %d cases, %d FAIL" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
