# -*- coding: utf-8 -*-
"""LLM 代理選擇註冊表：把 LLM_AGENT 環境變數映射到對應的 LLMClient 實作。

新增 Agent 的流程：
  1. 在 LLMAgent enum 新增一個成員
  2. 在 _FACTORY 字典裡加上 (members, ClientClass)
  3. requirement_intake.py 與 MCPTools 完全不需要改動——它們只跟 LLMClient Protocol 互動
"""
from __future__ import annotations

import enum
import os

from arcgis_automation.llm_client import LLMClient
from arcgis_automation.llm_clients.gis_analyst_client import GISAnalystClient
from arcgis_automation.llm_clients.ollama_client import OllamaClient
from arcgis_automation.llm_clients.openai_compatible_client import OpenAICompatibleClient


class LLMAgent(enum.Enum):
    """可用 LLM 代理一覽。"""

    OPENAI_COMPATIBLE = "openai_compatible"
    GIS_ANALYST = "gis_analyst"
    OLLAMA = "ollama"


# 每個成員對應的客戶端類別；依序填入即可擴充
_FACTORY: dict[LLMAgent, type] = {
    LLMAgent.OPENAI_COMPATIBLE: OpenAICompatibleClient,
    LLMAgent.GIS_ANALYST: GISAnalystClient,
    LLMAgent.OLLAMA: OllamaClient,
}

# Local Only agent：端點是本機、金鑰無意義，composition_root 不強制 LLM_API_KEY。
LOCAL_ONLY_AGENTS = frozenset({LLMAgent.OLLAMA})


def resolve_llm_agent() -> LLMAgent:
    """讀取 LLM_AGENT 環境變數，回傳對應的 LLMAgent 枚舉值。

    未設定或空白 → 預設為 OPENAI_COMPATIBLE。
    設成 unrecognized 字串 → 拋出 ValueError，讓啟動階段明確報錯而不是默默 fallback。
    """
    raw = os.environ.get("LLM_AGENT", "").strip().lower()
    if not raw:
        return LLMAgent.OPENAI_COMPATIBLE

    try:
        return LLMAgent(raw)
    except ValueError:
        valid = ", ".join(member.value for member in LLMAgent)
        raise ValueError(
            f"環境變數 LLM_AGENT 的值不合法：{raw!r}\n"
            f"支援的值：{valid}"
        )


def build_llm_client(agent: LLMAgent | None = None, **kwargs: object) -> LLMClient:
    """依據 agent 枚舉值，实例化對應的 LLMClient 類別。

    kwargs 直接傳給建構子，因此 GISAnalystClient / OpenAICompatibleClient
    的 init signature 改變時，這裡不用同步修改。
    """
    target = agent if agent is not None else resolve_llm_agent()
    cls = _FACTORY[target]
    return cls(**kwargs)  # type: ignore[return-value]
