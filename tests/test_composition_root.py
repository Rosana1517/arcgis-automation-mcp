"""補上已知問題 #5：組裝根，把偵測結果接成一份現成可用的 MCPTools。"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation import composition_root
from arcgis_automation.engine_router import DetectedEnvironment
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.requirement_intake import RequirementIntake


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


def test_build_requirement_intake_raises_when_llm_env_vars_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")

    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        with pytest.raises(composition_root.LLMConfigMissingError):
            composition_root.build_requirement_intake(
                store=JobsStore(tmp_path / "jobs.db"),
                preview_dir=tmp_path / "previews",
                detect_environment=lambda: fake_env,
            )


def test_build_requirement_intake_wires_openai_compatible_client(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://apihub.agnes-ai.com/v1")
    monkeypatch.setenv("LLM_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_MODEL", "agnes-2.0-flash")
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")

    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        intake = composition_root.build_requirement_intake(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
        )

    assert isinstance(intake, RequirementIntake)
    assert intake._detect_adapter() == ADAPTER_ARCPY_PRO
