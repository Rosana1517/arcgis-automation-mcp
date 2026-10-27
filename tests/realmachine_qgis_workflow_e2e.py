# -*- coding: utf-8 -*-
"""realmachine_qgis_workflow_e2e：工作流入口（MCP `run_workflow`）跑 QGIS buffer。

L1 矩陣 (b) 工作流 × QGIS 的真機證據。過去這條路只有 ArcGIS：`run_workflow`
一律用「偵測到的 ArcGIS adapter」建 job，`.qgs` 專案因此被派給 ArcGIS 適配器；
ArcGIS 授權壞掉時整支工具直接拋 AdapterNotFoundError。本次修好兩處
（`workflow_tool.select_engine` + 偵測容錯），本腳本用真的 MCP stdio 客戶端
呼叫真的 `run_workflow` 驗證：

    initialize → tools/call run_workflow(.qgs, 單一 buffer 節點) → 幾何驗收

斷言：status=ok、success=true、success_count=1、產物存在且與已知良好成果
（捷運 300m，12 筆 Polygon、extent 逐邊差 < 0.01m、CRS=TWD97_TM2）一致。

退出碼：PASS=0、FAIL=1、NOT_RUN=2（缺 QGIS／venv／測試資料）。
"""
from __future__ import annotations

import glob
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_PY = os.path.join(REPO, "arcmap_mcp_server", "server.py")
VENV_PY = os.path.join(REPO, ".venv-mcp", "Scripts", "python.exe")
QGIS_ROOT = r"D:\安裝位置"
OGRINFO = os.path.join(QGIS_ROOT, "bin", "ogrinfo.exe")
SRC_STEM = r"C:\Users\Tong\Desktop\其他\論文\GIS\shp\捷運"
KNOWN_GOOD = r"C:\Users\Tong\Desktop\其他\論文\GIS\捷運_300m.shp"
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
            shutil.copyfile(src, dst_stem + ext)


class McpStdioClient:
    """最小 MCP 客戶端：換行分隔的 JSON-RPC 2.0（與 P0-4 腳本同構）。"""

    def __init__(self, argv, env, cwd):
        self.proc = subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8",
            errors="replace", env=env, cwd=cwd)
        self._lines: queue.Queue = queue.Queue()
        self._stderr: list[str] = []
        threading.Thread(target=self._pump, args=(self.proc.stdout, self._lines),
                         daemon=True).start()
        threading.Thread(target=self._drain_err, daemon=True).start()
        self._next_id = 0

    def _pump(self, stream, sink):
        for line in stream:
            sink.put(line)
        sink.put(None)

    def _drain_err(self):
        for line in self.proc.stderr:
            self._stderr.append(line)

    def _send(self, payload):
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

    def notify(self, method, params=None):
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def request(self, method, params=None, timeout=600):
        self._next_id += 1
        rid = self._next_id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                line = self._lines.get(timeout=max(0.1, deadline - time.time()))
            except queue.Empty:
                break
            if line is None:
                raise RuntimeError("server 關閉 stdout；stderr=%s"
                                   % "".join(self._stderr)[-800:])
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == rid:
                return msg
        raise TimeoutError("MCP 請求逾時：%s（stderr=%s）"
                           % (method, "".join(self._stderr)[-800:]))

    def call_tool(self, name, arguments, timeout=600):
        msg = self.request("tools/call", {"name": name, "arguments": arguments}, timeout)
        if "error" in msg:
            raise RuntimeError("MCP error：%r" % (msg["error"],))
        result = msg.get("result") or {}
        texts = [p.get("text", "") for p in result.get("content", []) if p.get("type") == "text"]
        payload = json.loads(texts[0]) if texts else {}
        if result.get("isError"):
            raise RuntimeError("工具回報 isError：%r" % (payload,))
        return payload

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def main() -> int:
    if not (os.path.isfile(VENV_PY) and os.path.isfile(SERVER_PY)):
        rec("preflight", "NOT_RUN", "缺 .venv-mcp 或 server.py")
        return 2
    if not os.path.isfile(OGRINFO) or not os.path.isfile(SRC_STEM + ".shp"):
        rec("preflight", "NOT_RUN", "缺 QGIS ogrinfo 或測試資料 %s.shp" % SRC_STEM)
        return 2

    work = os.path.join(REPO, ".tmp", "p1_1_workflow_e2e")
    if os.path.isdir(work):
        shutil.rmtree(work)
    os.makedirs(work)
    src = os.path.join(work, "mrt.shp")
    formal = os.path.join(work, "mrt_300m.shp")
    project = os.path.join(work, "proj.qgs")
    copy_shp(SRC_STEM, os.path.splitext(src)[0])
    with open(project, "w", encoding="utf-8") as fh:
        fh.write("<qgis><layername>mrt</layername></qgis>")

    workflow = {
        "id": "wf-qgis-buffer", "name": "QGIS buffer 300m",
        "nodes": [{
            "id": "n1", "type": "buffer", "label": "緩衝 300m",
            "params": {"input_layer": src, "distance": "300 Meters",
                       "output_path": formal},
        }],
        "edges": [],
    }

    env = dict(os.environ)
    env["ARCGIS_WORKSPACE_ROOT"] = work
    env["ARCGIS_QGIS_ROOT"] = QGIS_ROOT
    env["ARCGIS_JOBS_DB"] = os.path.join(work, "jobs.db")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    client = McpStdioClient([VENV_PY, SERVER_PY], env, REPO)
    try:
        init = client.request("initialize", {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "realmachine-qgis-workflow", "version": "1.0"}})
        rec("case1_initialize", "PASS" if "result" in init else "FAIL",
            "server=%r" % ((init.get("result") or {}).get("serverInfo"),))
        client.notify("notifications/initialized")

        result = client.call_tool("run_workflow", {"project_path": project,
                                                   "workflow": workflow})
        steps = result.get("steps") or []
        ok = (result.get("status") == "ok" and result.get("success") is True
              and result.get("success_count") == 1 and result.get("failure_count") == 0)
        rec("case2_workflow_succeeded", "PASS" if ok else "FAIL",
            "status=%s success=%s count=%s/%s step0=%s"
            % (result.get("status"), result.get("success"), result.get("success_count"),
               result.get("failure_count"),
               json.dumps(steps[0], ensure_ascii=False)[:160] if steps else "—"))

        # 工作流節點依設計只能 propose（JobScopedMCPTools.workflow_preview_only，
        # KF-023：工作流不得自行 confirm，寫入必須經 Application Service 人工核准）。
        # 因此驗的是：正式路徑零產物 + 隔離預覽產物存在且幾何正確。
        # 兩層隔離：mcp_tools 先把 output 重導向到 <workspace>/.previews/
        # preview_<job>_output.shp，QgisAdapter 再收進同層 _qgis_preview/。
        previews = sorted(glob.glob(os.path.join(
            work, ".previews", "_qgis_preview", "preview_*_output.shp")))
        preview = previews[-1] if previews else ""
        out_geom = ogrinfo_summary(preview) if preview and os.path.exists(preview) else {}
        ref_geom = ogrinfo_summary(KNOWN_GOOD)
        extent_ok = bool(out_geom.get("extent") and ref_geom.get("extent") and all(
            abs(a - b) < 0.01 for a, b in zip(out_geom["extent"], ref_geom["extent"])))
        step0 = (steps[0] if steps else {})
        preview_only = (step0.get("result") or {}).get("preview_only") is True
        ok = (preview_only and not os.path.exists(formal) and os.path.exists(preview)
              and extent_ok
              and out_geom.get("feature_count") == ref_geom.get("feature_count")
              and out_geom.get("geometry") == "Polygon"
              and _prj_is_twd97_tm2(preview))
        rec("case3_preview_isolated_geometry", "PASS" if ok else "FAIL",
            "preview_only=%s 正式路徑存在=%s 預覽存在=%s features=%s/%s geom=%s "
            "extent_match=%s prj_twd97tm2=%s"
            % (preview_only, os.path.exists(formal), os.path.exists(preview),
               out_geom.get("feature_count"), ref_geom.get("feature_count"),
               out_geom.get("geometry"), extent_ok, _prj_is_twd97_tm2(preview)))
    except Exception as exc:  # noqa: BLE001 — 真機腳本：任何例外都要留下原因
        rec("e2e_exception", "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:400]))
    finally:
        client.close()

    print("WORK_DIR: %s" % work)
    fails = [r for r in RESULTS if r["status"] == "FAIL"]
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=2))
    print("VERDICT: %s" % ("PASS" if not fails else "FAIL"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
