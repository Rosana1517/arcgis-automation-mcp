# -*- coding: utf-8 -*-
"""SPEC v2.5 §67 Ollama provider + Local Only zero-outbound 測試。

核心驗收：`test_rejects_non_local_endpoint`——把 Ollama 指到非迴環位址必須**拒絕**。
拿掉建構子的 is_local_endpoint 檢查它立刻轉紅。這是「zero outbound」的機械化保證：
Ollama 走 LOCAL_ONLY 政策（不脫敏），若端點不在本機，等於把專案脈絡明文外送。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation import composition_root
from arcgis_automation.engine_router import DetectedEnvironment
from arcgis_automation.jobs_store import ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.llm_clients.agent_registry import (
    LOCAL_ONLY_AGENTS,
    LLMAgent,
    build_llm_client,
    resolve_llm_agent,
)
from arcgis_automation.llm_clients.ollama_client import (
    DEFAULT_BASE_URL,
    OllamaClient,
    OllamaNotLocalError,
    ollama_profile,
)
from arcgis_automation.provider_profile import Capability


@pytest.mark.parametrize("bad_url", [
    "https://api.example.com/v1",
    "http://10.0.0.5:11434/v1",
    "http://ollama.internal.corp/v1",
])
def test_rejects_non_local_endpoint(bad_url):
    with pytest.raises(OllamaNotLocalError):
        OllamaClient(base_url=bad_url, model="llama3")


@pytest.mark.parametrize("ok_url", [
    "http://localhost:11434/v1",
    "http://127.0.0.1:11434/v1",
    "http://[::1]:11434/v1",
])
def test_accepts_loopback_variants(ok_url):
    client = OllamaClient(base_url=ok_url, model="llama3")
    assert client._base_url == ok_url.rstrip("/")


def test_default_base_url_is_local():
    """不給 base_url 時用內建本機預設，仍能建構（Local Only agent 不必填 URL）。"""
    client = OllamaClient(model="llama3")
    assert client._base_url == DEFAULT_BASE_URL


def test_uses_local_only_policy_no_redaction():
    """迴環端點 → LOCAL_ONLY 政策 → 不脫敏路徑（資料沒離開本機）。"""
    client = OllamaClient(model="llama3")
    assert client._policy.redact_paths is False


def test_is_a_valid_llm_client():
    """繼承 OpenAICompatibleClient，LLMClient Protocol 四方法都在。

    LLMClient 不是 @runtime_checkable，isinstance 用不了，故以方法存在性驗證結構相符。
    """
    client = OllamaClient(model="llama3")
    for name in ("analyze_requirement", "translate_revision", "plan_operations", "chat_json"):
        assert callable(getattr(client, name))


def test_registered_in_agent_registry():
    assert resolve_llm_agent.__module__  # sanity
    assert LLMAgent.OLLAMA in LOCAL_ONLY_AGENTS
    client = build_llm_client(LLMAgent.OLLAMA, base_url="", api_key="", model="llama3")
    assert isinstance(client, OllamaClient)


def test_resolve_agent_from_env(monkeypatch):
    monkeypatch.setenv("LLM_AGENT", "ollama")
    assert resolve_llm_agent() is LLMAgent.OLLAMA


def test_profile_is_local_only_with_unknown_capabilities():
    """§40：local_only 由端點推得為真；能力未實跑驗證前一律 UNKNOWN、未 verified。"""
    profile = ollama_profile("llama3")
    assert profile.provider == "ollama"
    assert profile.local_only is True
    assert profile.tool_calling is Capability.UNKNOWN
    assert not profile.is_verified()


# ── composition_root 接線：Local Only agent 的 env 需求放寬 ───────────────────

def _build_intake(tmp_path):
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")
    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        return composition_root.build_requirement_intake(
            store=JobsStore(tmp_path / "jobs.db"), preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env)


def test_composition_ollama_does_not_require_api_key(tmp_path, monkeypatch):
    """§67 Local Only：Ollama 跑本機，缺 LLM_API_KEY / LLM_BASE_URL 仍能建。"""
    monkeypatch.setenv("LLM_AGENT", "ollama")
    monkeypatch.setenv("LLM_MODEL", "llama3")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    assert isinstance(_build_intake(tmp_path)._llm, OllamaClient)


def test_composition_ollama_still_requires_model(tmp_path, monkeypatch):
    """放寬金鑰不等於放寬一切：LLM_MODEL 缺了仍要明確報錯。"""
    monkeypatch.setenv("LLM_AGENT", "ollama")
    for name in ("LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(composition_root.LLMConfigMissingError):
        _build_intake(tmp_path)
