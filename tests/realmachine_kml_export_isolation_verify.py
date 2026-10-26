# -*- coding: utf-8 -*-
"""realmachine_kml_export_isolation_verify：kml_export 產物隔離的真機復跑。

team-lead 2026-10-20 指派（回應商業化評估 🟠-12「kml_export 零真機復跑」）：
kml_export 的 propose→confirm 兩段式隔離先前只有單元測試與程式碼閱讀，
本檔以真機 Py2.7 橋接補齊四個斷言：

a) MCPTools 層（mcp_tools.py:96-97 隔離清單含 kml_export）：propose_change 送進
   adapter 的 spec 帶 _preview_mode=True + _preview_output_path，輸出落
   preview_dir，正式路徑零產物。
b) 生成碼層：arcmap_mcp_server 的 _gp_preview_output() 機制不涵蓋 kml_export
   （scripts.py:101 gp_body 無此 action、全鏈 grep 零引用）——如實記錄現狀：
   MCP 腳本鏈對 kml_export fail-closed（unknown action），隔離責任完全落在
   MCPTools 層，由 a/c 兩案覆蓋。
c) confirm_commit 寫正式路徑：成功、KML 合法、未撞 OUTPUT_EXISTS。
d) 適配器層缺口（現狀記錄，待修）：arcpy_legacy_adapter.py:117-119 需
   _preview_mode 與 _preview_output_path 雙旗標才重導向；只帶 _preview_mode
   時 propose 直寫正式路徑——標註「適配器層缺口（待修）」。

鐵律：不准假造；資產/ArcGIS 不可用→NOT_RUN；只有斷言失敗算 FAIL；退出碼 FAIL=1。
路徑紀律：一律走 REPO\.tmp 的 8.3 短路徑（ascii_root），與其餘 real-machine 腳本一致。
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

from realmachine_kml_common import _kml_problems, _sha256  # noqa: E402

PY27 = r"C:\Python27\ArcGIS10.4\python.exe"
XY = os.path.join(REPO, "test_assets", "_xy_converted")
SEED = os.path.join(REPO, "test_assets", "blank_seed.mxd")
BASIS = "trace_points3"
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


def report():
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    not_run = [r for r in RESULTS if r["status"] == "NOT_RUN"]
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=1))
    print("SUMMARY: %d cases, %d FAIL, %d NOT_RUN" % (len(RESULTS), len(failed), len(not_run)))
    return 1 if failed else 0


class RecordingAdapter(object):
    """包住真橋接 Adapter：記錄送進 propose_change 的 spec，其餘原樣轉發。"""

    def __init__(self, inner):
        self._inner = inner
        self.propose_specs = []

    def preprocess_change_spec(self, change_spec):
        return self._inner.preprocess_change_spec(change_spec)

    def cleanup_change_spec(self, change_spec):
        return self._inner.cleanup_change_spec(change_spec)

    def read_state(self, project_path):
        return self._inner.read_state(project_path)

    def propose_change(self, project_path, change_spec, preview_path):
        self.propose_specs.append(dict(change_spec))
        return self._inner.propose_change(project_path, change_spec, preview_path)

    def confirm_commit(self, project_path, change_spec, dry_run=False):
        return self._inner.confirm_commit(project_path, change_spec, dry_run=dry_run)


def mcp_server_kml_hits():
    """arcmap_mcp_server/*.py 對 kml_export 的引用行（空=MCP 腳本鏈不處理）。"""
    hits = []
    mcp_dir = os.path.join(REPO, "arcmap_mcp_server")
    for name in sorted(os.listdir(mcp_dir)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(mcp_dir, name), "rb") as f:
            text = f.read().decode("utf-8", "replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            if "kml_export" in line:
                hits.append("%s:%d" % (name, lineno))
    return hits


def build_seed_mxd(ws):
    """複製資產 + 把 trace_points3 加進 seed.mxd；成功回傳 mxd，否則 None。"""
    for ext in (".shp", ".dbf", ".shx", ".prj", ".cpg"):
        src = os.path.join(XY, BASIS + ext)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(ws, BASIS + ext))
    mxd = os.path.join(ws, "seed.mxd")
    shutil.copy2(SEED, mxd)
    res = run_py27(
        u"import arcpy\n"
        u"mxd = arcpy.mapping.MapDocument(%r)\n"
        u"mxd.relativePaths = False\n"
        u"df = arcpy.mapping.ListDataFrames(mxd)[0]\n"
        u"arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(%r))\n"
        u"mxd.save()\n"
        u"del mxd\n"
        u"set_result({'layers': [l.name for l in arcpy.mapping.ListLayers("
        u"arcpy.mapping.MapDocument(%r), '', df)]})\n"
        % (mxd, os.path.join(ws, BASIS + ".shp"), mxd))
    layers = (res.data or {}).get("layers") or []
    if res.status != "success" or BASIS not in layers:
        rec("case0_preflight", "NOT_RUN", "ArcMap 不可用或建圖層失敗：%s %s"
            % (res.status, (res.error or {}).get("message", "")[:150]))
        return None
    rec("case0_preflight", "PASS", "layers=%r" % (layers,))
    return mxd


def main():
    from pathlib import Path

    from arcmap_mcp_server.scripts import build_propose_change_code
    from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter
    from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, JobsStore
    from arcgis_automation.mcp_tools import MCPTools

    if not os.path.isfile(PY27) or not os.path.isfile(SEED) or \
            not os.path.isfile(os.path.join(XY, BASIS + ".shp")):
        rec("case0_preflight", "NOT_RUN", "py27=%s seed=%s shp=%s"
            % (os.path.isfile(PY27), os.path.isfile(SEED),
               os.path.isfile(os.path.join(XY, BASIS + ".shp"))))
        return report()

    root = ascii_root()
    if not os.path.isdir(root):
        os.makedirs(root)
    job_root = tempfile.mkdtemp(prefix="kmliso-", dir=root)
    ws = os.path.join(job_root, "ws")
    os.makedirs(ws)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ws

    mxd = build_seed_mxd(ws)
    if mxd is None:
        print("WORKSPACE: %s" % ws)
        return report()

    # ── case1 靜態+真機：MCP 腳本鏈對 kml_export 的處理範圍（斷言 b） ──────
    hits = mcp_server_kml_hits()
    gen_code = build_propose_change_code(
        {"action": "kml_export", "layer": BASIS,
         "output_path": os.path.join(ws, "gen.kml"), "_mxd_path": mxd},
        os.path.join(ws, "gen_preview.png"))
    gen_res = run_py27(gen_code)
    gen_msg = (gen_res.error or {}).get("message", "")
    problems = []
    if hits:
        problems.append("arcmap_mcp_server 竟引用 kml_export：%r" % (hits[:5],))
    if "= _gp_preview_output(arcpy," in gen_code:
        problems.append("kml_export 生成碼竟呼叫 _gp_preview_output")
    if gen_res.status != "error" or "unknown action" not in gen_msg:
        problems.append("MCP 鏈未 fail-closed：status=%s msg=%s"
                        % (gen_res.status, gen_msg[:120]))
    rec("case1_generated_code_scope", "FAIL" if problems else "PASS",
        "; ".join(problems) or
        "MCP 腳本鏈不處理 kml_export（arcmap_mcp_server 零引用、真機 unknown action "
        "fail-closed）；隔離責任在 MCPTools 層（case2/case3 覆蓋）")

    # ── case2 MCPTools propose：隔離清單生效、正式路徑零產物（斷言 a） ──────
    store = JobsStore(os.path.join(job_root, "jobs.db"))
    recording = RecordingAdapter(ArcMapLegacyBridgeAdapter(PY27, timeout_seconds=180))
    tools = MCPTools(store=store, adapters={ADAPTER_ARCPY_LEGACY: recording},
                     preview_dir=Path(ws) / "previews")
    job_id = store.create_job(mxd, ADAPTER_ARCPY_LEGACY, {})
    formal = os.path.join(ws, "mcp_formal.kml")
    spec = {"action": "kml_export", "layer": BASIS, "output_path": formal}
    try:
        proposed = tools.propose_change(job_id, spec)
    except Exception as exc:  # noqa: BLE001
        rec("case2_mcp_propose_isolation", "FAIL",
            "propose 拋例外：%s: %s" % (type(exc).__name__, str(exc)[:200]))
        proposed = None

    if proposed is not None:
        problems = []
        sent = recording.propose_specs[-1] if recording.propose_specs else {}
        preview_out = sent.get("_preview_output_path")
        if sent.get("_preview_mode") is not True:
            problems.append("未送 _preview_mode=True（隔離清單未生效？）")
        if not preview_out:
            problems.append("未送 _preview_output_path：%r" % (sent,))
        if os.path.isfile(formal):
            problems.append("正式路徑竟有產物（隔離失效）：%s" % formal)
        info = {}
        if preview_out and os.path.isfile(preview_out):
            probs, info = _kml_problems(preview_out)
            problems.extend(probs)
        else:
            problems.append("preview 路徑無 KML 產物：%r" % (preview_out,))
        if not proposed.get("change_token"):
            problems.append("propose 未發 change_token：%r" % (proposed,))
        rec("case2_mcp_propose_isolation", "FAIL" if problems else "PASS",
            "; ".join(problems) or
            "adapter 收到 _preview_mode/_preview_output_path=%s；正式路徑無產物；"
            "preview KML %s placemarks=%s" % (preview_out, info.get("channel"),
                                              info.get("placemarks")))

        # ── case3 MCPTools confirm：寫正式路徑、未撞 OUTPUT_EXISTS（斷言 c） ──
        try:
            confirmed = tools.confirm_commit(job_id, proposed["change_token"])
        except Exception as exc:  # noqa: BLE001
            rec("case3_mcp_confirm_formal", "FAIL",
                "confirm 拋例外（疑似 OUTPUT_EXISTS 護欄）：%s: %s"
                % (type(exc).__name__, str(exc)[:200]))
        else:
            problems = []
            if confirmed.get("success") is not True:
                problems.append("confirm 回報失敗：%r" % (confirmed,))
            info = {}
            if not os.path.isfile(formal):
                problems.append("正式路徑無產物：%s" % formal)
            else:
                probs, info = _kml_problems(formal)
                problems.extend(probs)
            rec("case3_mcp_confirm_formal", "FAIL" if problems else "PASS",
                "; ".join(problems) or
                "confirm 成功；正式 KML %d bytes sha256=%s（未撞 OUTPUT_EXISTS）"
                % (os.path.getsize(formal), _sha256(formal)[:12] if os.path.isfile(formal) else "-"))

    # ── case4 適配器層缺口現狀（斷言 d）：單帶 _preview_mode 不重導向 ───────
    gap_path = os.path.join(ws, "gap_formal.kml")
    try:
        gap_res = recording._inner.propose_change(
            mxd, {"action": "kml_export", "layer": BASIS, "output_path": gap_path,
                  "_preview_mode": True}, os.path.join(ws, "gap_preview.png"))
        gap_err = ""
    except Exception as exc:  # noqa: BLE001
        gap_res, gap_err = {}, "%s: %s" % (type(exc).__name__, str(exc)[:150])
    if gap_err:
        rec("case4_adapter_layer_gap", "FAIL",
            "單旗標 propose 拋例外（非缺口預期）：%s" % gap_err)
    elif os.path.isfile(gap_path):
        rec("case4_adapter_layer_gap", "FAIL",
            "適配器層缺口（待修）：arcpy_legacy_adapter.py:117-119 單帶 _preview_mode "
            "未重導向，preview 直寫正式路徑 %s（%d bytes）"
            % (gap_path, os.path.getsize(gap_path)))
    else:
        rec("case4_adapter_layer_gap", "PASS",
            "單旗標即隔離（與既有認知相反，缺口已修）：%r" % (gap_res,))

    print("WORKSPACE: %s" % ws)
    return report()


if __name__ == "__main__":
    sys.exit(main())
