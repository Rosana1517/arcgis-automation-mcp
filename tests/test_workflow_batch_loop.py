# -*- coding: utf-8 -*-
"""批次循環（batch_loop）節點測試。"""
from __future__ import annotations

from unittest import mock


from arcgis_automation.workflow.executor import execute_workflow, validate_workflow_dag
from arcgis_automation.workflow.models import (
    Workflow, WorkflowNode, WorkflowEdge, NodePosition,
)
from arcgis_automation.workflow.nodes import get_executor


def _fake_mcp():
    mcp = mock.Mock()
    mcp.read_state.return_value = {"layers": [], "supported_actions": []}
    mcp.propose_change.return_value = {"change_token": "tok", "diff_summary": ""}
    mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}
    return mcp


def _make_batch_wf(item_count: int = 3) -> Workflow:
    items = [f"file_{i}" for i in range(item_count)]
    nodes = [
        WorkflowNode(id="n_batch", type="batch_loop", label="批次循環",
                     params={"items": items, "item_var": "file"},
                     position=NodePosition(x=50, y=50)),
        WorkflowNode(id="n_buffer", type="buffer", label="緩衝區",
                     params={"input_layer": "{file}", "distance": "500 Meters",
                             "output_path": "C:\\out\\buffer_{file}.shp"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出",
                     params={"output_path": "C:\\out\\result_{file}.pdf"},
                     position=NodePosition(x=50, y=350)),
    ]
    edges = [
        WorkflowEdge(id="e1", source="n_batch", target="n_buffer"),
        WorkflowEdge(id="e2", source="n_buffer", target="n_export"),
    ]
    return Workflow(id="batch_test", name="Batch Test", description="",
                    nodes=nodes, edges=edges, version=1)


class TestExecBatchLoop:
    def test_exec_batch_loop_with_list(self):
        fn = get_executor("batch_loop")
        assert fn is not None
        result = fn({"items": ["a", "b", "c"], "item_var": "file"}, _fake_mcp(), "x")
        assert result["success"] is True
        assert result["items"] == ["a", "b", "c"]
        assert result["item_var"] == "file"

    def test_exec_batch_loop_with_json_string(self):
        fn = get_executor("batch_loop")
        result = fn({'items': '["a","b"]', "item_var": "f"}, _fake_mcp(), "x")
        assert result["items"] == ["a", "b"]

    def test_exec_batch_loop_invalid_json(self):
        fn = get_executor("batch_loop")
        result = fn({"items": "not json"}, _fake_mcp(), "x")
        assert result["items"] == ["not json"]

    def test_exec_batch_loop_empty_items(self):
        fn = get_executor("batch_loop")
        result = fn({"items": []}, _fake_mcp(), "x")
        assert result["success"] is True and result["items"] == []

    def test_exec_batch_loop_default_var(self):
        fn = get_executor("batch_loop")
        result = fn({"items": [1]}, _fake_mcp(), "x")
        assert result["item_var"] == "item"


class TestBatchLoopExecute:
    def test_batch_loop_total_success_count(self):
        wf = _make_batch_wf(3)
        result = execute_workflow(wf, _fake_mcp(), "C:\\test.mxd")
        assert result.success_count == 7  # 1 (batch) + 3×2 (buffer+export)
        assert result.failure_count == 0

    def test_batch_loop_two_items(self):
        wf = _make_batch_wf(2)
        assert validate_workflow_dag(wf) == []
        result = execute_workflow(wf, _fake_mcp(), "C:\\test.mxd")
        batch_steps = [s for s in result.step_results if s["node_id"] == "n_batch"]
        assert len(batch_steps) == 1
        batch_step = batch_steps[0]
        assert batch_step["success"] is True
        assert batch_step["iteration_count"] == 2
        iterations = batch_step["iteration_results"]
        assert len(iterations) == 4  # 2 × (buffer + export)
        for it in iterations:
            assert it["success"] is True

    def test_batch_loop_single_item(self):
        wf = _make_batch_wf(1)
        result = execute_workflow(wf, _fake_mcp(), "C:\\test.mxd")
        batch_step = next(s for s in result.step_results if s["node_id"] == "n_batch")
        assert batch_step.get("iteration_count") == 1
        iterations = batch_step["iteration_results"]
        assert len(iterations) == 2

    def test_batch_loop_empty_items(self):
        nodes = [
            WorkflowNode(id="n_batch", type="batch_loop",
                         params={"items": []}, position=NodePosition(x=0, y=0)),
        ]
        wf = Workflow(id="empty_batch", name="Empty", description="",
                      nodes=nodes, edges=[], version=1)
        result = execute_workflow(wf, _fake_mcp(), "C:\\test.mxd")
        batch_step = result.step_results[0]
        assert batch_step["success"] is True
        assert batch_step.get("iteration_count") == 0

    def test_batch_loop_param_substitution(self):
        mcp = _fake_mcp()
        wf = _make_batch_wf(1)
        execute_workflow(wf, mcp, "C:\\test.mxd")
        calls = mcp.propose_change.call_args_list
        # 2 sub-nodes × 1 item = 2 propose_change calls
        assert len(calls) == 2


class TestBatchLoopWithFailure:
    def test_sub_node_failure_in_loop(self):
        mcp = _fake_mcp()
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 2:
                return {"success": False, "error": "boom"}
            return {"success": True}

        mcp.propose_change.side_effect = lambda *a, **k: {"change_token": "t", "diff_summary": ""}
        mcp.confirm_commit.side_effect = side_effect
        wf = _make_batch_wf(2)
        result = execute_workflow(wf, mcp, "C:\\test.mxd")
        batch_step = next(s for s in result.step_results if s["node_id"] == "n_batch")
        iterations = batch_step["iteration_results"]
        failures = [it for it in iterations if not it["success"]]
        assert len(failures) >= 1


class TestBatchLoopPreset:
    def test_preset_batch_workflow_exists(self):
        from arcgis_automation.workflow.presets import get_builtin_workflows
        all_wfs = get_builtin_workflows()
        ids = [w.id for w in all_wfs]
        assert "batch_buffer_export" in ids

    def test_preset_batch_is_valid_dag(self):
        from arcgis_automation.workflow.presets import get_builtin_workflows
        all_wfs = get_builtin_workflows()
        batch_wf = next(w for w in all_wfs if w.id == "batch_buffer_export")
        assert validate_workflow_dag(batch_wf) == []


class TestBatchLoopLogicBugs:
    """batch_loop 邏輯漏洞測試：參數注入、循環邊界、狀態重置、路徑穿越。"""

    def test_substitution_replaces_all_occurrences(self):
        """同一 item 在多個參數中應全部被替換。"""
        mcp = _fake_mcp()
        nodes = [
            WorkflowNode(id="n_batch", type="batch_loop", label="",
                         params={"items": ["schools"], "item_var": "file"},
                         position=NodePosition(x=0, y=0)),
            WorkflowNode(id="n_buffer", type="buffer", label="",
                         params={"input_layer": "input_{file}", "distance": "500 Meters",
                                 "output_path": "C:\\out\\{file}_buf.shp"},
                         position=NodePosition(x=0, y=200)),
        ]
        edges = [WorkflowEdge(id="e1", source="n_batch", target="n_buffer")]
        wf = Workflow(id="multi_sub", name="Multi Sub", description="",
                      nodes=nodes, edges=edges, version=1)
        execute_workflow(wf, mcp, "C:\\test.mxd")
        calls = mcp.propose_change.call_args_list
        assert len(calls) == 1
        # propose_change(project_path, change_spec) — 第二位參數是 change_spec
        change_spec = calls[0][0][1]
        assert change_spec["input_layer"] == "input_schools"
        assert change_spec["output_path"] == "C:\\out\\schools_buf.shp"

    def test_iteration_state_not_shared(self):
        """每次迭代應用 copy.deepcopy，不共用 state。"""
        from arcgis_automation.workflow.batch_loop import _substitute
        val = {"a": [1, 2], "b": {"nested": "x"}}
        result = _substitute(val, "item_value", "item")
        # 不應修改原始 dict
        assert val["a"] == [1, 2]
        assert val["b"]["nested"] == "x"
        assert result["a"] == [1, 2]
        assert result["b"]["nested"] == "x"

    def test_single_item_loop_runs_once(self):
        mcp = _fake_mcp()
        nodes = [
            WorkflowNode(id="n_batch", type="batch_loop", label="",
                         params={"items": ["only_one"], "item_var": "f"},
                         position=NodePosition(x=0, y=0)),
            WorkflowNode(id="n_buf", type="buffer", label="",
                         params={"input_layer": "{f}", "distance": "100 Meters",
                                 "output_path": "C:\\out\\{f}.shp"},
                         position=NodePosition(x=0, y=200)),
        ]
        edges = [WorkflowEdge(id="e1", source="n_batch", target="n_buf")]
        wf = Workflow(id="single", name="Single", description="",
                      nodes=nodes, edges=edges, version=1)
        result = execute_workflow(wf, mcp, "C:\\test.mxd")
        batch_step = next(s for s in result.step_results if s["node_id"] == "n_batch")
        assert batch_step.get("iteration_count") == 1
        assert len(batch_step["iteration_results"]) == 1
        assert mcp.propose_change.call_count == 1

    def test_list_items_unwrapped(self):
        """items 若是 JSON 字串，應正確解碼為 list。"""
        fn = get_executor("batch_loop")
        result = fn({'items': '["alpha","beta"]', "item_var": "x"}, _fake_mcp(), "x")
        assert result["items"] == ["alpha", "beta"]

    def test_cycle_boundary_no_infinite_loop(self):
        """items 為 None 時不崩潰，回傳空 list。"""
        fn = get_executor("batch_loop")
        result = fn({"items": None, "item_var": "item"}, _fake_mcp(), "x")
        assert result["success"] is True
        assert result["items"] == []

    def test_substitute_escapes_special_chars(self):
        """item 值含特殊字元時，替換結果應保持原樣（不做安全檢查在此層）。"""
        from arcgis_automation.workflow.batch_loop import _substitute
        val = "C:\\out\\{file}.shp"
        result = _substitute(val, "../etc/passwd", "file")
        assert result == "C:\\out\\../etc/passwd.shp"
        # 注意：這裡不觸發安全攔截；由 workflow_validation agent 負責檢測

    def test_downstream_nodes_not_duplicated_across_iterations(self):
        """每個 item 的 sub_nodes 不應重複執行同一節點。"""
        mcp = _fake_mcp()
        nodes = [
            WorkflowNode(id="n_batch", type="batch_loop", label="",
                         params={"items": ["a", "b"], "item_var": "f"},
                         position=NodePosition(x=0, y=0)),
            WorkflowNode(id="n_buf", type="buffer", label="",
                         params={"input_layer": "{f}", "distance": "500 Meters",
                                 "output_path": "C:\\out\\{f}.shp"},
                         position=NodePosition(x=0, y=200)),
        ]
        edges = [WorkflowEdge(id="e1", source="n_batch", target="n_buf")]
        wf = Workflow(id="no_dup", name="No Dup", description="",
                      nodes=nodes, edges=edges, version=1)
        execute_workflow(wf, mcp, "C:\\test.mxd")
        # 2 items × 1 sub-node = 2 propose_change calls
        assert mcp.propose_change.call_count == 2
