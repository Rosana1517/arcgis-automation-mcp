# -*- coding: utf-8 -*-
"""Ollama 本機 LLM 的 LLMClient 實作（SPEC v2.5 §67 Phase 2 Gate「Ollama provider」
＋「Local Only zero outbound」）。

Ollama 走 OpenAI 相容的 `/v1/chat/completions`，所以傳輸、JSON 解析、§39 脫敏政策
全部沿用 `OpenAICompatibleClient`——不複製一份。這支只加**一件**本質不同的事：

**強制 Local Only（zero-outbound）**。Ollama 之所以被選為 Local Only provider，
前提就是「資料不離開這台機器」。若 base_url 指向非迴環位址，那個前提當場破掉，
卻又因為走 LOCAL_ONLY 政策而**不脫敏**——等於把整份專案脈絡明文送到外部端點。
所以這裡在建構時就擋：非迴環一律 `OllamaNotLocalError`，不給一個看起來能跑、
實際在外洩的 client。這就是「zero outbound」的機械化保證（判定沿用 §39 的
`is_local_endpoint`，單一真相）。

API key：Ollama 預設忽略，但底層會送 Authorization header；給一個本機占位字串即可
（反正不離開本機）。能力（tool calling / structured output…）一律由 §40 的
`ProviderProfileStore` 以實跑驗證後才登記，這裡不預先宣稱——`ollama_profile()`
回傳的 profile 除了 `local_only=True`（可由端點推得）外一律 UNKNOWN。
"""
from __future__ import annotations

import os

from arcgis_automation.cloud_context_policy import CloudContextPolicy, is_local_endpoint
from arcgis_automation.errors import LLMPlanningError
from arcgis_automation.llm_clients.openai_compatible_client import OpenAICompatibleClient
from arcgis_automation.provider_profile import ProviderModelProfile, profile_for_endpoint

DEFAULT_BASE_URL = "http://localhost:11434/v1"
PROVIDER = "ollama"


class OllamaNotLocalError(LLMPlanningError):
    """Ollama client 被指到非本機端點——違反 Local Only zero-outbound 前提。"""


class OllamaClient(OpenAICompatibleClient):
    """本機 Ollama 的 OpenAI 相容 client；強制迴環端點。"""

    def __init__(self, base_url: str = "", api_key: str = "", model: str = "llama3",
                 timeout: float = 60.0, policy: CloudContextPolicy | None = None) -> None:
        resolved = (base_url or os.environ.get("OLLAMA_BASE_URL", "").strip()
                    or DEFAULT_BASE_URL)
        if not is_local_endpoint(resolved):
            raise OllamaNotLocalError(
                "Ollama 必須是本機端點（Local Only zero-outbound）：%r 不是迴環位址。"
                "要用遠端 OpenAI 相容端點請改用 openai_compatible agent（那條會套用"
                "§39 雲端脫敏）。" % resolved)
        # api_key：Ollama 忽略它，但底層仍會送 header；本機占位即可（不離開本機）。
        super().__init__(base_url=resolved, api_key=api_key or PROVIDER,
                         model=model, timeout=timeout, policy=policy)


def ollama_profile(model: str, base_url: str = DEFAULT_BASE_URL) -> ProviderModelProfile:
    """Ollama 的 §40 profile：local_only 由端點推得，能力一律 UNKNOWN 待實跑驗證。"""
    return profile_for_endpoint(PROVIDER, model, base_url)


__all__ = ["DEFAULT_BASE_URL", "PROVIDER", "OllamaClient", "OllamaNotLocalError",
           "ollama_profile"]
