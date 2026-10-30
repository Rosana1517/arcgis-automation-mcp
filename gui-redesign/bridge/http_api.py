# -*- coding: utf-8 -*-
"""橋接服務的 HTTP 層：路由與靜態檔案，不含業務邏輯。

端點清單見 `run_bridge.py` 的模組 docstring。

安全官護欄落地（security-audit-2026-10-18.md，動工前置條件）：
- G-A3 Host 白名單 + POST 自定義頭（X-ArcGIS-Bridge）——擋 DNS rebinding
  與 CSRF（自定義頭會觸發 CORS 預檢，跨源頁面拿不到批准）；
- G-A5 請求體上限 1MB，超限 413；
- G-A6 靜態服務包含判斷改用 Path.parents（消除 "wsx" 冒充 "ws" 前綴陷阱）；
- G-A4 /api/reveal 收緊到工作區邊界，界外 403。
"""
from __future__ import annotations

import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from service import (  # noqa: E402
    BRIDGE_DIR,
    DANGER_CONFIRM_TEXT,
    PORT,
    RUN_STORE_PATH,
    Bridge,
    RiskNotAcknowledged,
)
from http_io import JsonBodyMixin  # noqa: E402
from license_gate import enforce as enforce_license  # noqa: E402

MAX_BODY_BYTES = 1_000_000
# 專案根（`gui-redesign/bridge` 往上兩層）——.env / workspace_root.txt 都放這裡。
REPO_ROOT = BRIDGE_DIR.parent.parent
POST_HEADER = "X-ArcGIS-Bridge"
POST_HEADER_VALUE = "1"

# 本服務只服務本機 GUI：Host 白名單（帶/不帶埠；含 IPv6 迴環）。
_HOST_ALLOWLIST = {
    "127.0.0.1", "localhost", "[::1]",
    "127.0.0.1:%d" % PORT, "localhost:%d" % PORT, "[::1]:%d" % PORT,
}


def _find_run(rows: list[dict], run_id: str) -> dict | None:
    """從 list_runs() 的結果挑一筆（找不到回 None）。純資料篩選，不碰 RunStore。"""
    return next((r for r in rows if r["run_id"] == run_id), None)


class Handler(JsonBodyMixin, BaseHTTPRequestHandler):
    bridge: Bridge

    # P3 FINDING-003：閒置／半開連線不得無限占用執行緒（每個請求一條執行緒，
    # 沒有逾時就永不回收）。`handle_one_request` 會把 socket.timeout 轉成
    # `close_connection`，因此只影響「送一半就消失」的客戶端；正常請求不受
    # 影響——最慢的 /api/mapstate 冷取樣約 11.5s，30s 餘裕充足。
    timeout = 30

    def log_message(self, *args):  # 安靜
        pass

    # 請求體讀寫（_drain_body／_send_json／_read_json）在 http_io.JsonBodyMixin：
    # 本檔逼近 300 行上限，且位元組進出與路由分開本來就更好讀。

    # ── 護欄（G-A3/G-A5）─────────────────────────────────────
    def _guard_request(self, *, post: bool) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in _HOST_ALLOWLIST:
            self._drain_body()
            self.send_response(403)
            self.end_headers()
            return False
        if post:
            if self.headers.get(POST_HEADER) != POST_HEADER_VALUE:
                self._drain_body()
                self.send_response(403)
                self.end_headers()
                return False
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length > MAX_BODY_BYTES:
                self._drain_body()
                self.send_response(413)
                self.end_headers()
                return False
        return True

    def _serve_static(self, rel_path: str):
        # G-A6： parents 包含判斷，不用字串前綴（"final2" 冒充 "final" 類陷阱）。
        static_root = (BRIDGE_DIR.parent / "final").resolve()
        try:
            target = (static_root / rel_path).resolve()
        except OSError:
            target = None
        if target is None or static_root not in target.parents:
            self.send_response(403)
            self.end_headers()
            return
        if not target.exists():
            self.send_response(404)
            self.end_headers()
            return
        ctype = ("text/html; charset=utf-8" if target.suffix == ".html"
                 else "application/javascript; charset=utf-8")
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._guard_request(post=False):
            return
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/" or path == "/index.html":
            return self._serve_static("arcgis-console.html")
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path.startswith("/vendor/"):
            return self._serve_static(path.lstrip("/"))
        if path == "/api/environment":
            return self._send_json(self.bridge.environment)
        if path == "/api/runs":
            return self._send_json({"runs": self.bridge.list_runs(),
                                    "environment": self.bridge.environment})
        if path == "/api/mapstate":
            return self._send_json(self.bridge.mapstate())
        if path == "/api/templates":
            return self._send_json(self.bridge.templates_list())
        if path == "/api/diagnostics":
            # 排障用：取消語義、背景執行緒例外、佇列/鎖狀態（GUI 不消費此端點）
            return self._send_json(self.bridge.diagnostics())
        if path.startswith("/api/runs/") and not path.endswith("/events"):
            # P0-5：單筆 run 的即時狀態。執行期事件現在是串流的，輪詢這支就能
            # 看到 status／sequence 推進，不必每次拉整份 /api/runs（50 筆）。
            rid = path[len("/api/runs/"):]
            row = _find_run(self.bridge.list_runs(), rid)
            if row is None:
                return self._send_json({"error": "run not found"}, code=404)
            return self._send_json(row)
        if path.startswith("/api/runs/") and path.endswith("/events"):
            rid = path[len("/api/runs/"):-len("/events")]
            qs = {k: v for k, v in (p.split("=", 1) for p in parsed.query.split("&") if "=" in p)}
            # FINDING-002：after 非整數原本裸拋 ValueError → 連線被重置；改為 400。
            try:
                after = int(qs.get("after", "0"))
            except (TypeError, ValueError):
                return self._send_json({"error": "after 必須是整數"}, code=400)
            # FINDING-006：HTTP 層不直接碰 orchestrator 的私有 RunStore。
            return self._send_json({"run_id": rid,
                                    "events": self.bridge.replay_events(rid, after=after)})
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if not self._guard_request(post=True):
            return
        path = urlparse(self.path).path
        # 請求體只讀一次（每個 POST 端點都要它）。格式不合法在單一位置轉 400
        # （FINDING-002）：Content-Length 非整數／body 非合法 JSON／非 UTF-8
        # 原本裸拋 ValueError，會冒到 handle_one_request 直接關連線，客戶端只
        # 看到 RST（WinError 10054），分不清是格式錯還是護欄擋下。
        try:
            body = self._read_json()
        except (TypeError, ValueError):
            return self._send_json({"error": "invalid JSON body"}, code=400)
        if path == "/api/preview":
            # agent 直調契約（DESIGN_NOTES）：{arguments} → digest；內部走 plan
            # 通道以附帶風險分級與審計（G-A8），對只讀 digest/arguments 的舊
            # 呼叫端向後相容。arguments 缺失/非法 → 400，不再裸拋斷連。
            try:
                return self._send_json(self.bridge.plan(
                    arguments=body.get("arguments") or {},
                    tool=body.get("tool") or "buffer",
                    engine=body.get("engine"),
                    project_path=body.get("project_path")))
            except Exception as exc:
                return self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, code=400)
        if path == "/api/plan":
            try:
                return self._send_json(self.bridge.plan(
                    text=body.get("text"), arguments=body.get("arguments"),
                    tool=body.get("tool") or "buffer",
                    engine=body.get("engine"),
                    project_path=body.get("project_path"),
                    params=body.get("params")))
            except Exception as exc:
                return self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, code=400)
        if path == "/api/execute":
            args = body.get("arguments", {})
            try:
                # G-A1：digest 必帶（兩段式）；G-A2：approve_text 收口 danger 確認。
                return self._send_json(self.bridge.execute_async(
                    args,
                    preview_digest=body.get("preview_digest") or "",
                    approved_by=body.get("approved_by") or "",
                    label=body.get("label") or "Buffer run",
                    approve_text=body.get("approve_text"),
                    tool=body.get("tool") or "buffer",
                    engine=body.get("engine"),
                ))
            except RiskNotAcknowledged as exc:
                return self._send_json(
                    {"error": str(exc), "risk": exc.risk,
                     "confirm_text": DANGER_CONFIRM_TEXT}, code=400)
            except Exception as exc:
                return self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, code=400)
        if path == "/api/dispatch":
            # 相容端點：現在只做「自然語言 → 預覽+風險」（G-A1 拆除自動核准）。
            try:
                return self._send_json(self.bridge.plan(text=body.get("text", "")))
            except Exception as exc:
                return self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, code=400)
        if path == "/api/templates":
            try:
                return self._send_json(self.bridge.templates_save(body))
            except Exception as exc:
                return self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, code=400)
        if path == "/api/cancel":
            return self._send_json(self.bridge.cancel(body.get("run_id", "")))
        if path == "/api/reveal":
            return self._reveal(body.get("path") or "")
        self.send_response(404)
        self.end_headers()

    def _reveal(self, target: str):
        """在檔案總管選取輸出檔（QA S3）。
        G-A4：只允許工作區邊界內的路徑——界外一律 403（原為任意路徑探針）。
        """
        if not target or not os.path.exists(target):
            return self._send_json({"ok": False, "error": "path not found"}, code=404)
        root = os.environ.get("ARCGIS_WORKSPACE_ROOT") or str(self.bridge.workspace)
        try:
            from arcgis_automation.workspace_paths import is_path_within
        except ImportError:  # pragma: no cover - 防禦：邊界模組缺失時寧可拒
            return self._send_json({"ok": False, "error": "boundary policy unavailable"},
                                   code=500)
        if not is_path_within(root, target):
            return self._send_json({"ok": False, "error": "path outside workspace"}, code=403)
        try:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(target)])
            return self._send_json({"ok": True})
        except Exception as exc:
            try:
                os.startfile(os.path.dirname(os.path.normpath(target)))
                return self._send_json({"ok": True, "fallback": "folder"})
            except Exception as exc2:
                return self._send_json(
                    {"ok": False, "error": "%s / %s" % (exc, exc2)}, code=500)


def main() -> None:
    # P1-10：先套用專案根的 .env，再過授權閘門。只取 `LLM_` 前綴——橋接自己擁有
    # 工作區／預覽目錄佈局（stage_workspace 會反向覆寫 ARCGIS_WORKSPACE_ROOT），
    # 若它同時吃 .env 的 ARCGIS_PREVIEW_DIR，那個路徑幾乎必然落在橋接政策根外，
    # 組裝階段就拋 PreviewDirOutsideWorkspaceError。安全開關另外由 SECURITY_KEYS 擋掉：
    # .env 是隨產品發出的檔案，它能寫 ARCGIS_LICENSE_REQUIRED=0 就等於閘門可關。
    from arcgis_automation import config as _cfg

    _report = _cfg.apply_project_config(
        REPO_ROOT, deny_keys=_cfg.SECURITY_KEYS, allow_prefixes=("LLM_",),
        root_files=False)
    if _report["applied"]:
        print("[config] 套用 %s：%s" % (_report["path"], ", ".join(_report["applied"])))
    if _report["denied"]:
        print("[config] ⚠ 忽略 .env 的安全開關（只能由 OS 環境變數設定）：%s"
              % ", ".join(_report["denied"]))
    # A1 收費載體：未通過授權驗證就不起服務（GUI 控制台與 start_bridge.bat
    # 都經過這個入口，一道閘門覆蓋整條橋接鏈）。預設 fail closed。
    enforce_license()
    bridge = Bridge()
    Handler.bridge = bridge
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    env = bridge.environment
    print("=" * 60)
    print("ArcGIS 自動化 · 真機聯動橋接服務已啟動")
    print("  頁面:      http://localhost:%d/" % PORT)
    print("  API:       http://localhost:%d/api/runs" % PORT)
    print("  環境:      %s · ArcPy %s · %s" % (
        env.get("status"), env.get("arcpy_version"), env.get("product")))
    print("  worker:    %s" % env.get("python_executable"))
    print("  workspace: %s" % bridge.workspace)
    print("  run store: %s" % RUN_STORE_PATH)
    print("  護欄:      Host 白名單 + POST %s:1 + 兩段式 digest 閘" % POST_HEADER)
    if bridge.reconciled:
        print("  孤兒回收:  %d 筆殘留 running → 已補寫 failed" % len(bridge.reconciled))
    print("=" * 60)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止橋接服務")
