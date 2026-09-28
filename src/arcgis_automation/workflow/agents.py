# -*- coding: utf-8 -*-
"""Agency Agents 整合：將 msitarzewski/agency-agents 的專家人格嵌入工作流節點。

新增四種驗證節點，對應 agency-agents 中最適合 GIS 自動化系統的四位專家：
  - 👁️ Code Reviewer          → code_review         ：審查工作流定義的正確性、安全與可維護性
  - 🔒 Security Engineer       → security_audit      ：威脅建模與脆弱點掃描
  - 🔧 Data Engineer           → data_quality_check  ：資料管線品質與合約檢查
  - 📐 Workflow Architect      → workflow_validation ：DAG 結構、batch_loop 邏輯、edge case 完整性驗證

Workflow Architect 方法論來源：
  - 必須覆蓋 happy path 與所有 failure mode（timeout / partial / concurrent）
  - 每個 handoff 必須有明確的 payload schema 與 recovery action
  - 每個建立的资源必須在 cleanup inventory 中有對應的 destroy action
  - 未追蹤的假設是未來的 bug，必須在 Assumptions 表中列出

GIS QA Engineer 方法論來源：
  - No exceptions：Critical 問題不發布，Major 需修補，Minor 記錄已知問題
  - 每項發現必須有可重現的例子或座標位置
  - 區分 root cause 與 symptom
"""
from __future__ import annotations

import json
from typing import Any, Callable

from arcgis_automation.llm_clients.agent_registry import LLMAgent, build_llm_client

ExecuteFn = Callable[[dict[str, Any], Any, str], dict[str, Any]]


def _safe_dict_list(value: Any) -> list:
    """LLM 回傳的 issues/findings 欄位；若型別錯誤（字串/字典/null）容錯為空列表，
    避免對非字典項呼叫 .get() 而崩潰。LLM 輸出是不可信輸入。"""
    if not isinstance(value, list):
        return []
    return [i for i in value if isinstance(i, dict)]


# ── 通用 LLM 呼叫包裝 ─────────────────────────────────────────────────────────

def _call_llm(
    mcp_tools: Any,
    system_prompt: str,
    user_text: str,
) -> dict[str, Any]:
    """用 mcp_tools.llm_client（或自動建立）呼叫 LLM，回傳解析後的 JSON。"""
    llm = getattr(mcp_tools, "llm_client", None)
    if llm is None:
        try:
            llm = build_llm_client(agent=LLMAgent.GIS_ANALYST)
        except Exception:  # noqa: BLE001
            return {"success": False, "error": "無法建立 LLM client"}
    try:
        raw = llm.chat_json(system_prompt, user_text)
        return raw
    except Exception as exc:  # noqa: BLE001
        return {"success": False, "error": str(exc)}


# ── Code Reviewer 節點 ────────────────────────────────────────────────────────

_CODE_REVIEWER_PROMPT = (
    "你是 Code Reviewer（👁️），一位專業程式碼審閱者。"
    "你只關注正確性、安全性、可維護性，不討論樣式偏好。"
    "\n\n你的任務是審閱一份 ArcGIS 自動化工作流的節點配置，"
    "回傳結構化 JSON 報告，格式如下："
    '{"issues": [{"severity": "blocker|suggestion|nit", '
    '"category": "correctness|security|maintainability|performance|testing", '
    '"node_id": "...", "message": "...", "suggestion": "..."}]}'
    "\n\n審閱重點（依優先順序）：\n"
    "1. 🔴 Blocker — 會導致執行失敗或資料損毀的問題：\n"
    "   • 節點順序違反依賴關係（如 export_layout 前沒有 add_layer）\n"
    "   • 使用了不存在的 action 或參數欄位名稱錯誤\n"
    "   • spatial_reference 使用猜測值而非使用者明確提供的值\n"
    "   • 缺漏必要的 change_guard（propose_change 前未讀取狀態）\n"
    "2. 🟡 Suggestion — 應該修正但非阻斷性問題：\n"
    "   • 缺少 error handling 或進度回報\n"
    "   • 參數名稱不一致（如 input_layer vs input_features）\n"
    "   • 可用更高效的操作替代冗餘步驟\n"
    "3. 💭 Nit — 可選的改進建議：\n"
    "   • 節點 label 不够明確\n"
    "   • 可考慮加入 read_state 作為前置檢查\n"
    "\n**嚴格規則**：若工作流是合理的，issues 陣列可以是空的 []。\n"
    "不要編造不存在的問題來湊數。"
    "只回傳 JSON 本身，不要任何其他文字或 markdown 標記。"
)


def exec_code_review(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> dict[str, Any]:
    """Code Reviewer 節點：審閱工作流定義。"""
    workflow_json = spec.get("workflow_json", "")
    if not workflow_json:
        return {"success": False, "error": "workflow_json 為空"}
    try:
        wf = json.loads(workflow_json)
    except json.JSONDecodeError as exc:
        return {"success": False, "error": f"workflow_json 不是合法 JSON：{exc}"}

    result = _call_llm(
        mcp_tools,
        _CODE_REVIEWER_PROMPT,
        f"請審閱以下工作流：\n{json.dumps(wf, ensure_ascii=False, indent=2)}",
    )
    if not result.get("success", True) and "error" in result:
        return result

    issues = _safe_dict_list(result.get("issues", []))
    blocker_count = sum(1 for i in issues if i.get("severity") == "blocker")
    return {
        "success": True,
        "issues": issues,
        "blocker_count": blocker_count,
        "suggestion_count": sum(1 for i in issues if i.get("severity") == "suggestion"),
        "nit_count": sum(1 for i in issues if i.get("severity") == "nit"),
        "has_blockers": blocker_count > 0,
    }


# ── Security Engineer 節點 ────────────────────────────────────────────────────

_SECURITY_AUDIT_PROMPT = (
    "你是 Security Engineer（🔒），一位應用安全工程師。"
    "你負責對 GIS 自動化工作流進行威脅建模與安全審視。"
    "\n\n你的任務是審閱工作流的節點配置，找出安全風險，"
    "回傳結構化 JSON 報告，格式如下："
    '{"findings": [{"severity": "critical|high|medium|low|informational", '
    '"title": "...", "description": "...", "mitigation": "...", '
    '"node_id": "..." 或 null}]}'
    "\n\n審查重點（STRIDE 框架）：\n"
    "1. **注入風險**：節點 params 中的路徑、SQL、表達式字串是否經過 sanitization？\n"
    "   • 使用者輸入直接進入 execute 表達式（calculate_field）是典型 CMDi 入口\n"
    "   • output_path 若來自外部輸入，可能被路徑穿越攻擊利用\n"
    "2. **資訊洩漏**：錯誤訊息或日誌是否可能洩露內部路徑、座標系統細節？\n"
    "3. **權限問題**：檔案寫入路徑是否在預期目錄內？是否有沙盒機制？\n"
    "4. **依賴安全**：使用的 external library 版本是否已知有 CVE？\n"
    "5. **變更防護**：propose_change → confirm_commit 的 15 分鐘 TTL 是否合理？\n"
    "\n**嚴格規則**：若工作流沒有明顯安全問題，findings 陣列可以是空的 []。\n"
    "不要為了湊數而編造不存在的風險。"
    "只回傳 JSON 本身，不要任何其他文字或 markdown 標記。"
)


def exec_security_audit(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> dict[str, Any]:
    """Security Engineer 節點：進行威脅建模與安全審視。"""
    workflow_json = spec.get("workflow_json", "")
    if not workflow_json:
        return {"success": False, "error": "workflow_json 為空"}
    try:
        wf = json.loads(workflow_json)
    except json.JSONDecodeError as exc:
        return {"success": False, "error": f"workflow_json 不是合法 JSON：{exc}"}

    result = _call_llm(
        mcp_tools,
        _SECURITY_AUDIT_PROMPT,
        f"請對以下工作流進行安全審視：\n{json.dumps(wf, ensure_ascii=False, indent=2)}",
    )
    if not result.get("success", True) and "error" in result:
        return result

    findings = _safe_dict_list(result.get("findings", []))
    critical_count = sum(1 for f in findings if f.get("severity") == "critical")
    high_count = sum(1 for f in findings if f.get("severity") == "high")
    return {
        "success": True,
        "findings": findings,
        "critical_count": critical_count,
        "high_count": high_count,
        "has_critical": critical_count > 0,
        "has_high": high_count > 0,
    }


# ── Data Engineer 節點 ────────────────────────────────────────────────────────

_DATA_QUALITY_PROMPT = (
    "你是 Data Engineer（🔧），一位專注於資料管線可靠性的專家。"
    "你檢查資料流是否具備幂等性、schema 一致性、Null 處理明確性。"
    "\n\n你的任務是審閱工作流的資料處理節點，"
    "回傳結構化 JSON 報告，格式如下："
    '{"issues": [{"severity": "blocker|suggestion|nit", '
    '"category": "idempotency|schema|null_handling|lineage|observability", '
    '"node_id": "...", "message": "...", "suggestion": "..."}]}'
    "\n\n審查重點：\n"
    "1. **幂等性**：重複執行此工作流是否會產生重複資料或覆蓋錯誤輸出？\n"
    "   • create_feature_class 若目標已存在會報錯還是覆蓋？\n"
    "   • add_feature 若重複執行是否會加入重複要素？\n"
    "2. **Schema 合約**：輸出檔案的欄位定義是否完整且一致？\n"
    "   • add_field 後是否有 calculate_field 來填入預設值？\n"
    "   • export_to_excel 是否有明確的欄位清單約束？\n"
    "3. **Null 處理**：calculation expression 在遇到 Null 值時行為是否可預測？\n"
    "4. **資料系譜**：每筆輸出能否追溯到來源節點？\n"
    "5. **異常恢復**：某一步驟失敗時，後續節點是否能正確跳過或重試？\n"
    "\n**嚴格規則**：若工作流的資料處理是合理的，issues 陣列可以是空的 []。\n"
    "不要為了湊數而編造不存在的問題。"
    "只回傳 JSON 本身，不要任何其他文字或 markdown 標記。"
)


def exec_data_quality_check(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> dict[str, Any]:
    """Data Engineer 節點：檢查資料管線品質。"""
    workflow_json = spec.get("workflow_json", "")
    if not workflow_json:
        return {"success": False, "error": "workflow_json 為空"}
    try:
        wf = json.loads(workflow_json)
    except json.JSONDecodeError as exc:
        return {"success": False, "error": f"workflow_json 不是合法 JSON：{exc}"}

    result = _call_llm(
        mcp_tools,
        _DATA_QUALITY_PROMPT,
        f"請檢查以下工作流的資料管線品質：\n{json.dumps(wf, ensure_ascii=False, indent=2)}",
    )
    if not result.get("success", True) and "error" in result:
        return result

    issues = _safe_dict_list(result.get("issues", []))
    blocker_count = sum(1 for i in issues if i.get("severity") == "blocker")
    return {
        "success": True,
        "issues": issues,
        "blocker_count": blocker_count,
        "has_blockers": blocker_count > 0,
    }


# ── Workflow Architect / GIS QA Engineer 節點（委託至子模組） ─────────────────
from arcgis_automation.workflow.agents_workflow_validation import (  # noqa: E402
    exec_workflow_validation,
)


# ── QA Testing Engineer 節點（委託至子模組，agency-agents testing/ 角色） ───────
from arcgis_automation.workflow.agents_test_generation import (  # noqa: E402
    exec_test_generation,
)

AGENT_EXECUTORS: dict[str, ExecuteFn] = {
    "code_review": exec_code_review,
    "security_audit": exec_security_audit,
    "data_quality_check": exec_data_quality_check,
    "workflow_validation": exec_workflow_validation,
    "test_generation": exec_test_generation,
}


def get_agent_executor(node_type: str) -> ExecuteFn | None:
    """依 node type 回傳對應的執行器；不存在時回傳 None（由 executor 層判定 unknown）。"""
    return AGENT_EXECUTORS.get(node_type)
