# -*- coding: utf-8 -*-
"""Workflow Architect / GIS QA Engineer 驗證節點。

對應 agency-agents 中的 specialized-workflow-architect.md 與 gis/gis-qa-engineer.md。
負責：DAG 結構驗證、batch_loop 邏輯檢查、路徑穿越偵測、手冊合約檢查。
"""
from __future__ import annotations

import json
from typing import Any

from arcgis_automation.llm_clients.agent_registry import LLMAgent, build_llm_client
from arcgis_automation.workflow.models import WorkflowNode, WorkflowEdge


# ── 不可信 LLM 輸出之 schema 容錯 ─────────────────────────────────────────────

def _as_list(value: Any) -> list:
    """LLM 回傳陣列欄位；型別錯誤（字串/字典/null）一律容錯為空。"""
    return value if isinstance(value, list) else []

def _as_str_list(value: Any) -> list[str]:
    """LLM 回傳假設清單；僅保留字串項，避免 .get() 崩潰。"""
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


# ── DAG 結構驗證 ──────────────────────────────────────────────────────────────

def _validate_dag_structure(nodes: list, edges: list) -> list[dict]:
    """檢查 DAG 結構：環路、孤立節點、懸空邊。"""
    findings: list[dict] = []
    node_ids = {n.id for n in nodes}
    seen_targets: set = set()
    seen_sources: set = set()

    for edge in edges:
        for role, val in (("source", edge.source), ("target", edge.target)):
            if val not in node_ids:
                findings.append({
                    "severity": "blocker",
                    "category": "structure",
                    "node_id": None,
                    "message": f"懸空邊：{role}='{val}' 不存在於節點列表中",
                    "suggestion": "移除該邊或補上對應節點",
                })
        seen_sources.add(edge.source)
        seen_targets.add(edge.target)

    # 孤立節點（無入邊無出邊，且不是 read_state）
    for node in nodes:
        if node.id not in seen_sources and node.id not in seen_targets:
            if node.type != "read_state":
                findings.append({
                    "severity": "suggestion",
                    "category": "structure",
                    "node_id": node.id,
                    "message": f"孤立節點 '{node.id}' 未連接任何邊，執行時會被跳過",
                    "suggestion": "將此節點連結到工作流中，或確認它是獨立測試用節點",
                })

    return findings


# ── batch_loop 邏輯驗證 ───────────────────────────────────────────────────────

def _validate_batch_loop(nodes: list, edges: list) -> list[dict]:
    """檢查 batch_loop 節點的邏輯正確性。"""
    findings: list[dict] = []
    node_map = {n.id: n for n in nodes}

    batch_nodes = [n for n in nodes if n.type == "batch_loop"]
    if not batch_nodes:
        return findings

    for bn in batch_nodes:
        # 1. items 必須非空
        items = bn.params.get("items", [])
        if not items:
            findings.append({
                "severity": "suggestion",
                "category": "batch_loop",
                "node_id": bn.id,
                "message": f"batch_loop 節點 '{bn.id}' 的 items 為空，執行時不會產生任何迭代",
                "suggestion": "確認 items 來源，或在執行前做防禦性檢查",
            })

        # 2. item_var 不能是空白字串
        var = bn.params.get("item_var", "item")
        if not var or not isinstance(var, str):
            findings.append({
                "severity": "blocker",
                "category": "batch_loop",
                "node_id": bn.id,
                "message": f"batch_loop 節點 '{bn.id}' 的 item_var 無效（'{var}'）",
                "suggestion": "item_var 必須是非空白字串，例如 'file' 或 'item'",
            })

        # 3. 路徑穿越檢查：參數中若含路径佔位符，需確認是否會產生 ../
        downstream_ids = {e.target for e in edges if e.source == bn.id}
        for dn_id in downstream_ids:
            dn = node_map.get(dn_id)
            if dn is None:
                continue
            for key, val in dn.params.items():
                if isinstance(val, str) and ("output_path" in key or "path" in key.lower()):
                    for item in items[:5]:
                        substituted = val.replace("{" + var + "}", str(item)).replace("{item}", str(item))
                        if "..\\" in substituted or "../" in substituted:
                            findings.append({
                                "severity": "critical",
                                "category": "security",
                                "node_id": dn.id,
                                "message": f"路徑穿越風險：節點 '{dn.id}' 的 '{key}' 經替換後包含 '..' 元件（樣本：'{substituted}'）",
                                "suggestion": "在 _substitute() 中加入 path sanitization，拒絕包含 '../' 的結果",
                            })

    return findings


# ── 執行順序驗證 ──────────────────────────────────────────────────────────────

def _validate_execution_order(nodes: list, edges: list) -> list[dict]:
    """檢查執行順序：每個節點的 upstream 是否都已定義。"""
    findings: list[dict] = []
    node_ids = {n.id for n in nodes}

    # 拓撲排序，檢查是否有不可達的節點
    in_degree = {n.id: 0 for n in nodes}
    adjacency: dict[str, list[str]] = {n.id: [] for n in nodes}
    for edge in edges:
        if edge.source in node_ids and edge.target in node_ids:
            adjacency[edge.source].append(edge.target)
            in_degree[edge.target] = in_degree.get(edge.target, 0) + 1

    queue = [nid for nid, deg in in_degree.items() if deg == 0]
    visited = set()
    while queue:
        nid = queue.pop(0)
        visited.add(nid)
        for nb in adjacency.get(nid, []):
            in_degree[nb] -= 1
            if in_degree[nb] == 0:
                queue.append(nb)

    unreachable = node_ids - visited
    if unreachable:
        findings.append({
            "severity": "suggestion",
            "category": "execution_order",
            "node_id": None,
            "message": f"以下節點無法從入度 0 的節點到達：{sorted(unreachable)}",
            "suggestion": "檢查是否有懸空節點或斷裂的邊",
        })

    return findings


# ── Handoff Contract 驗證 ─────────────────────────────────────────────────────

def _validate_handoff_contracts(nodes: list, edges: list) -> list[dict]:
    """檢查 handoff contract：下游節點需要的上游輸出是否存在。"""
    findings: list[dict] = []
    node_map = {n.id: n for n in nodes}

    required_upstreams: dict[str, list[str]] = {
        "export_layout": ["add_layer", "buffer", "clip", "intersect", "spatial_join", "buffer_clip_export"],
        "calculate_field": ["add_layer"],
        "add_field": ["add_layer"],
    }

    for edge in edges:
        target = node_map.get(edge.target)
        if target is None:
            continue
        needed = required_upstreams.get(target.type, [])
        if not needed:
            continue
        has_required = any(
            node_map.get(e.source, WorkflowNode("", "")).type in needed
            for e in edges if e.target == target.id
        )
        if not has_required and target.type in required_upstreams:
            findings.append({
                "severity": "suggestion",
                "category": "handoff_contract",
                "node_id": target.id,
                "message": f"節點 '{target.id}' ({target.type}) 需要前置節點類型：{needed}，但未在入邊中找到",
                "suggestion": "在工作流中加入相應的上游節點，或確認此節點是 standalone 執行",
            })

    return findings


# ── LLM 提示詞 ────────────────────────────────────────────────────────────────

_WORKFLOW_VALIDATION_PROMPT = (
    "你是 Workflow Architect（📐），一位專注於工作流結構完整性與邏輯正確性的驗證專家。"
    "你結合了 GIS QA Engineer 的嚴謹標準與 Workflow Architect 的方法論。"
    "\n\n你的任務是對 ArcGIS 自動化工作流進行系統性驗證，"
    "找出邏輯漏洞、邊界條件問題與結構性缺陷。"
    "\n\n回傳結構化 JSON，格式如下："
    '{"findings": [{"severity": "critical|blocker|suggestion|nit", '
    '"category": "structure|batch_loop|execution_order|handoff_contract|security|logic_bug", '
    '"node_id": "...", "message": "...", "suggestion": "..."}], '
    '"assumptions": ["..."], "summary": "..."}'
    "\n\n驗證方法論（Workflow Architect 核心規則）：\n"
    "1. **我沒有只設計 happy path** — 檢查所有 failure mode：\n"
    "   • batch_loop items 為空時是否安全跳過？\n"
    "   • 單一迭代失敗時，後續迭代是否繼續執行？\n"
    "   • 子節點參數替換後是否產生非法路徑？\n"
    "2. **我沒有跳過可觀察狀態** — 每步執行結果是否可追蹤？\n"
    "3. **我沒有留下未定義的 handoff** — 檢查節點間的依賴關係是否完整。\n"
    "4. **我沒有假設未驗證的前提** — 把所有假設列出在 assumptions 欄位。\n"
    "5. **GIS QA 嚴苛標準** — critical 問題不發布，blocker 需修補，suggestion 記錄改進方向。\n"
    "\n**嚴格規則**：若工作流經全面驗證後未发现問題，findings 與 assumptions 可以是空的 []。\n"
    "不要為了湊數而編造不存在的問題。"
    "只回傳 JSON 本身，不要任何其他文字或 markdown 標記。"
)


# ── LLM 呼叫包裝 ──────────────────────────────────────────────────────────────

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


# ── 公開執行函數 ──────────────────────────────────────────────────────────────

def exec_workflow_validation(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> dict[str, Any]:
    """Workflow Architect 節點：驗證工作流結構、batch_loop 邏輯、edge case 完整性。"""
    workflow_json = spec.get("workflow_json", "")
    if not workflow_json:
        return {"success": False, "error": "workflow_json 為空"}
    try:
        wf = json.loads(workflow_json)
    except json.JSONDecodeError as exc:
        return {"success": False, "error": f"workflow_json 不是合法 JSON：{exc}"}

    # 規則-based 結構檢查（不需要 LLM，立即回傳）
    nodes_list = [WorkflowNode.from_dict(n) for n in wf.get("nodes", [])]
    edges_list = [WorkflowEdge.from_dict(e) for e in wf.get("edges", [])]

    rule_findings: list[dict] = []
    rule_findings.extend(_validate_dag_structure(nodes_list, edges_list))
    rule_findings.extend(_validate_batch_loop(nodes_list, edges_list))
    rule_findings.extend(_validate_execution_order(nodes_list, edges_list))
    rule_findings.extend(_validate_handoff_contracts(nodes_list, edges_list))

    # LLM 深層分析（logic bug、edge case、假設檢查）
    llm_result = _call_llm(
        mcp_tools,
        _WORKFLOW_VALIDATION_PROMPT,
        f"請驗證以下工作流的邏輯完整性與 edge case 處理：\n{json.dumps(wf, ensure_ascii=False, indent=2)}",
    )
    if not llm_result.get("success", True) and "error" in llm_result:
        return llm_result
    llm_findings = _as_list(llm_result.get("findings", []))
    llm_assumptions = _as_str_list(llm_result.get("assumptions", []))
    llm_summary = llm_result.get("summary", "") if isinstance(llm_result.get("summary", ""), str) else ""

    # 合併規則與 LLM 結果，按 severity 排序
    all_findings = rule_findings + llm_findings
    severity_order = {"critical": 0, "blocker": 1, "suggestion": 2, "nit": 3}
    all_findings.sort(key=lambda f: severity_order.get(f.get("severity", "nit"), 3))

    critical_count = sum(1 for f in all_findings if f.get("severity") == "critical")
    blocker_count = sum(1 for f in all_findings if f.get("severity") == "blocker")

    return {
        "success": True,
        "findings": all_findings,
        "assumptions": llm_assumptions,
        "summary": llm_summary,
        "critical_count": critical_count,
        "blocker_count": blocker_count,
        "rule_finding_count": len(rule_findings),
        "llm_finding_count": len(llm_findings),
        "has_critical": critical_count > 0,
        "has_blockers": blocker_count > 0,
        "is_pass": critical_count == 0 and blocker_count == 0,
    }
