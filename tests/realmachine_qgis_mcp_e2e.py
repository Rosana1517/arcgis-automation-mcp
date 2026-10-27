# -*- coding: utf-8 -*-
"""realmachine_qgis_mcp_e2e：透過 MCP 工具的 QGIS buffer 真機端到端。

P0-4。過去 QGIS 的真機證據都是「直接呼叫 QgisAdapter」，沒有一筆走產品入口。
本腳本用真正的 MCP stdio 客戶端（JSON-RPC over stdio）啟動
`arcmap_mcp_server/server.py`，依序呼叫三個 MCP 工具：

    read_state(.qgs) → propose_change(buffer 300m) → confirm_commit

斷言（P0-1 完成判準的第三條也靠這裡）：
  1. read_state 回 status=success 且 supported_actions 含 buffer。
  2. propose_change 回 success，正式輸出路徑「零產物」。
  3. confirm_commit 後正式產物存在，幾何與已知良好成果一致
     （12 筆 Polygon、extent 逐邊差 < 0.01m、CRS=TWD97_TM2_zone_121）。

紀律：資料先複製到 ASCII 8.3 短路徑（中文路徑經 .bat 會被 cp950 弄壞）。
退出碼：PASS=0、FAIL=1、NOT_RUN=2（缺 QGIS／venv／測試資料）。
"""
from __future__ import print_function

import ctypes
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
RESULTS = []


def rec(case, status, reason=""):
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def short(path):
    buf = ctypes.create_unicode_buffer(512)
    ctypes.windll.kernel32.GetShortPathNameW(path, buf, 512)
    return buf.value or path


def copy_shp(src_stem, dst_stem):
    for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        src = src_stem + ext
        if os.path.isfile(src):
            shutil.copyfile(src, dst_stem + ext)


class McpStdioClient:
    """最小 MCP 客戶端：換行分隔的 JSON-RPC 2.0，只實作本測試需要的請求。"""

    def __init__(self, argv, env, cwd):
        self.proc = subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8",
            errors="replace", env=env, cwd=cwd)
        self._lines = queue.Queue()
        self._stderr = []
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

    def request(self, method, params=None, timeout=180):
        self._next_id += 1
        rid = self._next_id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method,
                    "params": params or {}})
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
                continue  # 非 JSON 的雜訊行（不該出現，但別讓它掩蓋真錯）
            if msg.get("id") == rid:
                return msg
        raise TimeoutError("MCP 請求逾時：%s（stderr=%s）"
                           % (method, "".join(self._stderr)[-800:]))

    def call_tool(self, name, arguments, timeout=180):
        msg = self.request("tools/call", {"name": name, "arguments": arguments}, timeout)
        if "error" in msg:
            raise RuntimeError("MCP error：%r" % (msg["error"],))
        result = msg.get("result") or {}
        texts = [part.get("text", "") for part in result.get("content", [])
                 if part.get("type") == "text"]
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


def ogrinfo_summary(path):
    out = subprocess.run([OGRINFO, "-so", "-al", path], capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    text = (out.stdout or "") + (out.stderr or "")
    extent = re.search(
        r"Extent:\s*\(([-\d.]+),\s*([-\d.]+)\)\s*-\s*\(([-\d.]+),\s*([-\d.]+)\)", text)
    count = re.search(r"Feature Count:\s*(\d+)", text)
    geom = re.search(r"Geometry:\s*(\w+)", text)
    return {"returncode": out.returncode,
            "extent": tuple(float(v) for v in extent.groups()) if extent else None,
            "feature_count": int(count.group(1)) if count else None,
            "geometry": geom.group(1) if geom else None}


def _prj_is_twd97_tm2(shp_path):
    prj = os.path.splitext(shp_path)[0] + ".prj"
    try:
        with open(prj, encoding="utf-8", errors="replace") as fh:
            return fh.read().lstrip().upper().startswith("PROJCS[\"TWD97_TM2_ZONE_121")
    except OSError:
        return False


def main():
    if not (os.path.isfile(VENV_PY) and os.path.isfile(SERVER_PY)):
        rec("preflight", "NOT_RUN", "缺 .venv-mcp 或 server.py")
        return 2
    if not os.path.isfile(OGRINFO) or not os.path.isfile(SRC_STEM + ".shp"):
        rec("preflight", "NOT_RUN", "缺 QGIS ogrinfo 或測試資料 %s.shp" % SRC_STEM)
        return 2

    tmp_root = os.path.join(REPO, ".tmp")
    os.makedirs(tmp_root, exist_ok=True)
    work = os.path.join(short(tmp_root), "p0_4_mcp_e2e")
    if os.path.isdir(work):
        shutil.rmtree(work)
    os.makedirs(work)

    src = os.path.join(work, "mrt.shp")
    formal = os.path.join(work, "mrt_300m.shp")
    expected = os.path.join(work, "expected.shp")
    project = os.path.join(work, "proj.qgs")
    copy_shp(SRC_STEM, os.path.splitext(src)[0])
    copy_shp(os.path.splitext(KNOWN_GOOD)[0], os.path.splitext(expected)[0])
    with open(project, "w", encoding="utf-8") as fh:
        fh.write("<qgis><layername>mrt</layername></qgis>")

    env = dict(os.environ)
    env["ARCGIS_WORKSPACE_ROOT"] = work
    env["ARCGIS_QGIS_ROOT"] = QGIS_ROOT
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    client = McpStdioClient([VENV_PY, SERVER_PY], env, REPO)
    try:
        init = client.request("initialize", {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "realmachine-qgis-e2e", "version": "1.0"}})
        rec("case1_initialize", "PASS" if "result" in init else "FAIL",
            "server=%r" % ((init.get("result") or {}).get("serverInfo"),))
        client.notify("notifications/initialized")

        state = client.call_tool("read_state", {"project_path": project})
        actions = state.get("supported_actions") or []
        ok = state.get("status") == "success" and "buffer" in actions
        rec("case2_read_state", "PASS" if ok else "FAIL",
            "status=%s layers=%s actions=%d" % (state.get("status"),
                                                state.get("layers"), len(actions)))

        spec = {"action": "buffer", "input_layer": src,
                "output_path": formal, "distance": "300 Meters"}
        propose = client.call_tool("propose_change", {
            "project_path": project, "change_spec": spec,
            "preview_path": os.path.join(work, "preview.png")})
        ok = (propose.get("status") == "success"
              and not os.path.exists(formal)
              and os.path.exists(propose.get("preview_output_path") or ""))
        rec("case3_propose_isolated", "PASS" if ok else "FAIL",
            "status=%s 正式路徑存在=%s preview=%s"
            % (propose.get("status"), os.path.exists(formal),
               os.path.basename(os.path.dirname(
                   propose.get("preview_output_path") or ""))))

        commit = client.call_tool("confirm_commit", {
            "project_path": project, "change_spec": spec})
        formal_geom = ogrinfo_summary(formal) if os.path.exists(formal) else {}
        expected_geom = ogrinfo_summary(expected)
        extent_ok = bool(formal_geom.get("extent") and expected_geom.get("extent")
                         and max(abs(a - b) for a, b in zip(
                             formal_geom["extent"], expected_geom["extent"])) < 0.01)
        ok = (commit.get("status") == "success" and os.path.exists(formal)
              and extent_ok
              and formal_geom.get("feature_count") == expected_geom.get("feature_count")
              and formal_geom.get("geometry") == "Polygon"
              and _prj_is_twd97_tm2(formal))
        rec("case4_confirm_writes_formal", "PASS" if ok else "FAIL",
            "status=%s features=%s geom=%s extent_match=%s prj_twd97tm2=%s"
            % (commit.get("status"), formal_geom.get("feature_count"),
               formal_geom.get("geometry"), extent_ok, _prj_is_twd97_tm2(formal)))
    except Exception as exc:  # noqa: BLE001 -- 真機腳本：任何例外都要留下原因
        rec("e2e_exception", "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:400]))
    finally:
        client.close()

    print("WORK_DIR: %s" % work)
    fails = [r for r in RESULTS if r["status"] == "FAIL"]
    print(json.dumps({"results": RESULTS, "fail": len(fails)},
                     ensure_ascii=False, indent=2))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
