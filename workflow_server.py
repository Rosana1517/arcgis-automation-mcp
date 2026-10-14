# -*- coding: utf-8 -*-
"""工作流 API 伺服器（Flask）：提供工作流編輯器的後端。

啟動方式：
    python workflow_server.py

預設監聽 http://localhost:5555
可透過 ARCGIS_WORKFLOW_DIR 環境變數指定儲存目錄。
可透過 ARCGIS_API_TOKEN 環境變數啟用簡單 token 認證（搭配 X-API-Token 標頭）。
可透過 ARCGIS_USE_REAL_MCP=1 切換到真實 ArcGIS 環境（而非 mock）。
"""
from __future__ import annotations

import argparse
import functools
import os
import sys
from pathlib import Path

# 讓 src/ 可被匯入
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from flask import Flask, jsonify, request, send_from_directory

from arcgis_automation.application_service import (
    ApplicationService,
    HumanApproval,
)
from arcgis_automation.contracts import CapabilityProfile, ToolRequest
from arcgis_automation.tool_registry import ToolRegistry
from arcgis_automation.workflow.models import Workflow, WorkflowNode
from arcgis_automation.workflow.executor import execute_workflow, validate_workflow_dag
from arcgis_automation.workflow.presets import get_builtin_workflows
from arcgis_automation.workflow.store import WorkflowStore

# ⚠️ 2026-09-20 code review 抓到：static_folder="." 曾把整個專案根目錄當成
# 靜態檔案伺服目錄，且完全不受 _token_required 保護——GET /.env、
# GET /src/arcgis_automation/licensing.py 這類路徑會直接 200 回傳檔案內容
# （已用 Flask test_client 實測重現：/.env 回傳 516 bytes 的 LLM API 金鑰）。
# licensing.py 洩漏尤其嚴重——授權驗證的 HMAC 金鑰邏輯直接曝光，等於授權機制
# 形同虛設。修法：不設 static_folder（Flask 不會自動註冊任何靜態檔案路由），
# index() 改成明確只讀這支腳本同目錄下的 workflow_editor.html 這一個檔案。
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB 請求體上限
store = WorkflowStore()
_APP_DIR = Path(__file__).resolve().parent

# ── Token 認證（可選）──────────────────────────────────────────────────────────
_REQUIRED_TOKEN = os.environ.get("ARCGIS_API_TOKEN", "").strip()


def _token_required(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        if not _REQUIRED_TOKEN:
            return f(*args, **kwargs)
        token = request.headers.get("X-API-Token", "").strip()
        if token != _REQUIRED_TOKEN:
            return jsonify({"ok": False, "error": "無效或遺漏 API Token"}), 401
        return f(*args, **kwargs)
    return wrapper


# ── 健康檢查 ──────────────────────────────────────────────────────────────────
@app.route("/health")
def health_check():
    return jsonify({"ok": True, "status": "healthy"})


# ── API 端點 ──────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    # send_from_directory 對目錄外（../）路徑有內建防護，但這裡只服務這一個
    # 固定檔名，不接受任何呼叫端輸入，本身不構成路徑穿越風險。
    return send_from_directory(str(_APP_DIR), "workflow_editor.html")


@app.route("/api/workflow/list", methods=["GET"])
@_token_required
def list_workflows():
    workflows = store.list_all()
    return jsonify({"ok": True, "workflows": [{"id": w.id, "name": w.name,
                                                  "updated_at": w.updated_at} for w in workflows]})


@app.route("/api/workflow/save", methods=["POST"])
@_token_required
def save_workflow():
    data = request.get_json(silent=True) or {}
    wf_data = data.get("workflow", {})
    try:
        wf = Workflow.from_dict(wf_data)
    except (KeyError, TypeError) as exc:
        return jsonify({"ok": False, "error": f"工作流資料不完整：{exc}"}), 400
    try:
        saved = store.save(wf)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "id": saved.id, "name": saved.name})


@app.route("/api/workflow/load/<workflow_id>", methods=["GET"])
@_token_required
def load_workflow(workflow_id):
    wf = store.load(workflow_id)
    if wf is None:
        return jsonify({"ok": False, "error": "工作流不存在"}), 404
    return jsonify({"ok": True, "workflow": wf.to_dict()})


@app.route("/api/workflow/delete/<workflow_id>", methods=["DELETE"])
@_token_required
def delete_workflow(workflow_id):
    ok = store.delete(workflow_id)
    if not ok:
        return jsonify({"ok": False, "error": "工作流不存在"}), 404
    return jsonify({"ok": True, "name": workflow_id})


@app.route("/api/workflow/validate", methods=["POST"])
@_token_required
def validate_workflow():
    data = request.get_json(silent=True) or {}
    try:
        wf = Workflow.from_dict(data.get("workflow", {}))
    except (KeyError, TypeError) as exc:
        return jsonify({"ok": False, "error": f"工作流資料不完整：{exc}"}), 400
    cycles = validate_workflow_dag(wf)
    return jsonify({
        "ok": True,
        "has_cycle": len(cycles) > 0,
        "cycle": cycles[0] if cycles else None,
        "node_count": len(wf.nodes),
        "edge_count": len(wf.edges),
    })


def _build_application_service(project_path: str):
    """建立單次 API 呼叫使用的 Application Service。

    真實環境才會呼叫 environment detector；本函式不執行 ArcPy，
    直到 preview／commit 端點明確進入既有 MCP adapter。
    """
    from arcgis_automation.composition_root import build_mcp_tools
    from arcgis_automation import engine_router, jobs_store

    store = jobs_store.open_or_restore()
    env = engine_router.detect_environment()
    job_id = store.create_job(project_path, env.adapter_used, {})
    mcp_tools = build_mcp_tools(store=store, detect_environment=lambda: env)
    backend = "arcmap" if env.adapter_used == "arcpy_legacy" else "arcgis_pro"
    profile = CapabilityProfile(
        backend=backend,
        product="ArcGIS Desktop" if backend == "arcmap" else "ArcGIS Pro",
        version="unknown",
        runtime_type=backend,
        python_executable=env.python_exe,
        status="ready",
        arcpy_available=True,
        evidence_level="real_machine",
    )
    return job_id, ApplicationService(mcp_tools, ToolRegistry(), profile)


@app.route("/api/tool/preview", methods=["POST"])
@_token_required
def preview_tool():
    """提出受控工具預覽；此端點不提交 ArcGIS 變更。"""
    data = request.get_json(silent=True) or {}
    project_path = data.get("project_path", "")
    tool = data.get("tool", "")
    arguments = data.get("arguments", {})
    request_id = data.get("request_id", "")
    if not project_path or not tool or not isinstance(arguments, dict) or not request_id:
        return jsonify({"ok": False, "error": "project_path、tool、arguments、request_id 為必填"}), 400
    try:
        job_id, service = _build_application_service(project_path)
        preview = service.preview_tool(job_id, ToolRequest(tool, arguments, request_id))
    except Exception as exc:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "job_id": job_id, "preview": preview.to_dict()})


@app.route("/api/tool/commit", methods=["POST"])
@_token_required
def commit_tool():
    """提交已預覽的工具；必須附帶人工批准資料。"""
    data = request.get_json(silent=True) or {}
    project_path = data.get("project_path", "")
    preview_data = data.get("preview", {})
    request_data = data.get("request", {})
    approval_data = data.get("approval", {})
    required_preview = ("job_id", "request_id", "tool", "preview_token", "request_digest")
    if not project_path or any(not preview_data.get(key) for key in required_preview):
        return jsonify({"ok": False, "error": "缺少完整 preview 資料"}), 400
    try:
        job_id, service = _build_application_service(project_path)
        # 使用預覽本身的 job_id；此請求只重建 service，不替換既有 pending change。
        service._mcp_tools._store.get_job(preview_data["job_id"])
        request_model = ToolRequest(
            request_data["tool"], request_data.get("arguments", {}), request_data["request_id"]
        )
        from arcgis_automation.application_service import PreviewRecord
        preview = PreviewRecord(
            job_id=preview_data["job_id"],
            request_id=preview_data["request_id"],
            tool=preview_data["tool"],
            preview_token=preview_data["preview_token"],
            request_digest=preview_data["request_digest"],
            preview_path=preview_data.get("preview_path"),
            diff_summary=preview_data.get("diff_summary", ""),
        )
        approval = HumanApproval(
            bool(approval_data.get("approved")),
            str(approval_data.get("approved_by", "")),
            str(approval_data.get("preview_token", "")),
            str(approval_data.get("request_digest", "")),
        )
        result = service.commit_tool(request_model, preview, approval)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "result": result})


@app.route("/api/workflow/run", methods=["POST"])
@_token_required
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
    result = execute_workflow(wf, workflow_mcp, execution_project, audit_callback=audit_callback)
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
@_token_required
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


@app.route("/api/workflow/builtins", methods=["GET"])
@_token_required
def builtin_workflows():
    return jsonify({"ok": True, "workflows": [w.to_dict() for w in get_builtin_workflows()]})


def main():
    parser = argparse.ArgumentParser(description="ArcGIS 工作流編輯器伺服器")
    parser.add_argument("--port", type=int, default=5555, help="監聽埠號（預設 5555）")
    parser.add_argument("--host", default="127.0.0.1", help="監聽位址（預設 127.0.0.1）")
    args = parser.parse_args()

    print(f"ArcGIS 工作流編輯器 → http://{args.host}:{args.port}")
    print(f"工作流儲存目錄：{store._base_dir}")
    print("按 Ctrl+C 停止")
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
