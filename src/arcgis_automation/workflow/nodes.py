# -*- coding: utf-8 -*-
"""工作流節點執行器：每個支援的 action 都有一個對應的執行函數。

每個執行函數都接收 (change_spec, mcp_tools, project_path) 並回傳執行結果 dict。
plan_operations 節點會調用 LLMClient.plan_operations()。
read_state 節點會調用 mcp_tools.read_state()。
其他節點會封裝成 change_spec 後透過 mcp_tools.propose_change → confirm_commit 執行。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


from arcgis_automation.workflow.agents import AGENT_EXECUTORS as _AGENT_EXECUTORS

ExecuteFn = Callable[[dict[str, Any], Any, str], dict[str, Any]]

Result = dict[str, Any]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def exec_plan_operations(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    """LLM 節點：把需求文字轉成 change_spec 串列。"""
    text = spec.get("requirement_text", "")
    if not text:
        return {"success": False, "error": "requirement_text 為空"}
    state = mcp_tools.read_state(project_path)
    operations = mcp_tools.llm_client.plan_operations(
        {"requirement_text": text}, state
    )
    return {"success": True, "operations": operations, "count": len(operations)}


def exec_read_state(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    """讀取節點：取得目前地圖狀態。"""
    state = mcp_tools.read_state(project_path)
    return {"success": True, "state": state}


def exec_add_layer(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("add_layer", spec, mcp_tools, project_path)


def exec_add_xy_table(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("add_xy_table", spec, mcp_tools, project_path)


def exec_buffer(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("buffer", spec, mcp_tools, project_path)


def exec_clip(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("clip", spec, mcp_tools, project_path)


def exec_intersection(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("intersection", spec, mcp_tools, project_path)


def exec_polygon_to_point(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("polygon_to_point", spec, mcp_tools, project_path)


def exec_kml_export(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("kml_export", spec, mcp_tools, project_path)


def exec_create_feature_class(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("create_feature_class", spec, mcp_tools, project_path)


def exec_start_editing(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("start_editing", spec, mcp_tools, project_path)


def exec_add_feature(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("add_feature", spec, mcp_tools, project_path)


def exec_add_field(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("add_field", spec, mcp_tools, project_path)


def exec_calculate_field(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("calculate_field", spec, mcp_tools, project_path)


def exec_export_to_excel(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("export_to_excel", spec, mcp_tools, project_path)


def exec_set_symbology(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("set_symbology", spec, mcp_tools, project_path)


def exec_set_label(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("set_label", spec, mcp_tools, project_path)


def exec_definition_query(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("definition_query", spec, mcp_tools, project_path)


def exec_calibrate_raster(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("calibrate_raster", spec, mcp_tools, project_path)


def _is_safe_output_path(output_path: str, project_path: str) -> bool:
    """檢查 output_path 不含路徑穿越序列，且解析後仍在 project_path 同目錄或子目錄內。"""
    if not output_path or not project_path:
        return False
    # 第一層：拒絕原始字串中含 .. 路徑元件（無論 / 或 \）
    normalized = output_path.replace("\\", "/")
    if ".." in normalized.split("/"):
        return False
    # 第二層：確保解析後的絕對路徑未逃出 project_path 所在目錄
    try:
        anchor = os.path.dirname(os.path.realpath(project_path)) or os.path.realpath(project_path)
        resolved_output = os.path.realpath(output_path)
        if os.path.splitdrive(resolved_output)[0] != os.path.splitdrive(anchor)[0]:
            return False
        common = os.path.commonpath([resolved_output, anchor])
        return common == anchor
    except ValueError:
        return False


def exec_export_layout(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    output_path = spec.get("output_path")
    if not output_path:
        return {"success": False, "error": "output_path 為必填"}
    if not _is_safe_output_path(output_path, project_path):
        return {"success": False, "error": "output_path 含有非法路徑穿越字元"}
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    change_spec = {"action": "export_layout", "output_path": output_path}
    proposed = mcp_tools.propose_change(project_path, change_spec)
    if not proposed.get("change_token"):
        return {"success": False, "error": proposed.get("diff_summary", "propose 失敗")}
    if getattr(mcp_tools, "workflow_preview_only", False) is True:
        return {
            "success": True,
            "preview_only": True,
            "preview": proposed,
            "change_token": proposed["change_token"],
        }
    result = mcp_tools.confirm_commit(project_path, proposed["change_token"])
    return {"success": result.get("success", False), "result": result}


def exec_set_legend(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("set_legend", spec, mcp_tools, project_path)


def exec_set_north_arrow(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("set_north_arrow", spec, mcp_tools, project_path)


def exec_set_scale_bar(
    spec: dict[str, Any], mcp_tools: Any, project_path: str
) -> Result:
    return _run_action("set_scale_bar", spec, mcp_tools, project_path)


def _run_action(
    action: str,
    spec: dict[str, Any],
    mcp_tools: Any,
    project_path: str,
) -> Result:
    """通用節點執行：封裝成 change_spec → propose → commit。

    2026-09-20 code review 抓到：只有 exec_export_layout 對 output_path 做了
    _is_safe_output_path 路徑穿越檢查，但 buffer/clip/intersection/
    polygon_to_point/kml_export/create_feature_class/export_to_excel 這七個
    action 全部也吃 output_path、透過同一個 /api/workflow/run 入口被呼叫，
    卻完全沒檢查——跟先前 WorkflowStore.save() 那個路徑穿越漏洞同一類，只是
    另一條沒被覆蓋到的路徑。這裡統一補上，覆蓋所有帶 output_path 的 action。
    """
    change_spec = {"action": action, **spec}
    # 移除內部控制欄位（不外洩給 adapter）
    for k in ("id", "type", "node_id"):
        change_spec.pop(k, None)

    output_path = change_spec.get("output_path")
    if output_path and not _is_safe_output_path(output_path, project_path):
        return {"success": False, "error": "output_path 含有非法路徑穿越字元"}

    proposed = mcp_tools.propose_change(project_path, change_spec)
    if not proposed.get("change_token"):
        return {
            "success": False,
            "error": proposed.get("diff_summary", "propose 失敗"),
            "unsupported_options": proposed.get("unsupported_options", []),
        }

    # 真實工作流節點只能產生預覽；正式提交必須由 Application Service
    # 重新驗證 request digest 並收到 HumanApproval。這個旗標由 job scope
    # 提供，避免以「呼叫端自律」作為安全邊界。
    if getattr(mcp_tools, "workflow_preview_only", False) is True:
        return {
            "success": True,
            "preview_only": True,
            "preview": proposed,
            "change_token": proposed["change_token"],
        }

    result = mcp_tools.confirm_commit(project_path, proposed["change_token"])
    return {
        "success": result.get("success", False),
        "result": result,
        "change_token": proposed["change_token"],
    }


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
