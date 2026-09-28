"""QA Testing Engineer 節點 — 產生工作流測試情境（可被 AGENT_EXECUTORS 掛載）。

來源：agency-agents 的 testing/ 角色。本節點從一份工作流定義（workflow_json）
產出「可執行測試情境」，涵蓋核心節點、boundary/error path、coverage gaps。

輸入 spec 欄位：
  - workflow_json: str，工作流定義的 JSON 字串（與另外 4 個專家節點一致）。

輸出 dict 欄位：
  - success: bool
  - test_cases: list[dict]，LLM 產出的測試情境（已過濾為合法 dict 項）。
  - coverage_gaps: list[str]，尚未覆蓋但應測的場景。
  - case_count: int，測試情境數。
  - summary: str，LLM 摘要。
  - error: str（仅在 success=False 時存在）。

本節點被 AGENT_EXECUTORS 註冊為 "test_generation"，可掛在任意工作流 DAG 中。
本模組自足，不反向 import agents.py（避免循環匯入）。
"""
from __future__ import annotations

import json
from typing import Any

from arcgis_automation.llm_client import LLMClient


def _safe_dict_list(value: Any) -> list:
    """LLM 回傳的 test_cases 欄位；型別錯誤時容錯為空列表（LLM 輸出不可信）。"""
    if not isinstance(value, list):
        return []
    return [i for i in value if isinstance(i, dict)]


def _call_llm(
    mcp_tools: Any, system_prompt: str, user_text: str
) -> dict[str, Any]:
    """共用 LLM 調用：優先使用 mcp_tools.llm_client，否則 build_llm_client。"""
    from arcgis_automation.llm_clients.agent_registry import (
        build_llm_client, LLMAgent,
    )
    client: LLMClient | None = getattr(mcp_tools, "llm_client", None)
    if client is None:
        try:
            client = build_llm_client(agent=LLMAgent.GIS_ANALYST)
        except Exception:  # noqa: BLE001
            return {"success": False, "error": "無法建立 LLM client"}
    try:
        raw = client.chat_json(system_prompt, user_text)
        return raw
    except Exception as exc:  # noqa: BLE001
        return {"success": False, "error": str(exc)}


_TEST_GENERATOR_PROMPT = (
    "你是 QA Testing Engineer（🧪），為 ArcGIS 自動化工作流產生可執行測試情境。"
    "\n\n你的任務：讀取一份工作流定義，回傳結構化 JSON，格式如下："
    '{"test_cases": [{"name": "...", "type": "unit|integration|regression", '
    '"input_nodes": [...], "expected": "...", "covers": "..."}], '
    '"coverage_gaps": ["..."], "summary": "..."}'
    "\n\n產出重點：\n"
    "1. 對每個核心節點規劃一個最小可行測試情境（input_nodes 列出要餵的節點 id）。\n"
    "2. 特別覆蓋 boundary / error path：空 items、缺 output_path、路徑穿越。"
    "3. coverage_gaps 列出此工作流目前沒有測到、但應該測的場景。\n"
    "\n**嚴格規則**：test_cases 與 coverage_gaps 都是陣列，沒有就回空 []，不要為了湊數而編造。"
    "只回傳 JSON 本身，不要任何其他文字或 markdown 標記。"
)


def exec_test_generation(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> dict[str, Any]:
    """QA Testing Engineer 節點：從工作流產生可執行測試情境。"""
    workflow_json = spec.get("workflow_json", "")
    if not workflow_json:
        return {"success": False, "error": "workflow_json 為空"}
    try:
        wf = json.loads(workflow_json)
    except json.JSONDecodeError as exc:
        return {"success": False, "error": f"workflow_json 不是合法 JSON：{exc}"}

    result = _call_llm(
        mcp_tools,
        _TEST_GENERATOR_PROMPT,
        f"請為以下工作流產生可執行測試情境：\n{json.dumps(wf, ensure_ascii=False, indent=2)}",
    )
    if not result.get("success", True) and "error" in result:
        return result

    test_cases = _safe_dict_list(result.get("test_cases", []))
    gaps_raw = result.get("coverage_gaps", [])
    coverage_gaps: list[str] = (
        [g for g in gaps_raw if isinstance(g, str)] if isinstance(gaps_raw, list) else []
    )
    return {
        "success": True,
        "test_cases": test_cases,
        "coverage_gaps": coverage_gaps,
        "summary": result.get("summary", ""),
        "case_count": len(test_cases),
    }
