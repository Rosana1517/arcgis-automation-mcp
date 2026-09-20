# -*- coding: utf-8 -*-
"""批次循環執行器：batch_loop 節點的動態展開與子圖執行。

當工作流中出現 batch_loop 節點時，此模組負責：
  1. 收集該節點的下游子圖（BFS 遍歷）
  2. 對每個 item 執行參數注入（{var} / {item} 替換）
  3. 依拓撲順序執行子圖，每輪重置狀態
  4. 回傳包含所有執行結果的 batch step result
"""
from __future__ import annotations

from typing import Any

from arcgis_automation.workflow.models import WorkflowNode
from arcgis_automation.workflow.nodes import get_executor

StepResult = dict[str, Any]


def _collect_downstream(
    start_id: str,
    ordered_nodes: list[WorkflowNode],
    downstream_map: dict[str, list[WorkflowNode]],
) -> list[WorkflowNode]:
    """BFS 收集 start_id 的下游節點（不含 start_id 本身）。"""
    visited: set[str] = set()
    queue = [start_id]
    while queue:
        nid = queue.pop()
        if nid in visited:
            continue
        visited.add(nid)
        for child in downstream_map.get(nid, []):
            if child.id not in visited:
                queue.append(child.id)
    return [n for n in ordered_nodes if n.id in visited and n.id != start_id]


def _substitute(val: Any, item: Any, var: str) -> Any:
    """遞迴替換參數中的 {var} / {item} 占位符。"""
    if isinstance(val, str):
        return val.replace("{" + var + "}", str(item)).replace("{item}", str(item))
    if isinstance(val, dict):
        return {k: _substitute(v, item, var) for k, v in val.items()}
    if isinstance(val, list):
        return [_substitute(v, item, var) for v in val]
    return val


def execute_batch_loop(
    loop_node: WorkflowNode,
    ordered_nodes: list[WorkflowNode],
    downstream_map: dict[str, list[WorkflowNode]],
    mcp_tools: Any,
    project_path: str,
    progress_callback: Any,
    progress_index: int,
    total_nodes: int,
    processed_ids: set[str],
    results: list[StepResult],
    success_count: int,
    failure_count: int,
) -> tuple[int, int]:
    """執行 batch_loop 節點及其下游子圖，回傳 (success_count, failure_count)。"""
    executor = get_executor(loop_node.type)
    label = loop_node.label or loop_node.type
    try:
        if executor is None:
            raise ValueError(f"未知的節點類型：{loop_node.type}")
        loop_result = executor(loop_node.params, mcp_tools, project_path)
        items = loop_result.get("items", [])
        var = loop_result.get("item_var", "item")
    except Exception as exc:  # noqa: BLE001
        results.append({
            "node_id": loop_node.id, "type": loop_node.type, "label": label,
            "success": False, "error": str(exc),
        })
        failure_count += 1
        processed_ids.add(loop_node.id)
        if progress_callback is not None:
            progress_callback(progress_index + 1, total_nodes, label, results[-1])
        return success_count, failure_count

    sub_nodes = _collect_downstream(loop_node.id, ordered_nodes, downstream_map)
    iteration_results: list[StepResult] = []
    iter_success = iter_fail = 0

    for item in items:
        if not sub_nodes:
            break
        item_processed: set[str] = set()
        for sn in sub_nodes:
            if sn.id in item_processed:
                continue
            exec_fn = get_executor(sn.type)
            if exec_fn is None:
                iteration_results.append({
                    "node_id": sn.id, "type": sn.type,
                    "error": f"未知的節點類型：{sn.type}", "success": False,
                })
                iter_fail += 1
                continue
            substituted_params = {k: _substitute(v, item, var) for k, v in sn.params.items()}
            try:
                sr = exec_fn(substituted_params, mcp_tools, project_path)
                ok = sr.get("success", False)
                if ok:
                    iter_success += 1
                else:
                    iter_fail += 1
                iteration_results.append({
                    "node_id": sn.id, "type": sn.type,
                    "label": sn.label or sn.type, "success": ok, "result": sr,
                })
            except Exception as exc:  # noqa: BLE001
                iter_fail += 1
                iteration_results.append({
                    "node_id": sn.id, "type": sn.type,
                    "label": sn.label or sn.type, "success": False,
                    "error": str(exc),
                })
            item_processed.add(sn.id)

    success_count += 1 + iter_success
    failure_count += iter_fail
    results.append({
        "node_id": loop_node.id, "type": "batch_loop", "label": label,
        "success": True,
        "iteration_count": len(items),
        "iteration_results": iteration_results,
    })
    for sn in sub_nodes:
        processed_ids.add(sn.id)
    if progress_callback is not None:
        progress_callback(progress_index + 1, total_nodes, label, results[-1])
    return success_count, failure_count
