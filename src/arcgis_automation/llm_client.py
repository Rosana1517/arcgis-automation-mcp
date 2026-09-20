"""雲端多模態 LLM 客戶端介面。spec: arcgis-automation-v1-spec.md Child Issue #6。

⚠️ 已知限制（刻意留白，非遺漏）：這裡只定義介面，沒有 GPT-4V 或 Claude 的具體串接。
spec 明講 v1 用雲端 API，但「GPT-4V 或 Claude，二選一」跟 API key 管理方式都是實作時
才要決定的事——在還沒有金鑰、沒有真的選定廠商之前寫一個看起來會動但其實是假的串接，
比誠實留白更糟。等要決定廠商時，寫一個實作這個 Protocol 的具體類別（例如
`OpenAIClient`／`AnthropicClient`）插進來即可，requirement_intake.py 不用改。
"""
from __future__ import annotations

from typing import Any, Protocol


class LLMClient(Protocol):
    def analyze_requirement(
        self, text_input: str | None, reference_image_path: str | None
    ) -> dict[str, Any]:
        """分析需求（文字/範例圖），回傳結構化 spec（至少含 layers_needed、scale）。"""

    def translate_revision(self, instruction: str, current_state: dict[str, Any]) -> dict[str, Any]:
        """把自然語言續改指令 + 目前專案狀態，轉成可直接餵給 propose_change 的 change_spec。"""

    def plan_operations(
        self, requirement_spec: dict[str, Any], current_state: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """依 requirement_spec（analyze_requirement 的結果）+ 目前專案狀態，
        規劃出一串依序可執行的 change_spec，每個都能直接餵給 propose_change。"""

    def chat_json(
        self, system_prompt: str, user_content: str | list[dict[str, Any]]
    ) -> dict[str, Any]:
        """直接對話並要求 LLM 回傳 JSON，不透過上面三個領域特定方法。

        2026-09-20 code review 抓到：workflow/agents.py 的 agency-agents
        驗證節點（code_review／security_audit／data_quality_check／
        workflow_validation）原本繞過 Protocol，直接呼叫具體實作類別的私有
        方法 `_chat_json`（帶 `# type: ignore[union-attr]`），因為它們的需求
        跟 analyze_requirement/translate_revision/plan_operations 都不同——
        單純把一段任意 system prompt + 任意內容丟給 LLM，取回結構化 JSON，
        沒有既有方法對應這個用途。這裡把它正式收斂成 Protocol 的公開契約，
        兩個具體實作（GISAnalystClient／OpenAICompatibleClient）都提供這個
        方法，換掉繞過型別系統的私有存取。"""
