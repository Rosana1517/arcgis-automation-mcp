# -*- coding: utf-8 -*-
"""工作流執行器測試。"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.workflow.executor import (
    execute_single_node,
    execute_workflow,
    validate_workflow_dag,
)
from arcgis_automation.workflow.models import (
    Workflow,
    WorkflowEdge,
    WorkflowNode,
    NodePosition,
    get_all_supported_actions,
)
from arcgis_automation.workflow.nodes import get_executor, is_runnable


def _make_fake_mcp():
    mcp = mock.Mock()
    mcp.read_state.return_value = {"layers": ["roads", "districts"], "supported_actions": get_all_supported_actions()}
    mcp.propose_change.return_value = {"change_token": "tok-1", "preview_path": None, "diff_summary": "test"}
    mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}
    mcp.llm_client = mock.Mock()
    mcp.llm_client.plan_operations.return_value = []
    return mcp


class TestExecuteSingleNode:
    def test_read_state(self):
        node = WorkflowNode(id="n1", type="read_state")
        mcp = _make_fake_mcp()
        result = execute_single_node(node, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert "state" in result["result"]

    def test_plan_operations(self):
        node = WorkflowNode(id="n1", type="plan_operations", params={"requirement_text": "Buffer roads"})
        mcp = _make_fake_mcp()
        mcp.llm_client.plan_operations.return_value = [{"action": "buffer", "input_layer": "roads"}]
        result = execute_single_node(node, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["result"]["count"] == 1

    def test_plan_operations_empty_text(self):
        node = WorkflowNode(id="n1", type="plan_operations", params={"requirement_text": ""})
        mcp = _make_fake_mcp()
        result = execute_single_node(node, mcp, "C:\\test.mxd")
        assert result["success"] is False
        assert "requirement_text 為空" in result["result"]["error"]

    def test_export_layout(self):
        node = WorkflowNode(id="n1", type="export_layout", params={"output_path": "C:\\out.pdf"})
        mcp = _make_fake_mcp()
        result = execute_single_node(node, mcp, "C:\\test.mxd")
        assert result["success"] is True
        mcp.propose_change.assert_called_once()
        mcp.confirm_commit.assert_called_once()

    def test_export_layout_preview_only_scope_does_not_commit(self):
        node = WorkflowNode(id="n1", type="export_layout", params={"output_path": "C:\\out.pdf"})
        mcp = _make_fake_mcp()
        mcp.workflow_preview_only = True
        result = execute_single_node(node, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["result"]["preview_only"] is True
        mcp.propose_change.assert_called_once()
        mcp.confirm_commit.assert_not_called()

    def test_export_layout_missing_path(self):
        node = WorkflowNode(id="n1", type="export_layout", params={})
        mcp = _make_fake_mcp()
        result = execute_single_node(node, mcp, "C:\\test.mxd")
        assert result["success"] is False

    def test_export_layout_rejects_path_traversal(self):
        node = WorkflowNode(id="n1", type="export_layout",
                             params={"output_path": "C:\\proj\\..\\..\\evil.pdf"})
        mcp = _make_fake_mcp()
        result = execute_single_node(node, mcp, "C:\\proj\\test.mxd")
        assert result["success"] is False
        assert "路徑穿越" in result["result"]["error"]
        mcp.propose_change.assert_not_called()

    @pytest.mark.parametrize("action", [
        "create_feature_class", "export_to_excel", "buffer", "clip",
        "intersection", "polygon_to_point", "kml_export",
    ])
    def test_run_action_rejects_path_traversal_output_path(self, action):
        """2026-09-20 抓到：只有 export_layout 檢查過 output_path 路徑穿越，
        這七個一樣吃 output_path 的 action 透過 _run_action 完全沒防護，
        跟先前 WorkflowStore.save() 那個路徑穿越漏洞同一類，只是另一條沒被
        覆蓋到的路徑（同一次審查、同一個 workflow API 入口）。"""
        node = WorkflowNode(id="n1", type=action,
                             params={"output_path": "C:\\proj\\..\\..\\evil.shp"})
        mcp = _make_fake_mcp()
        result = execute_single_node(node, mcp, "C:\\proj\\test.mxd")
        assert result["success"] is False
        assert "路徑穿越" in result["result"]["error"]
        mcp.propose_change.assert_not_called()

    @pytest.mark.parametrize("bad_path", [
        "../../etc/passwd",
        "..\\..\\windows\\system32",
        "C:\\safe\\..\\..\\etc\\passwd",
        "C:\\data/../../../tmp/evil",
    ])
    def test_export_layout_path_traversal_rejected(self, bad_path):
        node = WorkflowNode(id="n1", type="export_layout", params={"output_path": bad_path})
        mcp = _make_fake_mcp()
        result = execute_single_node(node, mcp, "C:\\test.mxd")
        assert result["success"] is False
        error_msg = result.get("result", {}).get("error", "")
        assert "非法" in error_msg or "output_path" in error_msg.lower()

    def test_unknown_node_type(self):
        node = WorkflowNode(id="n1", type="nonexistent")
        mcp = _make_fake_mcp()
        result = execute_single_node(node, mcp, "C:\\test.mxd")
        assert result["success"] is False
        assert "未知的節點類型" in result["error"]

    def test_propose_change_fails(self):
        node = WorkflowNode(id="n1", type="add_layer", params={"layer": "roads", "data_path": "C:\\data\\roads.shp"})
        mcp = _make_fake_mcp()
        mcp.propose_change.return_value = {"change_token": None, "diff_summary": "file not found", "unsupported_options": []}
        result = execute_single_node(node, mcp, "C:\\test.mxd")
        assert result["success"] is False

    # KF-030（節點 schema 參數名正規化）的測試已移至
    # tests/test_workflow_param_aliases.py，維持本檔 300 行上限。


class TestExecuteWorkflow:
    def test_sequential_execution(self):
        wf = Workflow(id="wf1", name="Sequential", nodes=[
            WorkflowNode(id="n1", type="read_state", position=NodePosition(x=0, y=0)),
            WorkflowNode(id="n2", type="add_layer", params={"layer": "roads", "data_path": "C:\\r.shp"}, position=NodePosition(x=200, y=0)),
        ], edges=[WorkflowEdge(id="e1", source="n1", target="n2")])
        mcp = _make_fake_mcp()
        result = execute_workflow(wf, mcp, "C:\\test.mxd")
        assert result.success_count == 2
        assert result.failure_count == 0
        assert result.all_succeeded is True

    def test_partial_failure(self):
        wf = Workflow(id="wf2", name="Partial", nodes=[
            WorkflowNode(id="n1", type="read_state", position=NodePosition(x=0, y=0)),
            WorkflowNode(id="n2", type="add_layer", params={"layer": "x", "data_path": "C:\\missing.shp"}, position=NodePosition(x=200, y=0)),
            WorkflowNode(id="n3", type="export_layout", params={"output_path": "C:\\out.pdf"}, position=NodePosition(x=400, y=0)),
        ], edges=[
            WorkflowEdge(id="e1", source="n1", target="n2"),
            WorkflowEdge(id="e2", source="n2", target="n3"),
        ])
        mcp = _make_fake_mcp()
        mcp.propose_change.side_effect = [
            {"change_token": "t1", "preview_path": None, "diff_summary": "ok"},
            {"change_token": None, "diff_summary": "file not found", "unsupported_options": []},
            {"change_token": "t2", "preview_path": None, "diff_summary": "ok"},
        ]
        result = execute_workflow(wf, mcp, "C:\\test.mxd")
        assert result.success_count == 2
        assert result.failure_count == 1
        assert result.all_succeeded is False
        assert result.partial_success is True

    def test_skip_disabled_nodes(self):
        wf = Workflow(id="wf3", name="SkipDisabled", nodes=[
            WorkflowNode(id="n1", type="read_state", position=NodePosition(x=0, y=0)),
            WorkflowNode(id="n2", type="add_layer", params={"layer": "x"}, position=NodePosition(x=200, y=0), enabled=False),
            WorkflowNode(id="n3", type="export_layout", params={"output_path": "C:\\out.pdf"}, position=NodePosition(x=400, y=0)),
        ], edges=[
            WorkflowEdge(id="e1", source="n1", target="n2"),
            WorkflowEdge(id="e2", source="n2", target="n3"),
        ])
        mcp = _make_fake_mcp()
        result = execute_workflow(wf, mcp, "C:\\test.mxd")
        skipped = [s for s in result.step_results if s.get("skipped")]
        assert len(skipped) >= 1

    def test_agent_step_contains_auditable_role_and_hashes(self):
        wf = Workflow(id="wf-agent", name="AgentAudit", nodes=[
            WorkflowNode(id="n1", type="code_review", params={"workflow_json": ""}),
        ])
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"issues": [], "findings": []}
        result = execute_workflow(wf, mcp, "C:\\test.mxd")
        audit = result.step_results[0]["agent_audit"]
        assert audit["role"] == "Code Reviewer"
        assert len(audit["policy_sha256"]) == 64
        assert len(audit["input_sha256"]) == 64
        assert audit["success"] is True
        assert audit["blocked"] is False

    def test_agent_blocker_prevents_following_action(self):
        wf = Workflow(id="wf-agent-block", name="AgentBlock", nodes=[
            WorkflowNode(id="n1", type="code_review"),
            WorkflowNode(id="n2", type="add_layer", params={"layer": "roads"}),
        ], edges=[WorkflowEdge(id="e1", source="n1", target="n2")])
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {
            "issues": [{"severity": "blocker", "title": "unsafe change"}],
            "findings": [],
        }
        result = execute_workflow(wf, mcp, "C:\\test.mxd")
        assert result.step_results[0]["agent_audit"]["blocked"] is True
        assert result.step_results[1]["blocked_by_agent"] is True
        mcp.confirm_commit.assert_not_called()
        assert result.all_succeeded is False


class TestValidateWorkflowDAG:
    def test_linear_chain_no_cycle(self):
        wf = Workflow(id="wf", name="Linear", nodes=[
            WorkflowNode(id="n1", type="read_state"),
            WorkflowNode(id="n2", type="buffer"),
            WorkflowNode(id="n3", type="export_layout"),
        ], edges=[
            WorkflowEdge(id="e1", source="n1", target="n2"),
            WorkflowEdge(id="e2", source="n2", target="n3"),
        ])
        cycles = validate_workflow_dag(wf)
        assert cycles == []

    def test_branch_no_cycle(self):
        wf = Workflow(id="wf", name="Branch", nodes=[
            WorkflowNode(id="n1", type="read_state"),
            WorkflowNode(id="n2", type="buffer"),
            WorkflowNode(id="n3", type="clip"),
            WorkflowNode(id="n4", type="export_layout"),
        ], edges=[
            WorkflowEdge(id="e1", source="n1", target="n2"),
            WorkflowEdge(id="e2", source="n1", target="n3"),
            WorkflowEdge(id="e3", source="n2", target="n4"),
            WorkflowEdge(id="e4", source="n3", target="n4"),
        ])
        cycles = validate_workflow_dag(wf)
        assert cycles == []

    def test_cycle_detected(self):
        wf = Workflow(id="wf", name="Cycle", nodes=[
            WorkflowNode(id="n1", type="read_state"),
            WorkflowNode(id="n2", type="buffer"),
            WorkflowNode(id="n3", type="export_layout"),
        ], edges=[
            WorkflowEdge(id="e1", source="n1", target="n2"),
            WorkflowEdge(id="e2", source="n2", target="n3"),
            WorkflowEdge(id="e3", source="n3", target="n1"),
        ])
        cycles = validate_workflow_dag(wf)
        assert len(cycles) > 0

    def test_empty_workflow_no_cycle(self):
        wf = Workflow(id="wf", name="Empty", nodes=[], edges=[])
        cycles = validate_workflow_dag(wf)
        assert cycles == []

    def test_orphan_nodes_no_cycle(self):
        wf = Workflow(id="wf", name="Orphan", nodes=[
            WorkflowNode(id="n1", type="read_state"),
            WorkflowNode(id="n2", type="buffer"),
        ], edges=[])
        cycles = validate_workflow_dag(wf)
        assert cycles == []


class TestNodeExecutability:
    def test_all_supported_actions_are_runnable(self):
        actions = get_all_supported_actions()
        for action in actions:
            assert is_runnable(action), f"{action} 沒有對應的 executor"
            assert get_executor(action) is not None

    def test_plan_operations_and_read_state_runnable(self):
        assert is_runnable("plan_operations")
        assert is_runnable("read_state")

    def test_unknown_type_not_runnable(self):
        assert not is_runnable("nonexistent")
        assert get_executor("nonexistent") is None
