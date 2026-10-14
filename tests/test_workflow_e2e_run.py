# -*- coding: utf-8 -*-
"""工作流執行器與 Flask API 路由通路測試。

涵蓋：順序執行、disabled 節點跳過、未知節點失敗、完整 API 八個 endpoint。
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from unittest import mock


import workflow_server as ws
from arcgis_automation.workflow.executor import execute_workflow
from arcgis_automation.workflow.models import (
    Workflow, WorkflowNode, WorkflowEdge, NodePosition,
)
from arcgis_automation.workflow.store import WorkflowStore


def _fake_mcp():
    mcp = mock.Mock()
    mcp.read_state.return_value = {"layers": [], "supported_actions": []}
    mcp.propose_change.return_value = {"change_token": "t", "preview_path": None, "diff_summary": ""}
    mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}
    return mcp


def _make_wf(wf_id: str = "test") -> Workflow:
    nodes = [
        WorkflowNode(id="n_read", type="read_state", label="讀取狀態", params={},
                     position=NodePosition(x=50, y=50)),
        WorkflowNode(id="n_add", type="add_layer", label="加入圖層",
                     params={"path": "C:\\test\\roads.shp"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出 PDF",
                     params={"output_path": "C:\\test\\out.pdf"},
                     position=NodePosition(x=50, y=350)),
    ]
    edges = [
        WorkflowEdge(id="e1", source="n_read", target="n_add"),
        WorkflowEdge(id="e2", source="n_add", target="n_export"),
    ]
    return Workflow(id=wf_id, name="E2E 測試工作流", description="",
                    nodes=nodes, edges=edges, version=1)


class TestExecuteWorkflow:
    def test_sequential_success(self):
        mcp = _fake_mcp()
        result = execute_workflow(_make_wf(), mcp, "C:\\test.mxd")
        assert result.all_succeeded is True
        assert result.success_count == 3
        assert result.failure_count == 0

    def test_skip_disabled_node(self):
        nodes = [
            WorkflowNode(id="n1", type="read_state", label="Read", params={},
                         position=NodePosition(x=0, y=0)),
            WorkflowNode(id="n2", type="add_layer", label="Add (disabled)", params={},
                         position=NodePosition(x=0, y=100), enabled=False),
            WorkflowNode(id="n3", type="export_layout", label="Export",
                         params={"output_path": "C:\\test\\out.pdf"},
                         position=NodePosition(x=0, y=200)),
        ]
        edges = [
            WorkflowEdge(id="e1", source="n1", target="n2"),
            WorkflowEdge(id="e2", source="n2", target="n3"),
        ]
        wf = Workflow(id="skip_test", name="Skip Test", description="",
                      nodes=nodes, edges=edges, version=1)
        result = execute_workflow(wf, _fake_mcp(), "C:\\test.mxd")
        skipped = [s for s in result.step_results if s.get("skipped")]
        assert len(skipped) == 1
        assert skipped[0]["node_id"] == "n2"
        n3 = next(s for s in result.step_results if s["node_id"] == "n3")
        assert n3["success"] is True

    def test_unknown_node_type_fails_gracefully(self):
        nodes = [WorkflowNode(id="n_bad", type="nonexistent_node", label="Bad",
                              params={}, position=NodePosition(x=0, y=0))]
        wf = Workflow(id="bad_wf", name="Bad", description="",
                      nodes=nodes, edges=[], version=1)
        result = execute_workflow(wf, _fake_mcp(), "C:\\test.mxd")
        assert result.all_succeeded is False
        assert result.failure_count >= 1


class TestDAGValidation:
    def test_valid_linear(self):
        assert ws.validate_workflow_dag(_make_wf()) == []

    def test_cycle_detected(self):
        nodes = [
            WorkflowNode(id="a", type="read_state", label="A", params={},
                         position=NodePosition(x=0, y=0)),
            WorkflowNode(id="b", type="add_layer", label="B", params={},
                         position=NodePosition(x=0, y=100)),
        ]
        edges = [
            WorkflowEdge(id="e1", source="a", target="b"),
            WorkflowEdge(id="e2", source="b", target="a"),
        ]
        wf = Workflow(id="cycle_wf", name="Cycle Test", description="",
                      nodes=nodes, edges=edges, version=1)
        cycles = ws.validate_workflow_dag(wf)
        assert len(cycles) > 0
        assert "a" in cycles[0] and "b" in cycles[0]

    def test_empty_workflow_no_cycle(self):
        wf = Workflow(id="empty", name="Empty", description="",
                      nodes=[], edges=[], version=1)
        assert ws.validate_workflow_dag(wf) == []


class TestWorkflowAPIRoutes:
    def setup_method(self):
        # mkdtemp 唯一目錄：舊寫法固定 %TEMP%/arcgis_wf_test，並發 pytest
        # session 會互相摧毀（KF-019：teardown rmtree 誤刪同路徑目錄）
        self._store_dir = Path(tempfile.mkdtemp(prefix="arcgis_wf_test_"))
        ws.store = WorkflowStore(base_dir=self._store_dir)
        self.client = ws.app.test_client()

    def teardown_method(self):
        if self._store_dir.exists():
            shutil.rmtree(self._store_dir, ignore_errors=True)

    def test_save_and_load_roundtrip(self):
        resp = self.client.post("/api/workflow/save", json={"workflow": _make_wf("api_rt").to_dict()})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True and data["id"] == "api_rt"
        load_resp = self.client.get("/api/workflow/load/api_rt")
        loaded = load_resp.get_json()
        assert loaded["ok"] is True and len(loaded["workflow"]["nodes"]) == 3

    def test_validate_valid_workflow(self):
        resp = self.client.post("/api/workflow/validate", json={"workflow": _make_wf().to_dict()})
        data = resp.get_json()
        assert data["has_cycle"] is False and data["node_count"] == 3

    def test_validate_cyclic_workflow(self):
        nodes = [
            WorkflowNode(id="a", type="read_state", label="A", params={},
                         position=NodePosition(x=0, y=0)),
            WorkflowNode(id="b", type="add_layer", label="B", params={},
                         position=NodePosition(x=0, y=100)),
        ]
        edges = [WorkflowEdge(id="e1", source="a", target="b"),
                 WorkflowEdge(id="e2", source="b", target="a")]
        wf = Workflow(id="cycle_api", name="Cycle", description="", nodes=nodes, edges=edges, version=1)
        resp = self.client.post("/api/workflow/validate", json={"workflow": wf.to_dict()})
        assert resp.get_json()["has_cycle"] is True

    def test_run_workflow(self):
        resp = self.client.post("/api/workflow/run",
                                json={"workflow": _make_wf().to_dict(), "project_path": "C:\\test.mxd"})
        data = resp.get_json()
        assert data["ok"] and data["success"] and data["success_count"] == 3

    def test_mock_workflow_does_not_create_job_or_agent_audit(self):
        agent_wf = Workflow(
            id="mock_agent", name="Mock Agent", description="", version=1,
            nodes=[WorkflowNode(id="security", type="security_audit", label="Security",
                                params={}, position=NodePosition(x=0, y=0))], edges=[])
        resp = self.client.post("/api/workflow/run", json={
            "workflow": agent_wf.to_dict(), "project_path": "C:\\demo.mxd"})
        data = resp.get_json()
        assert data["ok"] is True
        assert data["job_id"] is None
        assert data["agent_audits"] == []
        assert data["success"] is True

    def test_real_run_persists_agent_audit_by_job(self, monkeypatch, tmp_path):
        """真實分支建立 job，且 agent callback 寫入可還原的 audit。"""
        from arcgis_automation import jobs_store
        from arcgis_automation.engine_router import DetectedEnvironment
        from arcgis_automation.workflow.executor import WorkflowExecutionResult

        monkeypatch.setenv("ARCGIS_USE_REAL_MCP", "1")
        monkeypatch.setenv("ARCGIS_JOBS_DB", str(tmp_path / "jobs.db"))
        fake_mcp = _fake_mcp()

        def fake_execute(wf, mcp, project, *, audit_callback=None):
            assert project
            audit_callback({"node_id": "security", "role": "Security Engineer",
                            "blocked": False})
            return WorkflowExecutionResult(wf.id, 1, 0, 1,
                                           [{"node_id": "security", "type": "security_audit",
                                             "success": True}])

        with mock.patch("arcgis_automation.composition_root.build_mcp_tools", return_value=fake_mcp), \
             mock.patch("arcgis_automation.engine_router.detect_environment",
                        return_value=DetectedEnvironment(adapter_used="arcpy_legacy",
                                                        python_exe="C:\\Python27\\python.exe")), \
             mock.patch.object(ws, "execute_workflow", side_effect=fake_execute):
            data = self.client.post("/api/workflow/run", json={
                "workflow": _make_wf().to_dict(), "project_path": "C:\\test.mxd",
            }).get_json()

        assert data["job_id"]
        assert data["agent_audits"][0]["role"] == "Security Engineer"
        reopened = jobs_store.JobsStore(tmp_path / "jobs.db")
        assert reopened.get_agent_audits(data["job_id"])[0]["node_id"] == "security"

    def test_run_missing_project_path(self):
        resp = self.client.post("/api/workflow/run", json={"workflow": _make_wf().to_dict()})
        assert resp.status_code == 400

    def test_run_nonexistent_workflow(self):
        resp = self.client.get("/api/workflow/load/nonexistent")
        assert resp.status_code == 404

    def test_delete_workflow(self):
        self.client.post("/api/workflow/save", json={"workflow": _make_wf("del").to_dict()})
        assert self.client.delete("/api/workflow/delete/del").get_json()["ok"] is True
        assert self.client.get("/api/workflow/load/del").status_code == 404

    def test_list_workflows(self):
        self.client.post("/api/workflow/save", json={"workflow": _make_wf("list_1").to_dict()})
        self.client.post("/api/workflow/save", json={"workflow": _make_wf("list_2").to_dict()})
        ids = {w["id"] for w in self.client.get("/api/workflow/list").get_json()["workflows"]}
        assert ids == {"list_1", "list_2"}

    def test_builtin_workflows_endpoint(self):
        data = self.client.get("/api/workflow/builtins").get_json()
        assert data["ok"] is True
        ids = {w["id"] for w in data["workflows"]}
        assert "validated_export" in ids

    def test_run_batch_builtin_workflow(self):
        from arcgis_automation.workflow.presets import get_builtin_workflows
        batch_wf = next(w for w in get_builtin_workflows() if w.id == "batch_buffer_export")
        resp = self.client.post("/api/workflow/run",
                                json={"workflow": batch_wf.to_dict(), "project_path": "C:\\test.mxd"})
        data = resp.get_json()
        assert data["ok"] is True
        steps = data["steps"]
        batch_step = next(s for s in steps if s["type"] == "batch_loop")
        assert batch_step["success"] is True
        assert data["success_count"] >= 4  # read_state + batch + 3×2 sub-nodes
        assert data["failure_count"] == 0
