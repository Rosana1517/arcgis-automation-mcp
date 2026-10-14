# -*- coding: utf-8 -*-
"""工作流節點執行器：每個支援的 action 都有一個對應的執行函數。

每個執行函數都接收 (change_spec, mcp_tools, project_path) 並回傳執行結果 dict。
plan_operations 節點會調用 LLMClient.plan_operations()。
read_state 節點會調用 mcp_tools.read_state()。
其他節點會封裝成 change_spec 後透過 mcp_tools.propose_change → confirm_commit 執行。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable


from arcgis_automation.workflow.agents import AGENT_EXECUTORS as _AGENT_EXECUTORS
# action 派發實作住在姊妹模組 node_actions.py（拆檔維持 300 行上限）：
# 各 exec_* 委派器、_run_action、_is_safe_output_path、exec_export_layout。
# 本檔保留執行器登錄表與公開入口。
from arcgis_automation.workflow.node_actions import (
    exec_add_field, exec_add_feature, exec_add_layer, exec_add_xy_table,
    exec_buffer, exec_calibrate_raster, exec_calculate_field, exec_clip,
    exec_create_feature_class, exec_definition_query, exec_export_layout,
    exec_export_to_excel, exec_intersection, exec_kml_export,
    exec_plan_operations, exec_polygon_to_point, exec_read_state,
    exec_set_label, exec_set_legend, exec_set_north_arrow, exec_set_scale_bar,
    exec_set_symbology, exec_start_editing,
)

ExecuteFn = Callable[[dict[str, Any], Any, str], dict[str, Any]]

Result = dict[str, Any]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()




def exec_batch_loop(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    """批次循環節點：讀取 items 並準備參數替換。"""
    items_raw = spec.get("items")
    if items_raw is None:
        return {"success": True, "items": [], "item_var": spec.get("item_var", "item")}
    if isinstance(items_raw, str):
        try:
            items = json.loads(items_raw)
        except Exception:  # noqa: BLE001
            items = [items_raw]
    else:
        items = items_raw if isinstance(items_raw, list) else [items_raw]
    return {"success": True, "items": items, "item_var": spec.get("item_var", "item")}

NODE_EXECUTORS: dict[str, ExecuteFn] = {
    "plan_operations": exec_plan_operations,
    "read_state": exec_read_state,
    "batch_loop": exec_batch_loop,
    "add_layer": exec_add_layer,
    "add_xy_table": exec_add_xy_table,
    "buffer": exec_buffer,
    "clip": exec_clip,
    "intersection": exec_intersection,
    "polygon_to_point": exec_polygon_to_point,
    "kml_export": exec_kml_export,
    "create_feature_class": exec_create_feature_class,
    "start_editing": exec_start_editing,
    "add_feature": exec_add_feature,
    "add_field": exec_add_field,
    "calculate_field": exec_calculate_field,
    "export_to_excel": exec_export_to_excel,
    "set_symbology": exec_set_symbology,
    "set_label": exec_set_label,
    "definition_query": exec_definition_query,
    "calibrate_raster": exec_calibrate_raster,
    "export_layout": exec_export_layout,
    "set_legend": exec_set_legend,
    "set_north_arrow": exec_set_north_arrow,
    "set_scale_bar": exec_set_scale_bar,
    **_AGENT_EXECUTORS,
}


def get_executor(node_type: str) -> ExecuteFn | None:
    return NODE_EXECUTORS.get(node_type)


def is_runnable(node_type: str) -> bool:
    return node_type in NODE_EXECUTORS
