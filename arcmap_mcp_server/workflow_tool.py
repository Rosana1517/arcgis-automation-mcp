"""MCP workflow tool：建立 job 並保存 agent audit。"""
from __future__ import annotations

import os
from typing import Any, Callable

from arcgis_automation import jobs_store
from arcgis_automation.composition_root import build_mcp_tools
from arcgis_automation.engine_router import AdapterNotFoundError, detect_environment
from arcgis_automation.engine_selection import select_engine
from arcgis_automation.workflow.models import Workflow
# 走 run_guard 而不是直接呼叫 executor：MCP 是 GUI／workflow server 之外的第三個
# 執行入口，直接呼叫 executor 會繞過 §24 的 per-project 鎖，兩邊同時寫同一個專案
# 一樣會撞 schema lock。run_guard 只多一層鎖，其餘參數與回傳值完全相同。
from arcgis_automation.workflow.run_guard import execute_workflow


def _cached_detect():
    """探測一次就快取（ArcMap 冷探測十餘秒）；找不到 ArcGIS 時記 None 並照拋。

    雙棲（L1 矩陣 (b) 工作流 × QGIS）：這台機器 ArcGIS 授權壞掉時，偵測會拋
    AdapterNotFoundError——過去整支 run_workflow 直接失敗，.qgs 專案因此完全
    沒有工作流入口。改成「ArcGIS 沒有也能跑 QGIS」，與 build_mcp_tools 的
    容錯語義一致（它本來就 catch 這個例外後只登記 QGIS）。
    """
    cache: dict[str, Any] = {}

    def _detect():
        if "env" not in cache:
            try:
                cache["env"] = detect_environment()
            except AdapterNotFoundError:
                cache["env"] = None
        if cache["env"] is None:
            raise AdapterNotFoundError("此機器找不到可用的 ArcGIS 引擎")
        return cache["env"]

    return _detect


def run_workflow(project_path: str, workflow: dict[str, Any], *,
                 file_exists: Callable[[str], bool] = os.path.isfile) -> dict[str, Any]:
    if not file_exists(project_path):
        return {"status": "error", "error": {"type": "FileNotFoundError",
                                             "message": "找不到檔案：{}".format(project_path)}}
    try:
        parsed = Workflow.from_dict(workflow)
    except (KeyError, TypeError, ValueError) as exc:
        return {"status": "error", "error": {"type": type(exc).__name__, "message": str(exc)}}
    store = jobs_store.open_or_restore()
    detect = _cached_detect()
    # job 的引擎由專案副檔名決定（.qgs→qgis、.mxd→arcpy 家族），不再一律
    # 用「偵測到的 ArcGIS adapter」——那會讓 .qgs 專案被派給 ArcGIS 適配器。
    adapter_used = select_engine(project_path, detect_environment=detect)
    job_id = store.create_job(project_path, adapter_used, {})
    tools = build_mcp_tools(store=store, detect_environment=detect)
    result = execute_workflow(parsed, tools.for_job(job_id), project_path,
                              audit_callback=lambda audit: store.record_agent_audit(job_id, audit))
    return {"status": "ok", "job_id": job_id, "success": result.all_succeeded,
            "success_count": result.success_count, "failure_count": result.failure_count,
            "steps": result.step_results, "agent_audits": store.get_agent_audits(job_id)}
