# -*- coding: utf-8 -*-
"""realmachine_gui_qgis_e2e：GUI 控制台（橋接 HTTP API）對 .qgs 專案跑 QGIS buffer。

P1-1 的完成判準：「GUI 對 `.qgs` 專案跑 buffer 真機通過；risk/digest/approve
護欄對 QGIS 同樣生效」。本腳本起**真的**橋接服務（真的 `Bridge`、真的
`ThreadingHTTPServer`、真的 QGIS 4.2.3），用真的 HTTP 請求跑完整鏈：

    GET  /api/environment          → engines.qgis.available
    POST /api/plan                 → digest + risk（引擎由 .qgs 推得 qgis）
    POST /api/execute              → accepted（approved_by + digest）
    GET  /api/runs                 → run 收尾、runtime_id=qgis、產物存在
    POST /api/execute（壞 digest／空核准／danger 未打確認字）→ 400

幾何驗收：輸出 extent 必須等於輸入 extent 各邊外擴 100m（誤差 < 1m），
要素數與輸入相同、幾何型別為 Polygon。

紀律：`.qgs` 是「最小專案標記檔」——本流程只用它做引擎判定與留痕，不開專案
本體（adapter 是資料層操作，改 .qgs 本體屬 P1-5）。工作區用橋接自己的
workspace（路徑含中文）：2026-10-27 實測 qgis_process 直接吃 argv 不受 cp950
影響，產物正常落地。

退出碼：PASS=0、FAIL=1、NOT_RUN=2（缺 QGIS／測試資料）。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BRIDGE_DIR = REPO / "gui-redesign" / "bridge"
sys.path.insert(0, str(BRIDGE_DIR))
sys.path.insert(0, str(REPO / "src"))

QGIS_ROOT = r"D:\安裝位置"
OGRINFO = os.path.join(QGIS_ROOT, "bin", "ogrinfo.exe")
SRC_STEM = r"C:\Users\Tong\Desktop\其他\論文\GIS\shp\捷運"
# 已知良好成果（ArcGIS 路徑早年產出、P0-1/P0-4 已逐邊驗過）：捷運 300m buffer。
# 用它當幾何基準，避免拿「地理座標輸入的 extent」去比「投影後輸出的 extent」
# ——輸入是 GCS_TWD_1997（度），buffer 前會先投影到 EPSG:3826（公尺）。
KNOWN_GOOD = r"C:\Users\Tong\Desktop\其他\論文\GIS\捷運_300m.shp"
DISTANCE_M = 300
RESULTS: list[dict] = []


def rec(case: str, status: str, reason: str = "") -> None:
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def ogrinfo_summary(path: str) -> dict:
    out = subprocess.run([OGRINFO, "-so", "-al", path], capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    text = (out.stdout or "") + (out.stderr or "")
    extent = re.search(
        r"Extent:\s*\(([-\d.]+),\s*([-\d.]+)\)\s*-\s*\(([-\d.]+),\s*([-\d.]+)\)", text)
    count = re.search(r"Feature Count:\s*(\d+)", text)
    geom = re.search(r"Geometry:\s*(\w+)", text)
    return {"extent": tuple(float(v) for v in extent.groups()) if extent else None,
            "feature_count": int(count.group(1)) if count else None,
            "geometry": geom.group(1) if geom else None}


def _prj_is_twd97_tm2(shp_path: str) -> bool:
    prj = os.path.splitext(shp_path)[0] + ".prj"
    try:
        with open(prj, encoding="utf-8", errors="replace") as fh:
            return fh.read().lstrip().upper().startswith('PROJCS["TWD97_TM2_ZONE_121')
    except OSError:
        return False


def copy_shp(src_stem: str, dst_stem: str) -> None:
    for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        src = src_stem + ext
        if os.path.isfile(src):
            with open(src, "rb") as fh_in, open(dst_stem + ext, "wb") as fh_out:
                fh_out.write(fh_in.read())


def _post(base: str, path: str, payload: dict, timeout: int = 300):
    req = urllib.request.Request(
        base + path, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "X-ArcGIS-Bridge": "1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


def _get(base: str, path: str, timeout: int = 120):
    with urllib.request.urlopen(base + path, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _wait_run(base: str, run_id: str, timeout: float = 180.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        _, data = _get(base, "/api/runs")
        for run in data.get("runs") or []:
            if run.get("run_id") == run_id:
                last = run
                if run.get("status") not in ("accepted", "running"):
                    return run
        time.sleep(0.4)
    raise TimeoutError("run %s 未在 %.0fs 內收尾：%s" % (run_id, timeout, last.get("status")))


def main() -> int:
    if not os.path.isfile(OGRINFO):
        rec("preflight", "NOT_RUN", "缺 QGIS ogrinfo：%s" % OGRINFO)
        return 2
    if not os.path.isfile(SRC_STEM + ".shp"):
        rec("preflight", "NOT_RUN", "缺測試資料：%s.shp" % SRC_STEM)
        return 2

    work_root = REPO / ".tmp" / "p1_1_gui_e2e"
    work_root.mkdir(parents=True, exist_ok=True)
    os.environ["ARCGIS_QGIS_ROOT"] = QGIS_ROOT
    os.environ["ARCGIS_RUN_STORE"] = str(work_root / "runs.db")

    import service  # noqa: E402  — 必須在設完 ARCGIS_QGIS_ROOT 之後 import

    saved_store = service.RUN_STORE_PATH
    service.RUN_STORE_PATH = work_root / "runs.db"
    bridge = service.Bridge()
    from http_api import _HOST_ALLOWLIST, Handler  # noqa: E402

    Handler.bridge = bridge
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    _HOST_ALLOWLIST.update({"127.0.0.1:%d" % port, "localhost:%d" % port})
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % port
    try:
        # 工作區內（含中文路徑）建立測試資產
        case_dir = Path(bridge.workspace) / ("qgis_e2e_%d" % int(time.time()))
        case_dir.mkdir(parents=True, exist_ok=True)
        src = str(case_dir / "mrt.shp")
        copy_shp(SRC_STEM, os.path.splitext(src)[0])
        project = str(case_dir / "proj.qgs")
        with open(project, "w", encoding="utf-8") as fh:
            fh.write("<qgis><layername>mrt</layername></qgis>")

        # ── 1. 環境：QGIS 引擎對 GUI 可見 ──────────────────────────────
        _, env = _get(base, "/api/environment")
        qgis = (env.get("engines") or {}).get("qgis") or {}
        rec("case1_environment_qgis", "PASS" if qgis.get("available") else "FAIL",
            "available=%s version=%r exe=%s" % (
                qgis.get("available"), qgis.get("version"),
                os.path.basename(qgis.get("exe") or "")))

        # ── 2. plan：.qgs 推得 qgis 引擎 + 風險分級 ────────────────────
        # 明確給 arguments：預設任務的輸入是橋接 workspace 的 trace_points3，
        # 這裡要驗「捷運 12 筆 → buffer」的幾何，故自己指定輸入與輸出。
        args = {"input_layer": src,
                "output_path": str(case_dir / "mrt_100m.shp"),
                "distance": {"value": DISTANCE_M, "unit": "meter"}}
        status, planned = _post(base, "/api/plan", {
            "text": "GUI QGIS buffer 300m", "tool": "buffer",
            "project_path": project, "arguments": args})
        ok = (status == 200 and planned.get("engine") == "qgis"
              and planned.get("digest") and planned.get("risk", {}).get("level") == "info")
        rec("case2_plan_routes_qgis", "PASS" if ok else "FAIL",
            "status=%s engine=%s risk=%s digest=%s" % (
                status, planned.get("engine"), (planned.get("risk") or {}).get("level"),
                str(planned.get("digest"))[:12]))
        if not ok:
            raise RuntimeError("plan 失敗：%s" % json.dumps(planned, ensure_ascii=False)[:400])

        args = planned["arguments"]

        # ── 3. execute：核准後真的跑 qgis_process ──────────────────────
        status, accepted = _post(base, "/api/execute", {
            "arguments": args, "preview_digest": planned["digest"],
            "approved_by": "realmachine-e2e", "label": "GUI QGIS buffer 300m",
            "tool": "buffer", "engine": planned["engine"]})
        ok = status == 200 and accepted.get("run_id") and accepted.get("engine") == "qgis"
        rec("case3_execute_accepted", "PASS" if ok else "FAIL",
            "status=%s run=%s engine=%s" % (status, str(accepted.get("run_id"))[:8],
                                            accepted.get("engine")))
        if not ok:
            raise RuntimeError("execute 被拒：%s" % json.dumps(accepted, ensure_ascii=False)[:400])

        run = _wait_run(base, accepted["run_id"])
        output = args["output_path"]
        out_geom = ogrinfo_summary(output) if os.path.exists(output) else {}
        ref_geom = ogrinfo_summary(KNOWN_GOOD) if os.path.exists(KNOWN_GOOD) else {}
        extent_ok = bool(out_geom.get("extent") and ref_geom.get("extent") and all(
            abs(a - b) < 0.01 for a, b in zip(out_geom["extent"], ref_geom["extent"])))
        ok = (run.get("status") == "succeeded" and run.get("runtime_id") == "qgis"
              and os.path.exists(output) and extent_ok
              and out_geom.get("feature_count") == ref_geom.get("feature_count")
              and out_geom.get("geometry") == "Polygon"
              and _prj_is_twd97_tm2(output))
        rec("case4_run_succeeded_geometry", "PASS" if ok else "FAIL",
            "status=%s runtime=%s features=%s/%s geom=%s extent_vs_known_good=%s prj_twd97tm2=%s"
            % (run.get("status"), run.get("runtime_id"), out_geom.get("feature_count"),
               ref_geom.get("feature_count"), out_geom.get("geometry"), extent_ok,
               _prj_is_twd97_tm2(output)))

        # ── 4. 護欄：digest 不符 / 核准者為空（各用全新輸出路徑，避免被
        #      「輸出已存在」的 danger 閘提前攔下而測不到目標閘門）───────
        args5 = dict(args, output_path=str(case_dir / "guard_digest.shp"))
        status, planned5 = _post(base, "/api/plan", {
            "text": "digest 護欄", "tool": "buffer", "project_path": project,
            "arguments": args5})
        status, body = _post(base, "/api/execute", {
            "arguments": planned5.get("arguments"), "preview_digest": "0" * 64,
            "approved_by": "realmachine-e2e", "label": "x", "tool": "buffer",
            "engine": "qgis"})
        ok = status == 400 and "preview_digest" in str(body.get("error"))
        rec("case5_digest_guard", "PASS" if ok else "FAIL",
            "status=%s error=%s" % (status, str(body.get("error"))[:90]))

        args6 = dict(args, output_path=str(case_dir / "guard_approver.shp"))
        status, planned6 = _post(base, "/api/plan", {
            "text": "核准者護欄", "tool": "buffer", "project_path": project,
            "arguments": args6})
        status, body = _post(base, "/api/execute", {
            "arguments": planned6.get("arguments"),
            "preview_digest": planned6.get("digest"),
            "approved_by": "   ", "label": "x", "tool": "buffer", "engine": "qgis"})
        ok = status == 400 and "approved_by" in str(body.get("error"))
        rec("case6_approver_guard", "PASS" if ok else "FAIL",
            "status=%s error=%s" % (status, str(body.get("error"))[:90]))

        # ── 5. 護欄：danger 需 typed confirmation ─────────────────────
        danger_out = str(case_dir / "exists.shp")
        with open(danger_out, "w", encoding="utf-8") as fh:
            fh.write("x")                       # 輸出已存在 → danger
        status, planned2 = _post(base, "/api/plan", {
            "text": "danger 案例", "tool": "buffer", "project_path": project,
            "arguments": dict(args, output_path=danger_out)})
        level = (planned2.get("risk") or {}).get("level")
        status_no, body_no = _post(base, "/api/execute", {
            "arguments": planned2.get("arguments"), "preview_digest": planned2.get("digest"),
            "approved_by": "realmachine-e2e", "label": "x", "tool": "buffer",
            "engine": "qgis"})
        status_yes, body_yes = _post(base, "/api/execute", {
            "arguments": planned2.get("arguments"), "preview_digest": planned2.get("digest"),
            "approved_by": "realmachine-e2e", "label": "danger 已確認", "tool": "buffer",
            "engine": "qgis", "approve_text": "確認執行"})
        ok = (level == "danger" and status_no == 400
              and body_no.get("confirm_text") == "確認執行" and status_yes == 200)
        rec("case7_danger_typed_confirmation", "PASS" if ok else "FAIL",
            "risk=%s 未打確認字=%s confirm_text=%r 打了=%s"
            % (level, status_no, body_no.get("confirm_text"), status_yes))
        if status_yes == 200:
            _wait_run(base, body_yes["run_id"])
    except Exception as exc:  # noqa: BLE001 — 真機腳本：任何例外都要留下原因
        rec("e2e_exception", "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:400]))
    finally:
        httpd.shutdown()
        httpd.server_close()
        service.RUN_STORE_PATH = saved_store

    fails = [r for r in RESULTS if r["status"] == "FAIL"]
    print("SUMMARY: %d cases, %d FAIL, %d PASS"
          % (len(RESULTS), len(fails), len(RESULTS) - len(fails)))
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=2))
    print("VERDICT: %s" % ("PASS" if not fails else "FAIL"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
