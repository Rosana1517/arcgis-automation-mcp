"""補上已知問題 #5：組裝根，把偵測結果接成一份現成可用的 MCPTools。"""
from __future__ import annotations

from unittest import mock

from arcgis_automation import composition_root
from arcgis_automation.engine_router import DetectedEnvironment
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.mcp_tools import MCPTools


def test_pro_environment_wires_arcpy_pro_adapter(tmp_path):
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")
    fake_pro_adapter = mock.Mock()

    with mock.patch(
        "arcgis_automation.composition_root.ArcPyProAdapter", return_value=fake_pro_adapter
    ) as ArcPyProAdapterCls:
        tools = composition_root.build_mcp_tools(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
        )

    ArcPyProAdapterCls.assert_called_once_with()
    assert isinstance(tools, MCPTools)
    assert tools._adapters[ADAPTER_ARCPY_PRO] is fake_pro_adapter
    assert ADAPTER_ARCPY_LEGACY not in tools._adapters


def test_legacy_environment_wires_bridge_adapter_with_detected_python_exe(tmp_path):
    fake_env = DetectedEnvironment(
        adapter_used=ADAPTER_ARCPY_LEGACY, python_exe="C:\\Python27\\ArcGIS10.3\\python.exe"
    )
    fake_bridge_adapter = mock.Mock()

    with mock.patch(
        "arcgis_automation.composition_root.ArcMapLegacyBridgeAdapter",
        return_value=fake_bridge_adapter,
    ) as BridgeCls:
        tools = composition_root.build_mcp_tools(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
        )

    BridgeCls.assert_called_once_with(python27_exe="C:\\Python27\\ArcGIS10.3\\python.exe")
    assert isinstance(tools, MCPTools)
    assert tools._adapters[ADAPTER_ARCPY_LEGACY] is fake_bridge_adapter
    assert ADAPTER_ARCPY_PRO not in tools._adapters


def test_uses_default_store_and_preview_dir_when_not_provided():
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")

    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        tools = composition_root.build_mcp_tools(detect_environment=lambda: fake_env)

    assert isinstance(tools, MCPTools)


def test_default_detect_environment_is_engine_router_detect_environment():
    """不傳 detect_environment 時，要用真正的 engine_router.detect_environment，
    不是硬編碼死一種環境——這是 v1 一路以來的自動偵測原則。"""
    import inspect

    sig = inspect.signature(composition_root.build_mcp_tools)
    default = sig.parameters["detect_environment"].default

    from arcgis_automation import engine_router

    assert default is engine_router.detect_environment
