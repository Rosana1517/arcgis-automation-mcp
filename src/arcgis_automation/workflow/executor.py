# -*- coding: utf-8 -*-
"""工作流執行器。"""
from __future__ import annotations

import json
import hashlib
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

from arcgis_automation.workflow.models import Workflow, WorkflowNode
from arcgis_automation.workflow.nodes import get_executor
from arcgis_automation.workflow.agent_policy import load_agent_policy

StepResult = dict[str, Any]
ProgressCallback = Callable[[int, int, str, StepResult], None]
AuditCallback = Callable[[dict[str, Any]], None]


_AGENT_NODE_TYPES = {
    "code_review", "security_audit", "data_quality_check",
    "workflow_validation", "test_generation",
}
_AGENT_ROLES = {
    "code_review": "Code Reviewer",
    "security_audit": "Security Engineer",
    "data_quality_check": "Data Engineer",
    "workflow_validation": "Workflow Architect + GIS QA",
    "test_generation": "QA Testing Engineer",
}

def _agent_spec(node: Any, workflow_payload: dict[str, Any]) -> dict[str, Any]:
    spec = dict(node.params or {})
    if getattr(node, "type", None) in _AGENT_NODE_TYPES:
        spec["workflow_json"] = json.dumps(workflow_payload, ensure_ascii=False)
    return spec


def _agent_blocks(result: StepResult) -> bool:
    if not result.get("success", False):
        return True
    if result.get("has_blockers") or result.get("has_critical"):
        return True
    if result.get("blocker_count", 0) > 0 or result.get("critical_count", 0) > 0:
        return True
    return result.get("is_pass") is False
@dataclass
class WorkflowExecutionResult:
    workflow_id: str
    success_count: int
    failure_count: int
    total_count: int
    step_results: list[StepResult] = field(default_factory=list)
    aborted: bool = False
    agent_policy_path: str = ""
    agent_policy_sha256: str = ""

    @property
    def all_succeeded(self) -> bool:
        return self.failure_count == 0 and self.total_count > 0

    @property
    def partial_success(self) -> bool:
        return 0 < self.success_count < self.total_count


def _topological_sort(nodes: list[WorkflowNode], edges: list[Any]) -> list[WorkflowNode]:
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
    audit_callback: AuditCallback | None = None,
    skip_disabled: bool = True,
) -> WorkflowExecutionResult:
    policy_path, policy_sha256 = load_agent_policy()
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
    agent_blocked = False

    from arcgis_automation.workflow.batch_loop import execute_batch_loop  # noqa: PLC0415

    for i, node in enumerate(ordered_nodes):
        if node.id in processed_ids:
            continue
        if not node.enabled and skip_disabled:
            results.append({"node_id": node.id, "type": node.type, "skipped": True})
            continue

        if node.type == "batch_loop":
            if agent_blocked:
                failure_count += 1
                blocked_result = {"node_id": node.id, "type": node.type,
                                  "success": False, "blocked_by_agent": True,
                                  "error": "agent blocker 已阻止執行"}
                results.append(blocked_result)
                processed_ids.add(node.id)
                continue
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
        if agent_blocked and node.type not in _AGENT_NODE_TYPES:
            failure_count += 1
            blocked_result = {
                "node_id": node.id,
                "type": node.type,
                "label": label,
                "success": False,
                "blocked_by_agent": True,
                "error": "agent blocker 已阻止執行",
            }
            results.append(blocked_result)
            processed_ids.add(node.id)
            if progress_callback is not None:
                progress_callback(i + 1, len(ordered_nodes), label, blocked_result)
            continue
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
            if node.type in _AGENT_NODE_TYPES:
                input_json = _agent_spec(node, wf_payload).get("workflow_json", "")
                blocked = _agent_blocks(result)
                step_result["agent_audit"] = {
                    "role": _AGENT_ROLES[node.type],
                    "policy_sha256": policy_sha256,
                    "input_sha256": hashlib.sha256(input_json.encode("utf-8")).hexdigest(),
                    "success": ok,
                    "blocked": blocked,
                }
                if audit_callback is not None:
                    audit_callback({"node_id": node.id, "type": node.type,
                                    "label": label, **step_result["agent_audit"]})
                if blocked:
                    agent_blocked = True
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
        agent_policy_path=policy_path,
        agent_policy_sha256=policy_sha256,
    )

def execute_single_node(
    node: WorkflowNode,
    mcp_tools: Any,
    project_path: str,
) -> StepResult:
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
