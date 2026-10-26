# -*- coding: utf-8 -*-
"""realmachine_layout_verify：版面三項 set_legend / set_north_arrow / set_scale_bar 的真機驗收。

為什麼要獨立一支：這三個 action 只能「調整已存在的版面元素」——arcpy.mapping 沒有
AddElement，元素不存在時 adapter 會誠實回報 *_not_found_in_layout。原本用的
blank_seed.mxd 一個元素都沒有（掃過 133 個 .mxd，legend/mapsurround 全為 0），
所以過去只能記 NOT_RUN。本輪改用 test_assets/layout_seed.mxd（取自 ArcGIS 10.4
官方範本 LandscapeClassic.mxd，含 Legend + North Arrow + Double Alternating
Scale Bar），三項才有真機證據。

斷言只鎖「位置與文字」這種確定的契約：
  x / y / title 存檔重開後 100% 保持（真機 2026-10-19 四組對照實證）。
  寬高不是確定契約——ArcGIS 會依內容重推導另一個維度：同一個請求在 0 圖層的
  版面存成 width=12.73，在 1 圖層的版面存成 width=6.62，而 height 保持 4.0。
  故 size 只記錄、不斷言，避免把「元素自己會重排」誤判成 FAIL。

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
BASIS = "trace_points3"
SEED = os.path.join(REPO, "test_assets", "layout_seed.mxd")
LEGEND = "Legend"
NORTH = "North Arrow"
SCALEBAR = "Double Alternating Scale Bar"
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


def geometry(mxd):
    """重開 mxd 讀回所有版面元素的 [x, y, width, height]。"""
    code = (u"import arcpy\n"
            u"m=arcpy.mapping.MapDocument(%r)\n"
            u"o={}\n"
            u"for e in arcpy.mapping.ListLayoutElements(m,'LEGEND_ELEMENT')+"
            u"arcpy.mapping.ListLayoutElements(m,'MAPSURROUND_ELEMENT'):\n"
            u"    o[e.name]=[e.elementPositionX,e.elementPositionY,e.elementWidth,e.elementHeight]\n"
            u"set_result(o)\ndel m\n" % mxd)
    return run_py27(code).data or {}


def legend_title(mxd):
    code = (u"import arcpy\n"
            u"m=arcpy.mapping.MapDocument(%r)\n"
            u"ls=arcpy.mapping.ListLayoutElements(m,'LEGEND_ELEMENT')\n"
            u"set_result({'title':ls[0].title if ls and hasattr(ls[0],'title') else None})\n"
            u"del m\n" % mxd)
    return (run_py27(code).data or {}).get("title")


def close(a, b, eps=1e-6):
    try:
        return abs(float(a) - float(b)) < eps
    except (TypeError, ValueError):
        return False


def setup_ws():
    """建工作區並在版面裡放一層圖層（圖例沒有圖層就沒有內容可顯示）。"""
    root = ascii_root()
    if not os.path.isdir(root):
        os.makedirs(root)
    ws = os.path.join(tempfile.mkdtemp(prefix="lay-", dir=root), "ws")
    os.makedirs(ws)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ws
    for ext in (".shp", ".dbf", ".shx", ".prj", ".cpg"):
        src = os.path.join(XY, BASIS + ext)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(ws, BASIS + ext))
    mxd = os.path.join(ws, "layout.mxd")
    shutil.copy2(SEED, mxd)
    code = (u"import arcpy\n"
            u"m=arcpy.mapping.MapDocument(%r)\n"
            u"m.relativePaths=False\n"
            u"df=arcpy.mapping.ListDataFrames(m)[0]\n"
            u"arcpy.mapping.AddLayer(df,arcpy.mapping.Layer(%r),'TOP')\n"
            u"m.save()\n"
            u"set_result({'df':df.name,"
            u"'legend':[e.name for e in arcpy.mapping.ListLayoutElements(m,'LEGEND_ELEMENT')],"
            u"'ms':[e.name for e in arcpy.mapping.ListLayoutElements(m,'MAPSURROUND_ELEMENT')],"
            u"'layers':[l.name for l in arcpy.mapping.ListLayers(m)]})\n"
            u"del m\n" % (mxd, os.path.join(ws, BASIS + ".shp")))
    return ws, mxd, run_py27(code)


def main():
    from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter

    if not os.path.isfile(PY27) or not os.path.isfile(SEED):
        rec("prep", "NOT_RUN", "py27=%s seed=%s" % (os.path.isfile(PY27), os.path.isfile(SEED)))
        return report()
    ws, mxd, prep = setup_ws()
    d = prep.data or {}
    ok = (prep.status == "success" and LEGEND in (d.get("legend") or [])
          and NORTH in (d.get("ms") or []) and SCALEBAR in (d.get("ms") or []))
    rec("prep", "PASS" if ok else "FAIL",
        "df=%s legend=%s ms=%s layers=%s %s"
        % (d.get("df"), d.get("legend"), d.get("ms"), d.get("layers"),
           (prep.error or {}).get("message", "")[:120]))
    if not ok:
        return report()
    adapter = ArcMapLegacyBridgeAdapter(PY27, timeout_seconds=180)

    def case(name, fn):
        try:
            fn()
        except Exception as exc:
            rec(name, "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:160]))

    # op5 set_legend：位置 + 標題（標題含中文，順帶驗 CJK 不被寫壞）
    def op5():
        title = u"圖例測試"
        r = adapter.confirm_commit(mxd, {"action": "set_legend", "params":
                                         {"x": 3.0, "y": 14.0, "title": title}})
        g = geometry(mxd).get(LEGEND) or []
        got_title = legend_title(mxd)
        good = (close(g[0], 3.0) and close(g[1], 14.0) and got_title == title)
        rec("op5_set_legend", "PASS" if good else "FAIL",
            "commit=%s geom=%s title=%r"
            % (json.dumps(r, ensure_ascii=False)[:70], [round(v, 3) for v in g], got_title))
    case("op5_set_legend", op5)

    # op5b 負例：element_name 不存在 → 必須誠實回報，不能靜默成功
    def op5b():
        r = adapter.confirm_commit(mxd, {"action": "set_legend", "element_name": "NoSuchLegend",
                                         "params": {"x": 1.0}})
        good = (r.get("success") is False
                and "legend_not_found_in_layout" in (r.get("unsupported_options") or []))
        rec("op5b_legend_missing_element", "PASS" if good else "FAIL",
            json.dumps(r, ensure_ascii=False)[:160])
    case("op5b_legend_missing_element", op5b)

    # op6 set_north_arrow：不給 element_name，走名稱關鍵字比對
    def op6():
        r = adapter.confirm_commit(mxd, {"action": "set_north_arrow",
                                         "params": {"x": 30.0, "y": 19.0}})
        g = geometry(mxd).get(NORTH) or []
        good = close(g[0], 30.0) and close(g[1], 19.0) and bool(r.get("success"))
        rec("op6_set_north_arrow", "PASS" if good else "FAIL",
            "commit=%s geom=%s" % (json.dumps(r, ensure_ascii=False)[:70],
                                   [round(v, 3) for v in g]))
    case("op6_set_north_arrow", op6)

    # op7 set_scale_bar：給明確 element_name，走精確比對分支
    def op7():
        r = adapter.confirm_commit(mxd, {"action": "set_scale_bar",
                                         "element_name": SCALEBAR,
                                         "params": {"x": 20.0, "y": 1.5}})
        g = geometry(mxd).get(SCALEBAR) or []
        good = close(g[0], 20.0) and close(g[1], 1.5) and bool(r.get("success"))
        rec("op7_set_scale_bar", "PASS" if good else "FAIL",
            "commit=%s geom=%s" % (json.dumps(r, ensure_ascii=False)[:70],
                                   [round(v, 3) for v in g]))
    case("op7_set_scale_bar", op7)

    # op7b 負例：比例尺名稱不存在 → 要順便回報版面實際有哪些整飾元素
    def op7b():
        r = adapter.confirm_commit(mxd, {"action": "set_scale_bar",
                                         "element_name": "NoSuchBar", "params": {"x": 1.0}})
        opts = r.get("unsupported_options") or []
        good = (r.get("success") is False
                and "set_scale_bar_not_found_in_layout" in opts
                and any(SCALEBAR in o for o in opts))
        rec("op7b_scale_bar_missing_element", "PASS" if good else "FAIL",
            json.dumps(r, ensure_ascii=False)[:200])
    case("op7b_scale_bar_missing_element", op7b)

    # 記錄用：尺寸會被 ArcGIS 依內容重推導，故只記錄不斷言
    print("SIZES(content-derived, not asserted): %s"
          % json.dumps({k: [round(v, 3) for v in val] for k, val in geometry(mxd).items()},
                       ensure_ascii=False))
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
