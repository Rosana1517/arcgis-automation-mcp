"""補上已知問題 #5：組裝根，把偵測結果接成一份現成可用的 MCPTools。"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation import composition_root
from arcgis_automation.buffer_orchestrator import BufferOrchestrator
from arcgis_automation.engine_router import DetectedEnvironment
from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_service import ToolExecutionService
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.requirement_intake import RequirementIntake
from arcgis_automation.worker_process import ArcGISWorkerProcess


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


def test_legacy_environment_wires_bridge_adapter_with_detected_python_exe(tmp_path, monkeypatch):
    # 2026-08-25 code review 抓到：這條測試原本沒清掉
    # ARCGIS_BRIDGE_TIMEOUT_SECONDS，如果剛好跑在設過這個變數的機器/CI 上，
    # 「沒設環境變數」這個前提就不成立，斷言會無端失敗。
    monkeypatch.delenv("ARCGIS_BRIDGE_TIMEOUT_SECONDS", raising=False)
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


def test_legacy_environment_with_valid_timeout_env_var_passes_timeout_seconds(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_BRIDGE_TIMEOUT_SECONDS", "180")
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

    BridgeCls.assert_called_once_with(
        python27_exe="C:\\Python27\\ArcGIS10.3\\python.exe", timeout_seconds=180
    )
    assert isinstance(tools, MCPTools)


@pytest.mark.parametrize("invalid_value", ["abc", "-5", "0"])
def test_legacy_environment_with_invalid_timeout_env_var_raises(tmp_path, monkeypatch, invalid_value):
    monkeypatch.setenv("ARCGIS_BRIDGE_TIMEOUT_SECONDS", invalid_value)
    fake_env = DetectedEnvironment(
        adapter_used=ADAPTER_ARCPY_LEGACY, python_exe="C:\\Python27\\ArcGIS10.3\\python.exe"
    )

    with pytest.raises(composition_root.BridgeTimeoutConfigError):
        composition_root.build_mcp_tools(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
        )


def test_legacy_environment_with_blank_timeout_env_var_uses_default(tmp_path, monkeypatch):
    """顯式設成空字串要跟「完全沒設」同一種效果（都用類別預設值），不是不合法值。"""
    monkeypatch.setenv("ARCGIS_BRIDGE_TIMEOUT_SECONDS", "")
    fake_env = DetectedEnvironment(
        adapter_used=ADAPTER_ARCPY_LEGACY, python_exe="C:\\Python27\\ArcGIS10.3\\python.exe"
    )
    fake_bridge_adapter = mock.Mock()

    with mock.patch(
        "arcgis_automation.composition_root.ArcMapLegacyBridgeAdapter",
        return_value=fake_bridge_adapter,
    ) as BridgeCls:
        composition_root.build_mcp_tools(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
        )

    BridgeCls.assert_called_once_with(python27_exe="C:\\Python27\\ArcGIS10.3\\python.exe")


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
    monkeypatch.delenv("GIS_ANALYST_MODE", raising=False)
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")

    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        intake = composition_root.build_requirement_intake(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
        )

    assert isinstance(intake, RequirementIntake)
    assert intake._detect_adapter() == ADAPTER_ARCPY_PRO


def test_build_requirement_intake_wires_gis_analyst_client_when_agent_set(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://apihub.agnes-ai.com/v1")
    monkeypatch.setenv("LLM_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_MODEL", "agnes-2.0-flash")
    monkeypatch.setenv("LLM_AGENT", "gis_analyst")
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")

    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        intake = composition_root.build_requirement_intake(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
        )

    assert isinstance(intake, RequirementIntake)
    from arcgis_automation.llm_clients.gis_analyst_client import GISAnalystClient
    assert isinstance(intake._llm, GISAnalystClient)


def test_build_requirement_intake_uses_openai_compatible_when_agent_explicitly_set(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://apihub.agnes-ai.com/v1")
    monkeypatch.setenv("LLM_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_MODEL", "agnes-2.0-flash")
    monkeypatch.setenv("LLM_AGENT", "openai_compatible")
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")

    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        intake = composition_root.build_requirement_intake(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
        )

    from arcgis_automation.llm_clients.openai_compatible_client import OpenAICompatibleClient
    assert isinstance(intake._llm, OpenAICompatibleClient)


def test_build_requirement_intake_raises_on_invalid_llm_agent(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://apihub.agnes-ai.com/v1")
    monkeypatch.setenv("LLM_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_MODEL", "agnes-2.0-flash")
    monkeypatch.setenv("LLM_AGENT", "unknown_persona")
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")

    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        with pytest.raises(ValueError):
            composition_root.build_requirement_intake(
                store=JobsStore(tmp_path / "jobs.db"),
                preview_dir=tmp_path / "previews",
                detect_environment=lambda: fake_env,
            )


def test_build_requirement_intake_ollama_does_not_require_api_key(tmp_path, monkeypatch):
    """§67 Local Only：Ollama agent 跑在本機，缺 LLM_API_KEY / LLM_BASE_URL 仍能建。"""
    monkeypatch.setenv("LLM_AGENT", "ollama")
    monkeypatch.setenv("LLM_MODEL", "llama3")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")

    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        intake = composition_root.build_requirement_intake(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
        )

    from arcgis_automation.llm_clients.ollama_client import OllamaClient
    assert isinstance(intake._llm, OllamaClient)


def test_build_requirement_intake_still_requires_model_for_ollama(tmp_path, monkeypatch):
    """放寬金鑰不等於放寬一切：LLM_MODEL 缺了仍要明確報錯。"""
    monkeypatch.setenv("LLM_AGENT", "ollama")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")
    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        with pytest.raises(composition_root.LLMConfigMissingError):
            composition_root.build_requirement_intake(
                store=JobsStore(tmp_path / "jobs.db"),
                preview_dir=tmp_path / "previews",
                detect_environment=lambda: fake_env,
            )


# ── v2.5 契約層切片入口（D-015 / KF-012）─────────────────────────────────


def test_build_buffer_orchestrator_wires_v25_slice(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCGIS_RUN_STORE", raising=False)
    monkeypatch.delenv("ARCGIS_BRIDGE_TIMEOUT_SECONDS", raising=False)
    fake_env = DetectedEnvironment(
        adapter_used=ADAPTER_ARCPY_LEGACY, python_exe="C:\\Python27\\ArcGIS10.3\\python.exe"
    )
    store_path = tmp_path / "nested" / "runs.db"

    orchestrator = composition_root.build_buffer_orchestrator(
        detect_environment=lambda: fake_env, run_store_path=store_path
    )

    assert isinstance(orchestrator, BufferOrchestrator)
    assert isinstance(orchestrator._runtime, ExecutionRuntime)
    assert isinstance(orchestrator._service, ToolExecutionService)
    assert orchestrator._profile.backend == "arcmap"  # adapter id → 產品 backend 翻譯
    assert orchestrator._profile.status == "ready"
    assert orchestrator._profile.arcpy_available is True
    assert orchestrator._profile.python_executable == "C:\\Python27\\ArcGIS10.3\\python.exe"
    worker = orchestrator._runtime._worker  # noqa: SLF001 - 組裝結果斷言需看到零件
    assert isinstance(worker, ArcGISWorkerProcess)
    assert worker._python_exe == "C:\\Python27\\ArcGIS10.3\\python.exe"  # noqa: SLF001
    assert str(worker._worker_script).endswith("arcmap_buffer_worker.py")  # noqa: SLF001
    assert worker._timeout == 60  # noqa: SLF001 - 未設橋接逾時時的預設
    assert orchestrator._run_store._path == store_path  # noqa: SLF001 - 注入值落地
    assert store_path.parent.is_dir()  # parent 不存在會先建好


def test_build_buffer_orchestrator_reads_run_store_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_RUN_STORE", str(tmp_path / "env-store" / "runs.db"))
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")

    orchestrator = composition_root.build_buffer_orchestrator(detect_environment=lambda: fake_env)

    assert orchestrator._run_store._path == tmp_path / "env-store" / "runs.db"  # noqa: SLF001


def test_build_buffer_orchestrator_default_detect_environment():
    import inspect

    from arcgis_automation import engine_router

    sig = inspect.signature(composition_root.build_buffer_orchestrator)
    assert sig.parameters["detect_environment"].default is engine_router.detect_environment
