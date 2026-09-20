# -*- coding: utf-8 -*-
"""Agency Agent 節點單元測試。

驗證 code_review / security_audit / data_quality_check 三個新節點的行為：
  - 缺少必要參數時回傳 failure
  - 無效 JSON 時回傳錯誤訊息
  - LLM 呼叫成功時回傳結構化報告
  - 全部註冊在 NODE_EXECUTORS 且 is_runnable 為 True
"""
from __future__ import annotations

import json
from unittest import mock

import pytest

from arcgis_automation.workflow.agents import (
    AGENT_EXECUTORS,
    exec_code_review,
    exec_security_audit,
    exec_data_quality_check,
    exec_workflow_validation,
)
from arcgis_automation.workflow.nodes import get_executor, is_runnable


# ── fixture ──────────────────────────────────────────────────────────────────

def _make_fake_mcp():
    mcp = mock.Mock()
    mcp.llm_client = mock.Mock()
    mcp.llm_client.chat_json.return_value = {"issues": [], "findings": []}
    return mcp


_SAMPLE_WORKFLOW_JSON = '{"id":"test","nodes":[],"edges":[]}'


# ── 通用：missing / invalid workflow_json ─────────────────────────────────────

class TestAgentMissingParams:
    @pytest.mark.parametrize("executor", [
        exec_code_review,
        exec_security_audit,
        exec_data_quality_check,
        exec_workflow_validation,
    ])
    def test_empty_workflow_json(self, executor):
        result = executor({}, _make_fake_mcp(), "C:\\test.mxd")
        assert result["success"] is False
        assert "workflow_json 為空" in result["error"]

    @pytest.mark.parametrize("executor", [
        exec_code_review,
        exec_security_audit,
        exec_data_quality_check,
        exec_workflow_validation,
    ])
    def test_invalid_workflow_json(self, executor):
        spec = {"workflow_json": "not-json-at-all{"}
        result = executor(spec, _make_fake_mcp(), "C:\\test.mxd")
        assert result["success"] is False
        assert "不是合法 JSON" in result["error"]

    @pytest.mark.parametrize("executor", [
        exec_code_review,
        exec_security_audit,
        exec_data_quality_check,
        exec_workflow_validation,
    ])
    def test_llm_fails(self, executor):
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.side_effect = RuntimeError("API error")
        result = executor({"workflow_json": _SAMPLE_WORKFLOW_JSON}, mcp, "C:\\test.mxd")
        assert result["success"] is False
        assert "API error" in result["error"]


# ── Code Reviewer ────────────────────────────────────────────────────────────

class TestCodeReview:
    def test_success_empty_issues(self):
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"issues": []}
        result = exec_code_review({"workflow_json": _SAMPLE_WORKFLOW_JSON}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["issues"] == []
        assert result["blocker_count"] == 0
        assert result["has_blockers"] is False

    def test_success_with_issues(self):
        issues = [
            {"severity": "blocker", "category": "correctness", "node_id": "n1",
             "message": "missing output_path", "suggestion": "add output_path"},
            {"severity": "suggestion", "category": "maintainability", "node_id": "n2",
             "message": "label vague", "suggestion": "use specific label"},
            {"severity": "nit", "category": "correctness", "node_id": "n3",
             "message": "nit", "suggestion": "fix"},
        ]
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"issues": issues}
        result = exec_code_review({"workflow_json": _SAMPLE_WORKFLOW_JSON}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["blocker_count"] == 1
        assert result["suggestion_count"] == 1
        assert result["nit_count"] == 1
        assert result["has_blockers"] is True


# ── Security Engineer ────────────────────────────────────────────────────────

class TestSecurityAudit:
    def test_success_empty_findings(self):
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"findings": []}
        result = exec_security_audit({"workflow_json": _SAMPLE_WORKFLOW_JSON}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["findings"] == []
        assert result["critical_count"] == 0
        assert result["has_critical"] is False

    def test_success_with_findings(self):
        findings = [
            {"severity": "critical", "title": "path traversal",
             "description": "output_path unsanitized", "mitigation": "sanitize", "node_id": "n1"},
            {"severity": "high", "title": "injection",
             "description": "SQL injection risk", "mitigation": "parameterize", "node_id": None},
            {"severity": "informational", "title": "info",
             "description": "minor", "mitigation": "none", "node_id": "n2"},
        ]
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"findings": findings}
        result = exec_security_audit({"workflow_json": _SAMPLE_WORKFLOW_JSON}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["critical_count"] == 1
        assert result["has_critical"] is True
        assert result["has_high"] is True


# ── Data Engineer ────────────────────────────────────────────────────────────

class TestDataQualityCheck:
    def test_success_empty_issues(self):
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"issues": []}
        result = exec_data_quality_check({"workflow_json": _SAMPLE_WORKFLOW_JSON}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["issues"] == []
        assert result["blocker_count"] == 0

    def test_success_with_blockers(self):
        issues = [
            {"severity": "blocker", "category": "idempotency", "node_id": "n1",
             "message": "duplicate output", "suggestion": "use unique path"},
            {"severity": "suggestion", "category": "schema", "node_id": "n2",
             "message": "nullable field", "suggestion": "set default"},
        ]
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"issues": issues}
        result = exec_data_quality_check({"workflow_json": _SAMPLE_WORKFLOW_JSON}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["blocker_count"] == 1
        assert result["has_blockers"] is True


class TestWorkflowValidation:
    def test_success_empty_findings(self):
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"findings": [], "assumptions": [], "summary": ""}
        wf_json = '{"id":"t","nodes":[],"edges":[]}'
        result = exec_workflow_validation({"workflow_json": wf_json}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["findings"] == []
        assert result["critical_count"] == 0
        assert result["has_critical"] is False
        assert result["is_pass"] is True

    def test_success_with_critical_findings(self):
        mcp = _make_fake_mcp()
        findings = [
            {"severity": "critical", "category": "security", "node_id": "n1",
             "message": "path traversal", "suggestion": "sanitize"},
        ]
        mcp.llm_client.chat_json.return_value = {"findings": findings, "assumptions": [], "summary": ""}
        result = exec_workflow_validation({"workflow_json": _SAMPLE_WORKFLOW_JSON}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        assert result["critical_count"] == 1
        assert result["has_critical"] is True
        assert result["is_pass"] is False

    def test_rule_dangling_edge_detected(self):
        wf_json = json.dumps({
            "id": "dangling",
            "nodes": [{"id": "n1", "type": "add_layer", "label": "", "params": {}, "position": {"x": 0, "y": 0}}],
            "edges": [{"id": "e1", "source": "n_missing", "target": "n1"}],
        })
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"findings": [], "assumptions": [], "summary": ""}
        result = exec_workflow_validation({"workflow_json": wf_json}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        blocker_findings = [f for f in result["findings"] if f.get("severity") == "blocker"]
        assert any("懸空邊" in f["message"] for f in blocker_findings), \
            f"expected dangling edge finding, got: {result['findings']}"

    def test_rule_batch_loop_empty_items(self):
        wf_json = json.dumps({
            "id": "empty_items",
            "nodes": [
                {"id": "n_batch", "type": "batch_loop", "label": "",
                 "params": {"items": [], "item_var": "item"}, "position": {"x": 0, "y": 0}},
            ],
            "edges": [],
        })
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"findings": [], "assumptions": [], "summary": ""}
        result = exec_workflow_validation({"workflow_json": wf_json}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        suggestion_findings = [f for f in result["findings"] if f.get("severity") == "suggestion"]
        assert any("items 為空" in f["message"] for f in suggestion_findings), \
            f"expected empty items finding, got: {result['findings']}"

    def test_rule_path_traversal_detected(self):
        wf_json = json.dumps({
            "id": "path_traversal",
            "nodes": [
                {"id": "n_batch", "type": "batch_loop", "label": "",
                 "params": {"items": ["../etc/passwd"], "item_var": "file"}, "position": {"x": 0, "y": 0}},
                {"id": "n_buffer", "type": "buffer", "label": "",
                 "params": {"input_layer": "{file}", "distance": "500 Meters",
                            "output_path": "C:\\out\\{file}.shp"}, "position": {"x": 0, "y": 200}},
            ],
            "edges": [
                {"id": "e1", "source": "n_batch", "target": "n_buffer"},
            ],
        })
        mcp = _make_fake_mcp()
        mcp.llm_client.chat_json.return_value = {"findings": [], "assumptions": [], "summary": ""}
        result = exec_workflow_validation({"workflow_json": wf_json}, mcp, "C:\\test.mxd")
        assert result["success"] is True
        critical_findings = [f for f in result["findings"] if f.get("severity") == "critical"]
        assert any("路徑穿越" in f["message"] for f in critical_findings), \
            f"expected path traversal finding, got: {result['findings']}"


# ── 註冊表與可執行性 ─────────────────────────────────────────────────────────

class TestAgentRegistration:
    def test_all_agent_types_in_AGENT_EXECUTORS(self):
        assert "code_review" in AGENT_EXECUTORS
        assert "security_audit" in AGENT_EXECUTORS
        assert "data_quality_check" in AGENT_EXECUTORS
        assert "workflow_validation" in AGENT_EXECUTORS

    @pytest.mark.parametrize("node_type", ["code_review", "security_audit", "data_quality_check", "workflow_validation"])
    def test_is_runnable(self, node_type):
        assert is_runnable(node_type), f"{node_type} 應該是可執行的"

    @pytest.mark.parametrize("node_type", ["code_review", "security_audit", "data_quality_check", "workflow_validation"])
    def test_get_executor_returns_function(self, node_type):
        fn = get_executor(node_type)
        assert fn is not None
        assert callable(fn)

    def test_agent_keys_exist_in_node_executors(self):
        """Agent 節點的 key 應該已經合併進 NODE_EXECUTORS。"""
        from arcgis_automation.workflow.nodes import NODE_EXECUTORS
        for key in AGENT_EXECUTORS:
            assert key in NODE_EXECUTORS, f"{key} 沒有被合併進 NODE_EXECUTORS"
