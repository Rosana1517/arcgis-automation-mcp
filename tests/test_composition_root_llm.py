"""組裝根的 LLM / RequirementIntake 佈線測試。

原本與 test_composition_root.py 同檔，2026-11-03 因該檔觸及 300 行硬牆而拆出；
本檔只收 build_requirement_intake 這條佈線路徑的案例（含 §67 Ollama Local Only），
行為與斷言未更動，僅搬移。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation import composition_root
from arcgis_automation.engine_router import DetectedEnvironment
from arcgis_automation.jobs_store import ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.requirement_intake import RequirementIntake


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
