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

from arcgis_automation.workflow.models import Workflow, WorkflowNode, WorkflowEdge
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
        real_mcp = build_mcp_tools()
    else:
        from unittest import mock
        real_mcp = mock.Mock()
        real_mcp.read_state.return_value = {"layers": [], "supported_actions": []}
        real_mcp.propose_change.return_value = {"change_token": "test-token", "preview_path": None, "diff_summary": "test"}
        real_mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}

    result = execute_workflow(wf, real_mcp, project_path)
    return jsonify({
        "ok": True,
        "success": result.all_succeeded,
        "success_count": result.success_count,
        "failure_count": result.failure_count,
        "steps": [
            {
                "node_id": s["node_id"],
                "type": s["type"],
                "label": s.get("label", ""),
                "success": s.get("success", False),
                "error": s.get("error", ""),
                "skipped": s.get("skipped", False),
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
        real_mcp = build_mcp_tools()
    else:
        from unittest import mock
        real_mcp = mock.Mock()
        real_mcp.read_state.return_value = {"layers": [], "supported_actions": []}
        real_mcp.propose_change.return_value = {"change_token": "test-token", "preview_path": None, "diff_summary": "test"}
        real_mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}

    from arcgis_automation.workflow.executor import execute_single_node
    result = execute_single_node(node, real_mcp, project_path)
    return jsonify({
        "ok": True,
        "success": result.get("success", False),
        "node_id": result.get("node_id"),
        "label": result.get("label", ""),
        "error": result.get("error", ""),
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
