"""MCP workflow tool：建立 job 並保存 agent audit。"""
from __future__ import annotations

import os
from typing import Any, Callable

from arcgis_automation import jobs_store
from arcgis_automation.composition_root import build_mcp_tools
from arcgis_automation.engine_router import detect_environment
from arcgis_automation.workflow.executor import execute_workflow
from arcgis_automation.workflow.models import Workflow


def run_workflow(project_path: str, workflow: dict[str, Any], *, file_exists: Callable[[str], bool] = os.path.isfile) -> dict[str, Any]:
    if not file_exists(project_path):
        return {"status": "error", "error": {"type": "FileNotFoundError", "message": "找不到檔案：{}".format(project_path)}}
    try:
        parsed = Workflow.from_dict(workflow)
    except (KeyError, TypeError, ValueError) as exc:
        return {"status": "error", "error": {"type": type(exc).__name__, "message": str(exc)}}
    store = jobs_store.open_or_restore()
    env = detect_environment()
    job_id = store.create_job(project_path, env.adapter_used, {})
    tools = build_mcp_tools(store=store, detect_environment=lambda: env)
    result = execute_workflow(parsed, tools.for_job(job_id), project_path,
                              audit_callback=lambda audit: store.record_agent_audit(job_id, audit))
    return {"status": "ok", "job_id": job_id, "success": result.all_succeeded,
            "success_count": result.success_count, "failure_count": result.failure_count,
            "steps": result.step_results, "agent_audits": store.get_agent_audits(job_id)}
