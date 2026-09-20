# -*- coding: utf-8 -*-
"""工作流儲存層與端到端管道測試。

涵蓋：WorkflowStore 存取（存/讀/刪/列/搜）、DAG 環路驗證、完整建立→儲存→載入→驗證→執行流程。
"""
from __future__ import annotations

from unittest import mock


from arcgis_automation.workflow.executor import execute_workflow, validate_workflow_dag
from arcgis_automation.workflow.models import Workflow, WorkflowNode, WorkflowEdge, NodePosition
from arcgis_automation.workflow.store import WorkflowStore


def _fake_mcp():
    mcp = mock.Mock()
    mcp.read_state.return_value = {"layers": [], "supported_actions": []}
    mcp.propose_change.return_value = {"change_token": "t", "preview_path": None, "diff_summary": ""}
    mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}
    return mcp


def _make_simple_workflow(workflow_id: str = "test_e2e") -> Workflow:
    nodes = [
        WorkflowNode(id="n_read", type="read_state", label="讀取狀態",
                     params={}, position=NodePosition(x=50, y=50)),
        WorkflowNode(id="n_add", type="add_layer", label="加入圖層",
                     params={"path": "C:\\test\\roads.shp"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出 PDF",
                     params={"output_path": "C:\\test\\output.pdf"},
                     position=NodePosition(x=50, y=350)),
    ]
    edges = [
        WorkflowEdge(id="e1", source="n_read", target="n_add"),
        WorkflowEdge(id="e2", source="n_add", target="n_export"),
    ]
    return Workflow(id=workflow_id, name="E2E 測試工作流",
                    description="端到端通路測試用", nodes=nodes, edges=edges, version=1)


class TestWorkflowStoreRoundTrip:
    def test_save_and_load(self, tmp_path):
        store = WorkflowStore(base_dir=tmp_path)
        saved = store.save(_make_simple_workflow("store_rt"))
        assert saved.id == "store_rt"
        loaded = store.load("store_rt")
        assert loaded is not None and loaded.id == "store_rt"
        assert len(loaded.nodes) == 3 and len(loaded.edges) == 2

    def test_load_missing_returns_none(self, tmp_path):
        assert WorkflowStore(base_dir=tmp_path).load("nonexistent") is None

    def test_delete(self, tmp_path):
        store = WorkflowStore(base_dir=tmp_path)
        store.save(_make_simple_workflow("del_me"))
        assert store.delete("del_me") is True
        assert store.load("del_me") is None

    def test_delete_missing(self, tmp_path):
        assert WorkflowStore(base_dir=tmp_path).delete("nonexistent") is False

    def test_list_all(self, tmp_path):
        store = WorkflowStore(base_dir=tmp_path)
        store.save(_make_simple_workflow("wf_a"))
        store.save(_make_simple_workflow("wf_b"))
        ids = {w.id for w in store.list_all()}
        assert ids == {"wf_a", "wf_b"}

    def test_find_by_name(self, tmp_path):
        store = WorkflowStore(base_dir=tmp_path)
        wf = _make_simple_workflow("wf_query_test")
        wf.name = "E2E wf_query 測試工作流"
        store.save(wf)
        results = store.find_by_name("wf_query")
        assert len(results) == 1 and results[0].id == "wf_query_test"
        assert store.find_by_name("zzz_not_found") == []


class TestEndToEndCreateWorkflow:
    def test_full_pipeline(self, tmp_path):
        """建立新工作流：寫入磁碟 → 讀回 → DAG 驗證 → 執行」。"""
        store = WorkflowStore(base_dir=tmp_path)
        wf = _make_simple_workflow("e2e_pipeline")
        saved = store.save(wf)
        assert saved.id == "e2e_pipeline"

        loaded = store.load("e2e_pipeline")
        assert loaded is not None and len(loaded.nodes) == 3

        cycles = validate_workflow_dag(loaded)
        assert cycles == [], f"發現環路：{cycles}"

        result = execute_workflow(loaded, _fake_mcp(), "C:\\test.mxd")
        assert result.all_succeeded is True
        assert result.success_count == 3
        node_ids = {s["node_id"] for s in result.step_results}
        assert node_ids == {"n_read", "n_add", "n_export"}
