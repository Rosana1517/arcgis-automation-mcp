# -*- coding: utf-8 -*-
"""generate_mcp_config 的安全測試（商業化 A2：產出不含憑證）。

核心斷言：不管呼叫端帶什麼進來，產出的 MCP 設定 env 裡都不會出現
API Key／Token／Secret 之類的值。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from generate_mcp_config import (  # noqa: E402
    build_config,
    is_sensitive_key,
    read_dotenv_sensitive_keys,
    safe_env,
)


def test_generated_env_contains_only_safe_flag(tmp_path):
    config = build_config(tmp_path)
    env = config["mcpServers"]["arcmap"]["env"]
    assert env == {"ARCMAP_ALLOW_RAW_ARCPY": "0"}


def test_extra_env_cannot_smuggle_api_key(tmp_path):
    """把 .env 之類整包傳進來，金鑰類鍵也必須被擋掉。"""
    config = build_config(tmp_path, extra_env={
        "LLM_API_KEY": "sk-leak-me",
        "LLM_BASE_URL": "https://example.invalid/v1",
        "ARCGIS_API_TOKEN": "tok-123",
        "SOME_SECRET": "xxx",
        "MY_PASSWORD": "hunter2",
    })
    env = config["mcpServers"]["arcmap"]["env"]
    assert "LLM_API_KEY" not in env
    assert "ARCGIS_API_TOKEN" not in env
    assert "sk-leak-me" not in json.dumps(config)
    # 非白名單的設定（即使不敏感）也不該被帶進 MCP 設定
    assert "LLM_BASE_URL" not in env


def test_allowlisted_flag_survives(tmp_path):
    config = build_config(tmp_path, extra_env={"ARCMAP_ALLOW_RAW_ARCPY": "1"})
    assert config["mcpServers"]["arcmap"]["env"]["ARCMAP_ALLOW_RAW_ARCPY"] == "1"


def test_no_extra_env_is_unchanged(tmp_path):
    assert safe_env(None) == {"ARCMAP_ALLOW_RAW_ARCPY": "0"}


@pytest.mark.parametrize("name", [
    "LLM_API_KEY", "API_KEY", "ARCGIS_API_TOKEN", "LICENSE_SECRET", "PASSWORD",
    "MY_CREDENTIAL", "AUTH_HEADER", "X-Secret",
])
def test_sensitive_key_detection_positive(name):
    assert is_sensitive_key(name) is True


@pytest.mark.parametrize("name", [
    "ARCMAP_ALLOW_RAW_ARCPY", "ARCGIS_WORKSPACE_ROOT", "LLM_BASE_URL", "ARCGIS_TEST_MODE",
])
def test_sensitive_key_detection_negative(name):
    assert is_sensitive_key(name) is False


def test_read_dotenv_lists_only_key_names(tmp_path):
    """回傳的是「鍵名」而非值——避免這個函式本身變成洩漏管道。"""
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        '# comment\n'
        'LLM_BASE_URL=https://example.invalid/v1\n'
        'LLM_API_KEY=sk-super-secret-value\n'
        'ARCGIS_TEST_MODE=1\n',
        encoding="utf-8")
    keys = read_dotenv_sensitive_keys(dotenv)
    assert keys == ["LLM_API_KEY"]
    assert "sk-super-secret-value" not in json.dumps(keys)


def test_read_dotenv_missing_file_returns_empty(tmp_path):
    assert read_dotenv_sensitive_keys(tmp_path / "nope.env") == []
