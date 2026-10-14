"""workflow_server.py 的 /api/workflow/run 與 /api/workflow/run-node 端點。

從 workflow_server.py 拆出維持 300 行上限。register_run_routes(app, token_decorator)
用主伺服器同一份 _token_required 認證裝飾器註冊這兩個路由，行為與原本內嵌時
完全一致。這兩個端點只用區域變數與懶載入，不讀取 workflow_server 的模組全域。
"""
from __future__ import annotations

import os

from flask import jsonify, request

from arcgis_automation.workflow.models import Workflow, WorkflowNode


def register_run_routes(app, token_decorator, host_module):
    """註冊 /api/workflow/run 與 /api/workflow/run-node，回傳兩個 view 函式供重匯出。

    host_module 是主伺服器 workflow_server 模組本身：execute_workflow 一律透過
    它的模組全域查找後呼叫，讓呼叫端（含測試）patch workflow_server.execute_workflow
    的行為與端點內嵌在主模組時完全一致。
    """

    def _execute_workflow(wf, workflow_mcp, execution_project, audit_callback=None):
        return getattr(host_module, "execute_workflow")(
            wf, workflow_mcp, execution_project, audit_callback=audit_callback
        )

    @app.route("/api/workflow/run", methods=["POST"])
    @token_decorator
    def run_workflow():
        data = request.get_json(silent=True) or {}
        try:
            wf = Workflow.from_dict(data.get("workflow", {}))
        except (KeyError, TypeError) as exc:
            return jsonify({"ok": False, "error": f"工作流資料不完整：{exc}"}), 400
        project_path = data.get("project_path", "")
        if not project_path:
            return jsonify({"ok": False, "error": "缺少 project_path"}), 400

        # 使用真實 ArcGIS 環境：設定 ARCGIS_USE_REAL_MCP=1 後，自動載入 composition_root 組裝真正的 MCPTools
        # 否則使用 fake_mcp（適合測試與無 ArcGIS 環境的開發階段）
        if os.environ.get("ARCGIS_USE_REAL_MCP", "").strip().lower() in ("1", "true", "yes"):
            from arcgis_automation.composition_root import build_mcp_tools
            from arcgis_automation import jobs_store
            from arcgis_automation import engine_router
            store = jobs_store.open_or_restore()
            real_mcp = build_mcp_tools(store=store)
            env = engine_router.detect_environment()
            job_id = store.create_job(project_path, env.adapter_used, {})
            # 工作識別碼只用於固定審計與 MCP job scope；ArcMap executor 必須收到實際 .mxd 路徑。
            workflow_mcp = real_mcp.for_job(job_id)
            execution_project = project_path
        else:
            from unittest import mock
            real_mcp = mock.Mock()
            real_mcp.read_state.return_value = {"layers": [], "supported_actions": []}
            real_mcp.propose_change.return_value = {"change_token": "test-token", "preview_path": None, "diff_summary": "test"}
            real_mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}
            real_mcp._is_mock = True
            real_mcp.llm_client = mock.Mock()
            real_mcp.llm_client.chat_json.return_value = {"issues": [], "findings": []}
            store = None
            workflow_mcp = real_mcp
            execution_project = project_path

        audit_callback = (lambda audit: store.record_agent_audit(job_id, audit)) if store is not None else None
        result = _execute_workflow(wf, workflow_mcp, execution_project, audit_callback=audit_callback)
        return jsonify({
            "ok": True,
            "success": result.all_succeeded,
            "success_count": result.success_count,
            "failure_count": result.failure_count,
            "job_id": job_id if store is not None else None,
            "agent_audits": store.get_agent_audits(job_id) if store is not None else [],
            "steps": [
                {
                    "node_id": s["node_id"],
                    "type": s["type"],
                    "label": s.get("label", ""),
                    "success": s.get("success", False),
                    "error": s.get("error", ""),
                    "skipped": s.get("skipped", False),
                    # preview-only 工作流必須把 token 與摘要交回呼叫端，
                    # 由 Application Service 的 commit endpoint 接受人工批准。
                    "preview_only": s.get("result", {}).get("preview_only", False),
                    "preview": s.get("result", {}).get("preview"),
                }
                for s in result.step_results
            ],
        })

    @app.route("/api/workflow/run-node", methods=["POST"])
    @token_decorator
    def run_single_node():
        data = request.get_json(silent=True) or {}
        try:
            node = WorkflowNode.from_dict(data.get("node", {}))
        except (KeyError, TypeError) as exc:
            return jsonify({"ok": False, "error": f"節點資料不完整：{exc}"}), 400
        project_path = data.get("project_path", "")
        if not project_path:
            return jsonify({"ok": False, "error": "缺少 project_path"}), 400

        if os.environ.get("ARCGIS_USE_REAL_MCP", "").strip().lower() in ("1", "true", "yes"):
            from arcgis_automation.composition_root import build_mcp_tools
            from arcgis_automation import engine_router, jobs_store
            real_mcp = build_mcp_tools()
            store = jobs_store.open_or_restore()
            env = engine_router.detect_environment()
            job_id = store.create_job(project_path, env.adapter_used, {})
            # 真實工作流節點只能產生預覽；提交必須由 Application Service
            # 收到人工批准後處理。這裡使用 job scope 以阻擋節點直接 commit。
            real_mcp = real_mcp.for_job(job_id)
        else:
            from unittest import mock
            real_mcp = mock.Mock()
            real_mcp.read_state.return_value = {"layers": [], "supported_actions": []}
            real_mcp.propose_change.return_value = {"change_token": "test-token", "preview_path": None, "diff_summary": "test"}
            real_mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}
            store = None
            job_id = None

        from arcgis_automation.workflow.executor import execute_single_node
        result = execute_single_node(node, real_mcp, project_path)
        return jsonify({
            "ok": True,
            "success": result.get("success", False),
            "node_id": result.get("node_id"),
            "label": result.get("label", ""),
            "error": result.get("error", ""),
            "preview_only": result.get("result", {}).get("preview_only", False),
            "preview": result.get("result", {}).get("preview"),
        })

    return run_workflow, run_single_node
