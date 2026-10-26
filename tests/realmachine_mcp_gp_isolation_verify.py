# -*- coding: utf-8 -*-
"""realmachine_mcp_gp_isolation_verify：MCP 鏈 GP propose 產物隔離的真機驗收。

背景（team-lead 2026-10-20 指認的未閉合問題）：MCP 腳本鏈的產物隔離在程式碼層面
存在——arcmap_mcp_server/script_actions.py:37-47 `_gp_output_assign`（commit=False
→ `_gp_preview_output`）、arcmap_mcp_server/script_helpers.py:60-76（KF-024 暫存落
`<正式目錄>/_arcgis_preview/`）、arcmap_mcp_server/scripts.py:101
（build_propose_change_code 的 buffer/clip/intersection 走預設 commit=False）——
但從未在真機 Py2.7 上復跑過。本檔補上：直接以線上同一支 builder 生成 Py2.7 腳本，
經 run_in_arcmap 執行（與 realmachine_mcp_add_layer_verify.py 同_pattern）。

案例：
- case1_static_generated_code：propose 生成碼含 _gp_preview_output、confirm 生成碼不含
- case2_propose_isolated：propose 成功 + 正式輸出路徑無產物 + _arcgis_preview 有暫存產物
- case3_confirm_no_000725：confirm 成功 + 正式產物落盤 >0 byte（不撞輸出已存在）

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
SIDECARS = (".dbf", ".shx", ".prj", ".cpg")
RESULTS = []


def rec(case, status, reason=""):
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def ascii_root():
    """專案 .tmp 的 8.3 短路徑（全 ASCII）——Py2.7 對非 ASCII 路徑會寫壞 dataSource。"""
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetShortPathNameW(os.path.join(REPO, ".tmp"), buf, 260)
    return buf.value


def run_py27(code, timeout=180):
    from arcmap_mcp_server.runner import run_in_arcmap
    return run_in_arcmap(code, python_exe=PY27, timeout_seconds=timeout)


def main():
    from arcmap_mcp_server.script_confirm_commit import build_confirm_commit_code
    from arcmap_mcp_server.scripts import build_propose_change_code

    if not os.path.isfile(PY27) or not os.path.isfile(SEED) or \
            not os.path.isfile(os.path.join(XY, BASIS + ".shp")):
        rec("case0_preflight", "NOT_RUN",
            "py27=%s seed=%s shp=%s" % (os.path.isfile(PY27), os.path.isfile(SEED),
                                        os.path.isfile(os.path.join(XY, BASIS + ".shp"))))
        return report()

    root = ascii_root()
    if not os.path.isdir(root):
        os.makedirs(root)
    ws = os.path.join(tempfile.mkdtemp(prefix="mcpiso-", dir=root), "ws")
    os.makedirs(ws)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ws
    for ext in (".shp",) + SIDECARS:
        src = os.path.join(XY, BASIS + ext)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(ws, BASIS + ext))
    mxd = os.path.join(ws, "seed.mxd")
    shutil.copy2(SEED, mxd)
    setup = run_py27(
        u"import arcpy\n"
        u"mxd = arcpy.mapping.MapDocument(%r)\n"
        u"mxd.relativePaths = False\n"
        u"df = arcpy.mapping.ListDataFrames(mxd)[0]\n"
        u"arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(%r))\n"
        u"mxd.save()\n"
        u"del mxd\n"
        u"set_result({'layers': [l.name for l in arcpy.mapping.ListLayers("
        u"arcpy.mapping.MapDocument(%r), '', df)]})\n" % (mxd, os.path.join(ws, BASIS + ".shp"), mxd))
    layers = (setup.data or {}).get("layers") or []
    if setup.status != "success" or BASIS not in layers:
        rec("case0_preflight", "NOT_RUN",
            "ArcMap 不可用或建圖層失敗：%s %s" % (setup.status, (setup.error or {}).get("message", "")[:150]))
        return report()
    rec("case0_preflight", "PASS", "layers=%r" % (layers,))

    formal = os.path.join(ws, "iso_out.shp")
    preview_png = os.path.join(ws, "preview_iso.png")
    spec = {"action": "buffer", "input_layer": BASIS, "output_path": formal,
            "distance": "100 Meters", "_mxd_path": mxd}
    propose_code = build_propose_change_code(spec, preview_png)
    confirm_code = build_confirm_commit_code(spec)

    # ── case1 靜態：生成碼的產物路由 ────────────────────────────────────
    # 注意：兩支生成碼的 helpers 區段都內嵌 _gp_preview_output 的「定義」；
    # 差異在「呼叫」——propose 有指派呼叫 output_path = _gp_preview_output(arcpy, ...)，
    # confirm 直接取 change_spec["output_path"]。故比對指派呼叫而非函式名/def。
    problems = []
    if "= _gp_preview_output(arcpy," not in propose_code:
        problems.append("propose 生成碼未呼叫 _gp_preview_output")
    if "= _gp_preview_output(arcpy," in confirm_code:
        problems.append("confirm 生成碼竟呼叫 _gp_preview_output")
    if 'output_path = change_spec["output_path"]' not in confirm_code:
        problems.append("confirm 生成碼未寫正式 output_path")
    rec("case1_static_generated_code", "FAIL" if problems else "PASS",
        "; ".join(problems) or "propose→暫存路由、confirm→正式路由（script_actions.py:37-47）")

    # ── case2 真機 propose：正式路徑零產物、暫存目錄有產物 ───────────────
    res = run_py27(propose_code)
    staged_dir = os.path.join(ws, "_arcgis_preview")
    staged = [n for n in (os.listdir(staged_dir) if os.path.isdir(staged_dir) else [])]
    problems = []
    if res.status != "success":
        problems.append("status=%s err=%s" % (res.status, (res.error or {}).get("message", "")[:150]))
    if os.path.isfile(formal):
        problems.append("正式輸出路徑在 propose 後竟有產物（隔離失效）")
    if not any(n.startswith("iso_out") for n in staged):
        problems.append("_arcgis_preview 無暫存產物：%r" % (staged,))
    rec("case2_propose_isolated", "FAIL" if problems else "PASS",
        "; ".join(problems) or "propose 成功；正式路徑無產物；暫存=%r" % (staged,))

    # ── case3 真機 confirm：正式產物落盤、不撞 ERROR 000725 ─────────────
    res2 = run_py27(confirm_code)
    problems = []
    if res2.status != "success":
        problems.append("status=%s err=%s" % (res2.status, (res2.error or {}).get("message", "")[:150]))
    if not os.path.isfile(formal) or os.path.getsize(formal) <= 0:
        problems.append("正式產物缺失或為空：exists=%s" % os.path.isfile(formal))
    else:
        msg = json.dumps(res2.data or {}, ensure_ascii=False)
        if "success" not in msg:
            problems.append("confirm result 無 success 欄位：%s" % msg[:120])
    rec("case3_confirm_no_000725", "FAIL" if problems else "PASS",
        "; ".join(problems) or "confirm 成功；正式產物 %d bytes（未撞輸出已存在）"
        % (os.path.getsize(formal) if os.path.isfile(formal) else 0))

    print("WORKSPACE: %s" % ws)
    print("STAGED_DIR: %s" % staged_dir)
    return report()


def report():
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    not_run = [r for r in RESULTS if r["status"] == "NOT_RUN"]
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=1))
    print("SUMMARY: %d cases, %d FAIL, %d NOT_RUN" % (len(RESULTS), len(failed), len(not_run)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
