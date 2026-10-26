"""冪等方法逾時退避重試（補 GP 授權握手瞬態卡死的持久緩解）。

設計要點（見 arcpy_legacy_bridge_adapter._call）：
- product_info / read_state 是只讀 / 冪等，遇逾時可安全退避重試；
  ArcGIS 授權守護進程（ARCGIS.exe）壞窗口通常很短，重試往往能在恢復時成功。
- propose_change / confirm_commit 是非冪等 GP 操作，嚴格不重試（避免重複套用）。

用 mock 掉 subprocess.run 測重試邏輯本身；真機端到端驗證另跑（見 deliverable）。
"""
from __future__ import annotations

import json
import subprocess
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import (
    ArcMapLegacyBridgeAdapter,
    BridgeTimeoutError,
)


def _ok(payload: dict) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(
        args=["fake"], returncode=0,
        stdout=json.dumps({"ok": True, "result": payload}).encode("utf-8"), stderr=b"")


def _timeout() -> subprocess.TimeoutExpired:
    return subprocess.TimeoutExpired(cmd="fake", timeout=60)


@pytest.fixture
def no_backoff(monkeypatch):
    """退避設 0，測試不等候。"""
    monkeypatch.setenv("ARCGIS_BRIDGE_RETRY_BACKOFF_SECONDS", "0")


def test_product_info_retries_once_on_timeout_then_succeeds(no_backoff):
    """冪等探針：首次逾時、第二次成功 → 回傳結果，且確實重試了。"""
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        side_effect=[_timeout(), _ok({"product_info": "ArcInfo"})],
    ) as run:
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        result = adapter.product_info()
    assert result == "ArcInfo"
    assert run.call_count == 2


def test_read_state_retries_once_on_timeout_then_succeeds(no_backoff):
    ok_response = {"layers": ["roads"]}
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        side_effect=[_timeout(), _ok(ok_response)],
    ) as run:
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        result = adapter.read_state("C:\\proj\\a.mxd")
    assert result == ok_response
    assert run.call_count == 2


def test_propose_change_does_not_retry_on_timeout(no_backoff):
    """非冪等操作：首次逾時即拋出，不重試（避免重複套用）。"""
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        side_effect=_timeout(),
    ) as run:
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(BridgeTimeoutError):
            adapter.propose_change("C:\\proj\\a.mxd", {"action": "add_layer"}, "C:\\tmp\\p.png")
    assert run.call_count == 1


def test_confirm_commit_does_not_retry_on_timeout(no_backoff):
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        side_effect=_timeout(),
    ) as run:
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(BridgeTimeoutError):
            adapter.confirm_commit("C:\\proj\\a.mxd", {"action": "add_layer"})
    assert run.call_count == 1


def test_zero_retries_env_disables_retry_for_idempotent_call(no_backoff, monkeypatch):
    """ARCGIS_BRIDGE_MAX_RETRIES=0 時，即便冪等方法也不重試。"""
    monkeypatch.setenv("ARCGIS_BRIDGE_MAX_RETRIES", "0")
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        side_effect=_timeout(),
    ) as run:
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(BridgeTimeoutError):
            adapter.read_state("C:\\proj\\a.mxd")
    assert run.call_count == 1


def test_max_retries_env_is_respected(no_backoff, monkeypatch):
    """ARCGIS_BRIDGE_MAX_RETRIES=2 → 冪等方法最多嘗試 3 次（1+2）。"""
    monkeypatch.setenv("ARCGIS_BRIDGE_MAX_RETRIES", "2")
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        side_effect=_timeout(),
    ) as run:
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(BridgeTimeoutError):
            adapter.product_info()
    assert run.call_count == 3
