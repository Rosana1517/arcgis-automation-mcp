# -*- coding: utf-8 -*-
"""gp_health_check 模組的單元測試。

用 mock 掉 ArcMapLegacyBridgeAdapter 模擬三種分支：
1. 正常的 product_info 回傳 → probe_gp_health 無exceptions
2. BridgeTimeoutError（授權未啟用的典型表現）→ 轉成 GPHealthCheckError
3. 回傳了無意義字串 → 轉成 GPHealthCheckError
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import BridgeTimeoutError
from arcgis_automation.gp_health_check import GPHealthCheckError, probe_gp_health


def _make_adapter_side_effect(return_value=None, raise_exc=None):
    """回傳一個 mock，呼叫 .product_info() 時行為由 return_value / raise_exc 決定。"""
    adapter = mock.Mock()
    if raise_exc is not None:
        adapter.product_info.side_effect = raise_exc
    elif return_value is not None:
        adapter.product_info.return_value = return_value
    return adapter


def test_probe_passes_when_product_info_returns_expected_string():
    """product_info 回傳含 'ArcMap' 的字串 → 健康檢查通過（不拋異常）。"""
    fake_adapter = _make_adapter_side_effect(return_value="ArcMap 10.3")
    with mock.patch(
        "arcgis_automation.gp_health_check.ArcMapLegacyBridgeAdapter",
        return_value=fake_adapter,
    ):
        probe_gp_health("C:\\fake\\python27\\python.exe")


def test_probe_passes_when_product_info_returns_arcinfo():
    """product_info 回傳含 'ArcInfo' 的字串同樣算通過。"""
    fake_adapter = _make_adapter_side_effect(return_value="ArcInfo Desktop 10.3")
    with mock.patch(
        "arcgis_automation.gp_health_check.ArcMapLegacyBridgeAdapter",
        return_value=fake_adapter,
    ):
        probe_gp_health("C:\\fake\\python27\\python.exe")


def test_probe_raises_when_subprocess_times_out():
    """bridge 逾時（授權卡死）→ 包成 GPHealthCheckError，訊息要提到 15 秒。"""
    fake_adapter = _make_adapter_side_effect(raise_exc=BridgeTimeoutError("timeout"))
    with mock.patch(
        "arcgis_automation.gp_health_check.ArcMapLegacyBridgeAdapter",
        return_value=fake_adapter,
    ):
        with pytest.raises(GPHealthCheckError) as exc_info:
            probe_gp_health("C:\\fake\\python27\\python.exe")

    assert "15 秒內超時" in str(exc_info.value)
    assert exc_info.value.__cause__ is fake_adapter.product_info.side_effect


def test_probe_raises_when_product_info_returns_nonsense():
    """product_info 回傳跟 ArcMap/ArcInfo 無關的字串 → GPHealthCheckError。"""
    fake_adapter = _make_adapter_side_effect(return_value="something-random")
    with mock.patch(
        "arcgis_automation.gp_health_check.ArcMapLegacyBridgeAdapter",
        return_value=fake_adapter,
    ):
        with pytest.raises(GPHealthCheckError) as exc_info:
            probe_gp_health("C:\\fake\\python27\\python.exe")

    assert "無意義的結果" in str(exc_info.value)
    assert "something-random" in str(exc_info.value)


def test_probe_raises_when_product_info_returns_empty_string():
    """product_info 回傳空字串 → GPHealthCheckError。"""
    fake_adapter = _make_adapter_side_effect(return_value="")
    with mock.patch(
        "arcgis_automation.gp_health_check.ArcMapLegacyBridgeAdapter",
        return_value=fake_adapter,
    ):
        with pytest.raises(GPHealthCheckError) as exc_info:
            probe_gp_health("C:\\fake\\python27\\python.exe")

    assert "無意義的結果" in str(exc_info.value)


def test_uses_environment_variable_timeout_when_set(monkeypatch):
    """ARCGIS_BRIDGE_TIMEOUT_SECONDS 設值時，probe 用該值建 adapter（不是預設 15）。"""
    monkeypatch.setenv("ARCGIS_BRIDGE_TIMEOUT_SECONDS", "42")
    fake_adapter = _make_adapter_side_effect(return_value="ArcMap 10.3")
    with mock.patch(
        "arcgis_automation.gp_health_check.ArcMapLegacyBridgeAdapter",
        return_value=fake_adapter,
    ) as adapter_cls:
        probe_gp_health("C:\\fake\\python27\\python.exe")

    adapter_cls.assert_called_once_with(
        python27_exe="C:\\fake\\python27\\python.exe", timeout_seconds=42
    )


def test_falls_back_to_15_when_env_var_unset():
    """沒設 ARCGIS_BRIDGE_TIMEOUT_SECONDS 時，用預設 15 秒。"""
    fake_adapter = _make_adapter_side_effect(return_value="ArcMap 10.3")
    with mock.patch(
        "arcgis_automation.gp_health_check.ArcMapLegacyBridgeAdapter",
        return_value=fake_adapter,
    ) as adapter_cls:
        probe_gp_health("C:\\fake\\python27\\python.exe")

    adapter_cls.assert_called_once_with(
        python27_exe="C:\\fake\\python27\\python.exe", timeout_seconds=15
    )
