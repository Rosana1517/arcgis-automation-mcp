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

import json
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
from license_gate import enforce as enforce_license  # noqa: E402

MAX_BODY_BYTES = 1_000_000
POST_HEADER = "X-ArcGIS-Bridge"
POST_HEADER_VALUE = "1"

# 本服務只服務本機 GUI：Host 白名單（帶/不帶埠；含 IPv6 迴環）。
_HOST_ALLOWLIST = {
    "127.0.0.1", "localhost", "[::1]",
    "127.0.0.1:%d" % PORT, "localhost:%d" % PORT, "[::1]:%d" % PORT,
}


class Handler(BaseHTTPRequestHandler):
    bridge: Bridge

    # 拒絕請求前最多丟棄這麼多請求體（8MB）。超過代表客戶端在送大檔，為一個
    # 必被拒絕的請求燒 IO 不划算，直接關連線。
    _DRAIN_LIMIT_BYTES = 8 * 1024 * 1024

    def log_message(self, *args):  # 安靜
        pass

    def _drain_body(self) -> None:
        """讀掉並丟棄請求體，讓 4xx 穩定送達（獨立審查 B-2）。

        RFC 7230 §6.6：伺服器在讀完 body 前就回 4xx 並關連線，客戶端可能收到
        RST 而非回應（Windows 上 WinError 10054）。護欄的語義是「不處理這個
        請求」，不是「不讀這些位元組」——丟棄既維持 fail-closed（不解析、不
        執行），也讓客戶端穩定看到 403/413。原本 413/403 各有約 1/8 機率被
        重置，在 pre-commit 閘門上表現為 flaky。
        """
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            return
        remaining = min(length, self._DRAIN_LIMIT_BYTES)
        while remaining > 0:
            try:
                chunk = self.rfile.read(min(65536, remaining))
            except OSError:
                return
            if not chunk:
                return
            remaining -= len(chunk)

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

    def _send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8") or "{}")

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
        if path.startswith("/api/runs/") and path.endswith("/events"):
            rid = path[len("/api/runs/"):-len("/events")]
            qs = {k: v for k, v in (p.split("=", 1) for p in parsed.query.split("&") if "=" in p)}
            after = int(qs.get("after", "0"))
            events = self.bridge.orchestrator._run_store.replay_events(rid, after_sequence=after)
            return self._send_json({"run_id": rid, "events": events})
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if not self._guard_request(post=True):
            return
        path = urlparse(self.path).path
        if path == "/api/preview":
            # agent 直調契約（DESIGN_NOTES）：{arguments} → digest；內部走 plan
            # 通道以附帶風險分級與審計（G-A8），對只讀 digest/arguments 的舊
            # 呼叫端向後相容。arguments 缺失/非法 → 400，不再裸拋斷連。
            body = self._read_json()
            try:
                return self._send_json(self.bridge.plan(
                    arguments=body.get("arguments") or {},
                    tool=body.get("tool") or "buffer",
                    engine=body.get("engine"),
                    project_path=body.get("project_path")))
            except Exception as exc:
                return self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, code=400)
        if path == "/api/plan":
            body = self._read_json()
            try:
                return self._send_json(self.bridge.plan(
                    text=body.get("text"), arguments=body.get("arguments"),
                    tool=body.get("tool") or "buffer",
                    engine=body.get("engine"),
                    project_path=body.get("project_path")))
            except Exception as exc:
                return self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, code=400)
        if path == "/api/execute":
            body = self._read_json()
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
            body = self._read_json()
            try:
                return self._send_json(self.bridge.plan(text=body.get("text", "")))
            except Exception as exc:
                return self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, code=400)
        if path == "/api/templates":
            body = self._read_json()
            try:
                return self._send_json(self.bridge.templates_save(body))
            except Exception as exc:
                return self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, code=400)
        if path == "/api/cancel":
            body = self._read_json()
            return self._send_json(self.bridge.cancel(body.get("run_id", "")))
        if path == "/api/reveal":
            return self._reveal(self._read_json().get("path") or "")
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
