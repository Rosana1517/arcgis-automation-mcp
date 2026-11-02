# -*- coding: utf-8 -*-
"""測試全域夾具（pytest 會自動載入，不需要在各測試檔案匯入）。"""
from __future__ import annotations

import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

# 橋接層（gui-redesign/bridge）不是套件，測試要自己把它放進 sys.path。
BRIDGE_DIR = Path(__file__).resolve().parents[1] / "gui-redesign" / "bridge"
for _path in (BRIDGE_DIR, BRIDGE_DIR.parent.parent / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

# 護欄測試用的固定環境快照（不碰真機 ArcPy 探測）。
BRIDGE_STATIC_ENV = {
    "status": "ready", "arcpy_version": "10.4.1", "product": "ArcInfo",
    "python_executable": "C://Python27//ArcGIS10.4//python.exe",
}


@pytest.fixture(autouse=True)
def _blank_mxd_seed(tmp_path_factory, monkeypatch):
    """讓 ensure_legacy_mxd_path() 在測試中有種子檔案可用。

    2026-09-03 起 ensure_legacy_mxd_path 不再呼叫 arcpy.mapping.MapDocument("NEW")
    （真機上不合法，見 arcpy_adapter_utils.py 的 MissingSeedProjectError 說明），
    改成真的用 shutil.copy2 複製一份種子 .mxd。這是真實檔案系統操作，不像
    mock 掉的 arcpy 呼叫那樣可以憑空成功——大量測試用的 project_path
    （例如 "C:\\proj\\a.mxd"）本來就不存在，需要一份真的種子檔案可複製，
    否則會直接撞上 MissingSeedProjectError。

    這裡不需要一份「真的」.mxd（內容不重要，測試裡 arcpy 都是 mock，不會真的
    解析檔案內容），只要 shutil.copy2 找得到來源檔案即可。autouse=True 讓
    所有測試都自動套用，不必逐一在測試檔案裡處理。
    """
    seed_dir = tmp_path_factory.mktemp("blank_mxd_seed")
    seed_path = seed_dir / "blank_seed.mxd"
    seed_path.write_bytes(b"")
    monkeypatch.setenv("ARCGIS_BLANK_MXD_SEED", str(seed_path))


@pytest.fixture(autouse=True, scope="session")
def _workspace_root_env(tmp_path_factory):
    """KF-015/SA-01：為整個 session 設定工作區路徑邊界政策根。

    ARCGIS_WORKSPACE_ROOT 未設定時預設拒絕（fail closed），沒有這個 fixture
    整個 suite 會被預設拒絕全擋。pytest 的 tmp_path 一律位於 basetemp 之下，
    因此所有以 tmp_path 為基礎的測試路徑都在政策根內。
    """
    os.environ["ARCGIS_WORKSPACE_ROOT"] = str(tmp_path_factory.getbasetemp())
    yield
    os.environ.pop("ARCGIS_WORKSPACE_ROOT", None)


@pytest.fixture(autouse=True, scope="session")
def _lock_dir_env(tmp_path_factory):
    """SPEC v2.5 §24：把 per-project 鎖檔指到本次 session 的暫存目錄。

    不設定的話 workspace_lock 會寫進真實的 `%LOCALAPPDATA%\\ArcGISAutomation\\
    locks`——測試之間（甚至測試與使用者本機的 GUI）會互相污染：殘留的鎖檔讓
    下一個測試莫名其妙拿到 WorkspaceBusyError，或反過來被真實行程的鎖影響。
    """
    os.environ["ARCGIS_LOCK_DIR"] = str(tmp_path_factory.mktemp("workspace_locks"))
    yield
    os.environ.pop("ARCGIS_LOCK_DIR", None)


@pytest.fixture(scope="module")
def live_server(tmp_path_factory):
    """起一台真的橋接服務，回傳 `(base_url, bridge)`；全模組共用一台。

    原本放在 `tests/test_bridge_http_guards.py`，但護欄測試與格式健壯性測試
    都要用，而測試檔受單檔 300 行上限約束（ARCH.md 第 11 節），故上移到
    conftest。

    不用 monkeypatch（function 作用域，module 級夾具取不到）——所有改動都手動
    存取並在 teardown 歸還。
    """
    import http_api
    import service
    from arcgis_automation import composition_root
    from arcgis_automation.engine_router import DetectedEnvironment
    from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY

    real_build = composition_root.build_buffer_orchestrator
    run_store = tmp_path_factory.mktemp("bridge-http-guards") / "runs.db"
    saved_store = service.RUN_STORE_PATH
    saved_probe = service.probe_environment
    saved_mapstate = service.MapStateProbe
    saved_allowlist = set(http_api._HOST_ALLOWLIST)
    saved_env = {k: os.environ.get(k)
                 for k in ("ARCGIS_RUN_STORE", "ARCGIS_WORKSPACE_ROOT")}
    httpd = None
    try:
        service.RUN_STORE_PATH = Path(run_store)
        service.probe_environment = lambda profile: dict(BRIDGE_STATIC_ENV)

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

        http_api.Handler.bridge = bridge
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), http_api.Handler)
        port = httpd.server_address[1]
        # 白名單原本只列固定埠 8765；測試用隨機埠，故把該埠加進去。
        # 護欄的比對邏輯完全沒動，動的只是「哪個 Host 算本機」這份設定。
        http_api._HOST_ALLOWLIST.update({"127.0.0.1:%d" % port, "localhost:%d" % port})
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        yield "http://127.0.0.1:%d" % port, bridge
        httpd.shutdown()
        httpd.server_close()
    finally:
        http_api._HOST_ALLOWLIST.clear()
        http_api._HOST_ALLOWLIST.update(saved_allowlist)
        service.RUN_STORE_PATH = saved_store
        service.probe_environment = saved_probe
        service.MapStateProbe = saved_mapstate
        composition_root.build_buffer_orchestrator = real_build
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
