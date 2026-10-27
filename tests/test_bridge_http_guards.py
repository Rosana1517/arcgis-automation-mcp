# -*- coding: utf-8 -*-
"""橋接 HTTP 護欄迴歸測試（商業化 A4：HTTP 護欄零迴歸測試）。

這些案例起「真的」ThreadingHTTPServer + 真的 Handler + 真的 Bridge（只把耗時
的環境探針打桩），用真的 HTTP 請求打過去，因此護欄一旦被改壞就會紅：

  G-A3  Host 白名單 + POST 自定義頭 X-ArcGIS-Bridge:1（擋 DNS rebinding／CSRF）
  G-A5  請求體上限 1MB
  G-A1  兩段式：execute 必帶先前 plan 得到的 preview_digest
  G-A2  真人核准：approved_by 不可空；danger 必帶 typed confirmation「確認執行」

刻意不觸發真的 ArcMap 執行：核准通過那一案把 orchestrator.submit 打成計數樁，
只驗證「閘門確實放行到 submit」，不跑緩衝區分析。
"""
from __future__ import annotations

import http.client
import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

BRIDGE_DIR = Path(__file__).resolve().parents[1] / "gui-redesign" / "bridge"
sys.path.insert(0, str(BRIDGE_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import service  # noqa: E402

_STATIC_ENV = {
    "status": "ready", "arcpy_version": "10.4.1", "product": "ArcInfo",
    "python_executable": "C://Python27//ArcGIS10.4//python.exe",
}


@pytest.fixture(scope="module")
def live_server(tmp_path_factory):
    """起一台真的橋接服務，回傳 (base_url, bridge)。全模組共用一台。

    不用 monkeypatch（function 作用域，module 級夾具取不到）——所有改動都手動
    存取並在 teardown 歸還。
    """
    from http_api import Handler, _HOST_ALLOWLIST
    from arcgis_automation import composition_root
    from arcgis_automation.engine_router import DetectedEnvironment
    from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY

    real_build = composition_root.build_buffer_orchestrator

    run_store = tmp_path_factory.mktemp("bridge-http-guards") / "runs.db"
    saved_store = service.RUN_STORE_PATH
    saved_probe = service.probe_environment
    saved_mapstate = service.MapStateProbe
    saved_allowlist = set(_HOST_ALLOWLIST)
    import os as _os
    saved_env = {k: _os.environ.get(k) for k in
                 ("ARCGIS_RUN_STORE", "ARCGIS_WORKSPACE_ROOT")}
    httpd = None
    try:
        service.RUN_STORE_PATH = Path(run_store)
        service.probe_environment = lambda profile: dict(_STATIC_ENV)

        class _NoMapState:
            """只提供 layer_facts() 會用到的那個方法——不觸發任何 ArcMap 取樣。"""

            def __init__(self, *a, **k):
                pass

            def facts_if_cached(self):
                return {}

        service.MapStateProbe = _NoMapState
        # 護欄測試不需要真的 ArcGIS：Bridge() 會呼叫 build_buffer_orchestrator，
        # 其 detect_environment 預設參數在定義時就綁死 engine_router 的函式，
        # 直接 patch 模組屬性無效。這裡包一層注入固定的 LEGACY 偵測結果，
        # 讓測試與機器授權狀態脫鉤（引擎掛掉時原本 10 個護欄測試全 ERROR）。
        composition_root.build_buffer_orchestrator = lambda **kw: real_build(
            detect_environment=lambda: DetectedEnvironment(
                ADAPTER_ARCPY_LEGACY, r"C:\Python27\ArcGIS10.4\python.exe"),
            **kw)
        bridge = service.Bridge()

        Handler.bridge = bridge
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = httpd.server_address[1]
        # 白名單原本只列固定埠 8765；測試用隨機埠，故把該埠加進去。
        # 護欄的比對邏輯完全沒動，動的只是「哪個 Host 算本機」這份設定。
        _HOST_ALLOWLIST.update({"127.0.0.1:%d" % port, "localhost:%d" % port})
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        yield "http://127.0.0.1:%d" % port, bridge
        httpd.shutdown()
        httpd.server_close()
    finally:
        _HOST_ALLOWLIST.clear()
        _HOST_ALLOWLIST.update(saved_allowlist)
        service.RUN_STORE_PATH = saved_store
        service.probe_environment = saved_probe
        service.MapStateProbe = saved_mapstate
        composition_root.build_buffer_orchestrator = real_build
        for key, value in saved_env.items():
            if value is None:
                _os.environ.pop(key, None)
            else:
                _os.environ[key] = value


def _post(base, path, payload, *, header=True, host_header=None, bridge_header="1"):
    """送一個真的 POST；回傳 (status, body_dict)。

    host_header  讓案例可以假冒 Host（測 Host 白名單）；預設帶正確的本機 Host。
    bridge_header 自訂 X-ArcGIS-Bridge 的值（測「錯值」也要擋）。
    """
    port = int(base.rsplit(":", 1)[1])
    url = "%s%s" % (base, path)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Host", host_header or ("127.0.0.1:%d" % port))
    if header:
        req.add_header("X-ArcGIS-Bridge", bridge_header)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"raw": raw}


def _safe_args(workspace: str) -> dict:
    """一組不會被判定 danger 的 buffer 參數（輸出在工作區內、輸入圖層「存在」）。"""
    out = str(Path(workspace) / "out.shp")
    return {"input_layer": "roads.shp", "output_path": out,
            "distance": {"value": 100, "unit": "meter"}}


# ── G-A3：Host 白名單 + POST 自定義頭 ────────────────────────────────────────

class TestTransportGuards:
    def test_post_without_bridge_header_is_403(self, live_server):
        base, _bridge = live_server
        status, _body = _post(base, "/api/plan", {"arguments": _safe_args(".")},
                              header=False)
        assert status == 403

    def test_post_with_wrong_header_value_is_403(self, live_server):
        base, _bridge = live_server
        status, _ = _post(base, "/api/plan", {}, bridge_header="0")
        assert status == 403

    def test_post_with_foreign_host_is_403(self, live_server):
        base, _bridge = live_server
        status, _ = _post(base, "/api/plan", {}, host_header="evil.example.com")
        assert status == 403

    def test_oversized_body_is_413(self, live_server):
        base, _bridge = live_server
        # 2MB 遠超過 1MB 上限；護欄必須在讀 body 前就以 413 擋下
        req = urllib.request.Request(base + "/api/plan", data=b"x" * (2 * 1024 * 1024),
                                     method="POST")
        req.add_header("Host", base.split("//")[1])
        req.add_header("X-ArcGIS-Bridge", "1")
        rejected = False
        status = None
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                status = resp.status
        except urllib.error.HTTPError as exc:
            status = exc.code
            rejected = exc.code == 413
        except (ConnectionResetError, http.client.RemoteDisconnected):
            # 2026-10-23 實測：護欄（http_api.py:68-71）413 後不讀 body 直接關連線，
            # 客戶端 2MB 還沒送完就見到連線被重置（WinError 10054，負載下約 1/8
            # 機率，此前全綠只是競態沒輸）。連線被拒同樣證明「請求未被處理」，
            # 但絕不放行 200——下面 assert 把關。
            rejected = True
        assert rejected and status in (None, 413), \
            f"oversized body 必須被拒（413 或連線重置），實得 status={status}"


# ── G-A1／G-A2：兩段式 digest 閘 + danger typed confirmation ──────────────────

class TestTwoStepExecutionGuards:
    def test_plan_returns_digest(self, live_server):
        base, bridge = live_server
        status, body = _post(base, "/api/plan",
                             {"arguments": _safe_args(bridge.workspace)})
        assert status == 200
        assert body["digest"], "plan 必須回傳 digest（execute 的准入憑證）"
        # risk.py:_LEVEL_ORDER 定義四級：info < warn < danger（safe 是歷史別名，
        # 保留在容許集合裡以免未來加別名時誤判）。
        assert body["risk"]["level"] in {"safe", "info", "warn", "danger"}

    def test_execute_without_digest_is_400(self, live_server):
        base, bridge = live_server
        status, body = _post(base, "/api/execute", {
            "arguments": _safe_args(bridge.workspace),
            "approved_by": "qa-lead",
        })
        assert status == 400
        assert "digest" in body["error"]

    def test_execute_with_wrong_digest_is_400(self, live_server):
        base, bridge = live_server
        status, body = _post(base, "/api/execute", {
            "arguments": _safe_args(bridge.workspace),
            "preview_digest": "0" * 64,
            "approved_by": "qa-lead",
        })
        assert status == 400

    def test_execute_without_approver_is_400(self, live_server):
        base, bridge = live_server
        status, body = _post(base, "/api/plan",
                             {"arguments": _safe_args(bridge.workspace)})
        assert status == 200
        status, body = _post(base, "/api/execute", {
            "arguments": _safe_args(bridge.workspace),
            "preview_digest": body["digest"],
            "approved_by": "   ",
        })
        assert status == 400
        assert "approved_by" in body["error"]

    def _danger_args(self, workspace: str) -> dict:
        """輸出在工作區界外 → 服務端重算風險必為 danger。"""
        return {"input_layer": "roads.shp",
                "output_path": str(Path(workspace).parent / "outside.shp"),
                "distance": {"value": 100, "unit": "meter"}}

    def test_danger_execute_without_approve_text_is_400(self, live_server):
        base, bridge = live_server
        args = self._danger_args(bridge.workspace)
        status, plan = _post(base, "/api/plan", {"arguments": args})
        assert status == 200
        assert plan["risk"]["level"] == "danger", "輸出在界外必須被評為 danger"
        status, body = _post(base, "/api/execute", {
            "arguments": args, "preview_digest": plan["digest"],
            "approved_by": "qa-lead",
        })
        assert status == 400
        assert body["confirm_text"] == "確認執行"

    def test_danger_execute_with_wrong_approve_text_is_400(self, live_server):
        base, bridge = live_server
        args = self._danger_args(bridge.workspace)
        status, plan = _post(base, "/api/plan", {"arguments": args})
        assert status == 200
        status, _body = _post(base, "/api/execute", {
            "arguments": args, "preview_digest": plan["digest"],
            "approved_by": "qa-lead", "approve_text": "確認",
        })
        assert status == 400

    def test_danger_execute_with_correct_phrase_reaches_submit(self, live_server, monkeypatch):
        """帶對 typed confirmation 就必須真的走到 submit——否則前端會被假閘門擋死。

        用計數樁替換 orchestrator.submit，只驗證放行，不跑真的 ArcMap。
        """
        base, bridge = live_server
        args = self._danger_args(bridge.workspace)
        status, plan = _post(base, "/api/plan", {"arguments": args})
        assert status == 200

        calls = []
        monkeypatch.setattr(bridge._router.get("buffer"), "submit",
                            lambda *a, **k: calls.append(a) or {"run_id": "stub-run",
                                                               "plan": None})
        status, body = _post(base, "/api/execute", {
            "arguments": args, "preview_digest": plan["digest"],
            "approved_by": "qa-lead", "approve_text": "確認執行",
        })
        assert status == 200
        assert body["status"] == "accepted"
        assert calls, "核准通過後必須抵達 submit"
