# -*- coding: utf-8 -*-
"""agent_registry.py 單元測試：驗證 Enum 解析、工廠實例化、與無效值報錯。"""
from __future__ import annotations

import pytest
from unittest import mock

from arcgis_automation.llm_clients.agent_registry import LLMAgent, build_llm_client, resolve_llm_agent
from arcgis_automation.llm_clients.gis_analyst_client import GISAnalystClient
from arcgis_automation.llm_clients.openai_compatible_client import OpenAICompatibleClient


class TestResolveLLMAgent:
    def test_empty_value_defaults_to_openai_compatible(self, monkeypatch):
        monkeypatch.delenv("LLM_AGENT", raising=False)
        assert resolve_llm_agent() is LLMAgent.OPENAI_COMPATIBLE

    def test_blank_value_defaults_to_openai_compatible(self, monkeypatch):
        monkeypatch.setenv("LLM_AGENT", "   ")
        assert resolve_llm_agent() is LLMAgent.OPENAI_COMPATIBLE

    def test_unset_value_defaults_to_openai_compatible(self, monkeypatch):
        monkeypatch.delenv("LLM_AGENT", raising=False)
        assert resolve_llm_agent() is LLMAgent.OPENAI_COMPATIBLE

    @pytest.mark.parametrize("value,expected", [
        ("openai_compatible", LLMAgent.OPENAI_COMPATIBLE),
        ("GIS_ANALYST", LLMAgent.GIS_ANALYST),
        ("gIs_AnAlYsT", LLMAgent.GIS_ANALYST),
        ("openai_compatible", LLMAgent.OPENAI_COMPATIBLE),
    ])
    def test_case_insensitive_parsing(self, monkeypatch, value, expected):
        monkeypatch.setenv("LLM_AGENT", value)
        assert resolve_llm_agent() is expected

    def test_unrecognized_value_raises_value_error(self, monkeypatch):
        monkeypatch.setenv("LLM_AGENT", "some_weird_agent")
        with pytest.raises(ValueError, match="支援的值："):
            resolve_llm_agent()


class TestBuildLLMClient:
    def test_default_agent_builds_openai_compatible_client(self, monkeypatch):
        monkeypatch.delenv("LLM_AGENT", raising=False)
        client = build_llm_client(base_url="https://test/v1", api_key="k", model="m")
        assert isinstance(client, OpenAICompatibleClient)

    def test_explicit_openai_compatible_agent(self, monkeypatch):
        monkeypatch.setenv("LLM_AGENT", "openai_compatible")
        client = build_llm_client(base_url="https://test/v1", api_key="k", model="m")
        assert isinstance(client, OpenAICompatibleClient)

    def test_gis_analyst_agent(self, monkeypatch):
        monkeypatch.setenv("LLM_AGENT", "gis_analyst")
        client = build_llm_client(base_url="https://test/v1", api_key="k", model="m")
        assert isinstance(client, GISAnalystClient)

    def test_passes_kwargs_through_to_constructor(self):
        """確認 kwargs 會原樣傳給類別建構子，不硬編 timeout 等參數。"""
        with mock.patch.object(OpenAICompatibleClient, "__init__", return_value=None) as mock_init:
            mock_init.return_value = None
            build_llm_client(agent=LLMAgent.OPENAI_COMPATIBLE, base_url="u", api_key="k", model="m", timeout=120.0)
            mock_init.assert_called_once_with(base_url="u", api_key="k", model="m", timeout=120.0)
