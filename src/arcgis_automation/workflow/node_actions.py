# -*- coding: utf-8 -*-
"""工作流節點的 action 派發實作（從 nodes.py 拆出維持 300 行上限）。

內容：各 action 的 exec_* 委派器、通用執行器 _run_action、輸出路徑穿越
檢查 _is_safe_output_path，以及 export_layout 的客製流程。nodes.py 只留
執行器登錄表（NODE_EXECUTORS）與公開入口（get_executor／is_runnable），
並從本模組取用這些名字——既有 importer 與測試零修改。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

Result = dict[str, Any]

# 工作流節點 schema（node_types.py 的 params_schema，也是 GUI 動態表單的來源）
# 與 adapter change_spec 的參數名不一致：
#   clip:         節點 input_layer/clip_layer      → adapter input_features/clip_features
#   intersection: 節點 input_layer/intersect_layer → adapter input_features/join_features
# 節點名是 GUI 表單的來源，因此走工作流鏈的這兩個動作一律在 adapter 端
# `KeyError: 'input_features'`（2026-10-16 真機實證，SPEC §5 S3 固定驗收
# 工作流 add_layer → buffer → clip → export_layout 跑到 clip 就整鏈失敗）。
# buffer 的 input_layer 兩邊一致，故只為 clip/intersection 建立別名表。
# 在此單點正規化，兩種命名都通；呼叫端傳舊名也不會被改壞。
_ACTION_PARAM_ALIASES = {
    "clip": {"input_layer": "input_features", "clip_layer": "clip_features"},
    "intersection": {"input_layer": "input_features",
                     "intersect_layer": "join_features"},
}


def _normalize_action_params(action: str, change_spec: dict[str, Any]) -> None:
    """把工作流節點 schema 的參數名正規化成 adapter 期望的名字（就地修改）。

    只在「別名存在且正式名不存在」時搬移，兩種命名都不會互相覆寫。
    """
    for alias, canonical in _ACTION_PARAM_ALIASES.get(action, {}).items():
        if alias in change_spec and canonical not in change_spec:
            change_spec[canonical] = change_spec.pop(alias)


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

    # KF-030：把節點 schema 的參數名正規化成 adapter 期望的名字。
    _normalize_action_params(action, change_spec)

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
