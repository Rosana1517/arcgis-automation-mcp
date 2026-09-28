# -*- coding: utf-8 -*-
"""工作流執行器：依節點連接順序執行整條工作流，或單獨執行單一節點。

執行邏輯：
  1. 依 edges 拓撲排序節點（無环 DAG）
  2. 依序對每個節點呼叫對應的 executor
  3. 單一步驟失敗時記錄錯誤，繼續執行下一個節點（不中斷整條流程）
  4. 回傳每步的執行結果，供 UI 顯示進度

單獨執行模式：跳過拓撲排序，直接執行指定節點。
批次循環模式：由 batch_loop 模組處理 batch_loop 節點的動態展開與子圖執行。
"""
from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

from arcgis_automation.workflow.models import Workflow, WorkflowNode
from arcgis_automation.workflow.nodes import get_executor

StepResult = dict[str, Any]
ProgressCallback = Callable[[int, int, str, StepResult], None]


# agency-agents 專家節點：執行時讀取上游傳入的「被驗證工作流」(workflow_json)。
# Preset 裡它們 params 的 workflow_json 刻意留空、由執行器餵入整份 DAG 快照，
# 避免 agent 節點因 workflow_json 為空而誤報「讀取被驗證工作流失敗」。
_AGENT_NODE_TYPES = {
    "code_review", "security_audit", "data_quality_check",
    "workflow_validation", "test_generation",
}


def _agent_spec(node: Any, workflow_payload: dict[str, Any]) -> dict[str, Any]:
    """Agent 節點執行參數：注入 workflow_payload 作被驗證的 DAG 快照。

    workflow_payload 為已 to_dict() 過的 {"nodes": [...], "edges": [...]}。
    其他參數原樣帶入（node.params）。
    """
    spec = dict(node.params or {})
    if getattr(node, "type", None) in _AGENT_NODE_TYPES:
        spec["workflow_json"] = json.dumps(workflow_payload, ensure_ascii=False)
    return spec


@dataclass
class WorkflowExecutionResult:
    workflow_id: str
    success_count: int
    failure_count: int
    total_count: int
    step_results: list[StepResult] = field(default_factory=list)
    aborted: bool = False

    @property
    def all_succeeded(self) -> bool:
        return self.failure_count == 0 and self.total_count > 0

    @property
    def partial_success(self) -> bool:
        return 0 < self.success_count < self.total_count


def _topological_sort(nodes: list[WorkflowNode], edges: list[Any]) -> list[WorkflowNode]:
    """拓撲排序：入度為 0 的節點先執行。
    若圖中有環，退化成按 id 排序（避免死鎖）。
    """
    node_ids = {n.id for n in nodes}
    in_degree: dict[str, int] = {n.id: 0 for n in nodes}
    adjacency: dict[str, list[str]] = {n.id: [] for n in nodes}

    for edge in edges:
        src, tgt = edge.source, edge.target
        if src in node_ids and tgt in node_ids:
            adjacency[src].append(tgt)
            in_degree[tgt] = in_degree.get(tgt, 0) + 1

    queue = deque([nid for nid, deg in in_degree.items() if deg == 0])
    sorted_ids: list[str] = []

    while queue:
        nid = queue.popleft()
        sorted_ids.append(nid)
        for neighbor in adjacency.get(nid, []):
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    remaining = [n.id for n in nodes if n.id not in set(sorted_ids)]
    sorted_ids.extend(sorted(remaining))

    return [next(n for n in nodes if n.id == nid) for nid in sorted_ids]


def execute_workflow(
    workflow: Workflow,
    mcp_tools: Any,
    project_path: str,
    *,
    progress_callback: ProgressCallback | None = None,
    skip_disabled: bool = True,
) -> WorkflowExecutionResult:
    """依拓撲順序執行整條工作流，回傳包含每步結果的執行報告。"""
    sort_key = (lambda n: not n.enabled) if skip_disabled else (lambda n: False)
    ordered_nodes = sorted(workflow.nodes, key=sort_key)
    ordered_nodes = _topological_sort(ordered_nodes, workflow.edges)

    downstream_map: dict[str, list[WorkflowNode]] = {}
    for edge in workflow.edges:
        target_node = next((n for n in workflow.nodes if n.id == edge.target), None)
        if target_node is not None:
            downstream_map.setdefault(edge.source, []).append(target_node)

    results: list[StepResult] = []
    success_count = 0
    failure_count = 0
    processed_ids: set[str] = set()

    from arcgis_automation.workflow.batch_loop import execute_batch_loop  # noqa: PLC0415

    for i, node in enumerate(ordered_nodes):
        if node.id in processed_ids:
            continue
        if not node.enabled and skip_disabled:
            results.append({"node_id": node.id, "type": node.type, "skipped": True})
            continue

        if node.type == "batch_loop":
            success_count, failure_count = execute_batch_loop(
                loop_node=node,
                ordered_nodes=ordered_nodes,
                downstream_map=downstream_map,
                mcp_tools=mcp_tools,
                project_path=project_path,
                progress_callback=progress_callback,
                progress_index=i,
                total_nodes=len(ordered_nodes),
                processed_ids=processed_ids,
                results=results,
                success_count=success_count,
                failure_count=failure_count,
            )
            continue

        executor = get_executor(node.type)
        if executor is None:
            results.append({
                "node_id": node.id,
                "type": node.type,
                "error": f"未知的節點類型：{node.type}",
                "success": False,
            })
            failure_count += 1
            processed_ids.add(node.id)
            continue

        label = node.label or node.type
        try:
            wf_payload = {"nodes": [n.to_dict() for n in workflow.nodes],
                          "edges": [e.to_dict() for e in workflow.edges]}
            result = executor(_agent_spec(node, wf_payload), mcp_tools, project_path)
            ok = result.get("success", False)
            if ok:
                success_count += 1
            else:
                failure_count += 1
            step_result = {
                "node_id": node.id,
                "type": node.type,
                "label": label,
                "success": ok,
                "result": result,
            }
            results.append(step_result)
            processed_ids.add(node.id)
        except Exception as exc:  # noqa: BLE001
            failure_count += 1
            results.append({
                "node_id": node.id,
                "type": node.type,
                "label": label,
                "success": False,
                "error": str(exc),
            })
            processed_ids.add(node.id)

        if progress_callback is not None:
            progress_callback(i + 1, len(ordered_nodes), label, results[-1])

    return WorkflowExecutionResult(
        workflow_id=workflow.id,
        success_count=success_count,
        failure_count=failure_count,
        total_count=len(ordered_nodes),
        step_results=results,
    )


def execute_single_node(
    node: WorkflowNode,
    mcp_tools: Any,
    project_path: str,
) -> StepResult:
    """單獨執行一個節點，不依賴工作流的拓撲順序。"""
    executor = get_executor(node.type)
    if executor is None:
        return {
            "node_id": node.id,
            "type": node.type,
            "error": f"未知的節點類型：{node.type}",
            "success": False,
        }

    label = node.label or node.type
    try:
        result = executor(node.params, mcp_tools, project_path)
        return {
            "node_id": node.id,
            "type": node.type,
            "label": label,
            "success": result.get("success", False),
            "result": result,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "node_id": node.id,
            "type": node.type,
            "label": label,
            "success": False,
            "error": str(exc),
        }


def validate_workflow_dag(workflow: Workflow) -> list[str]:
    """檢查工作流是否有環路，回傳所有發現的環路（空表示無環）。"""
    node_ids = {n.id for n in workflow.nodes}
    adj: dict[str, list[str]] = {n.id: [] for n in workflow.nodes}

    for edge in workflow.edges:
        if edge.source in node_ids and edge.target in node_ids:
            adj[edge.source].append(edge.target)

    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = {nid: WHITE for nid in node_ids}
    cycles: list[str] = []

    def dfs(node: str, path: list[str]) -> None:
        color[node] = GRAY
        path.append(node)
        for neighbor in adj.get(node, []):
            if color[neighbor] == GRAY:
                cycle_start = path.index(neighbor)
                cycles.append(" → ".join(path[cycle_start:] + [neighbor]))
            elif color[neighbor] == WHITE:
                dfs(neighbor, path)
        path.pop()
        color[node] = BLACK

    for nid in node_ids:
        if color[nid] == WHITE:
            dfs(nid, [])

    return cycles
