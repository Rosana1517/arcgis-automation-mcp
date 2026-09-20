# -*- coding: utf-8 -*-
"""工作流資料模型測試。"""
from __future__ import annotations

from arcgis_automation.workflow.models import (
    NODE_CATEGORIES,
    NODE_TYPE_INFO,
    Workflow,
    WorkflowEdge,
    WorkflowNode,
    NodePosition,
    get_all_supported_actions,
    get_node_type_info,
)


class TestWorkflowNode:
    def test_roundtrip(self):
        node = WorkflowNode(
            id="n1", type="buffer", label="Buffer roads",
            params={"input_layer": "roads", "distance": "500"},
            position=NodePosition(x=100, y=200),
        )
        d = node.to_dict()
        restored = WorkflowNode.from_dict(d)
        assert restored.id == "n1"
        assert restored.type == "buffer"
        assert restored.label == "Buffer roads"
        assert restored.params["input_layer"] == "roads"
        assert restored.position.x == 100
        assert restored.position.y == 200

    def test_default_values(self):
        node = WorkflowNode(id="n2", type="read_state")
        assert node.label == ""
        assert node.params == {}
        assert node.position.x == 0.0
        assert node.position.y == 0.0
        assert node.enabled is True

    def test_from_dict_missing_fields(self):
        d = {"id": "n3", "type": "export_layout", "params": {"output_path": "C:\\out.pdf"}}
        node = WorkflowNode.from_dict(d)
        assert node.id == "n3"
        assert node.type == "export_layout"
        assert node.label == ""
        assert node.enabled is True


class TestWorkflowEdge:
    def test_roundtrip(self):
        edge = WorkflowEdge(id="e1", source="n1", target="n2", label="next")
        d = edge.to_dict()
        restored = WorkflowEdge.from_dict(d)
        assert restored.id == "e1"
        assert restored.source == "n1"
        assert restored.target == "n2"

    def test_defaults(self):
        edge = WorkflowEdge(id="e2", source="n1", target="n2")
        assert edge.label == ""


class TestWorkflow:
    def test_roundtrip(self):
        wf = Workflow(
            id="wf-1", name="Test",
            nodes=[WorkflowNode(id="n1", type="read_state")],
            edges=[WorkflowEdge(id="e1", source="n1", target="n2")],
        )
        d = wf.to_dict()
        restored = Workflow.from_dict(d)
        assert restored.id == "wf-1"
        assert restored.name == "Test"
        assert len(restored.nodes) == 1
        assert len(restored.edges) == 1

    def test_get_node_by_id(self):
        wf = Workflow(id="x", name="x", nodes=[
            WorkflowNode(id="a", type="read_state"),
            WorkflowNode(id="b", type="buffer"),
        ])
        assert wf.get_node_by_id("a").type == "read_state"
        assert wf.get_node_by_id("b").type == "buffer"
        assert wf.get_node_by_id("missing") is None

    def test_get_output_node_ids(self):
        wf = Workflow(id="x", name="x", nodes=[
            WorkflowNode(id="n1", type="read_state"),
            WorkflowNode(id="n2", type="buffer"),
            WorkflowNode(id="n3", type="export_layout"),
        ], edges=[
            WorkflowEdge(id="e1", source="n1", target="n2"),
            WorkflowEdge(id="e2", source="n2", target="n3"),
        ])
        assert wf.get_output_node_ids("n1") == ["n2"]
        assert wf.get_output_node_ids("n2") == ["n3"]
        assert wf.get_output_node_ids("n3") == []

    def test_get_input_node_ids(self):
        wf = Workflow(id="x", name="x", nodes=[
            WorkflowNode(id="n1", type="read_state"),
            WorkflowNode(id="n2", type="buffer"),
        ], edges=[WorkflowEdge(id="e1", source="n1", target="n2")])
        assert wf.get_input_node_ids("n2") == ["n1"]
        assert wf.get_input_node_ids("n1") == []


class TestNodeTypeInfo:
    def test_all_types_have_info(self):
        actions = get_all_supported_actions()
        for action in actions:
            info = get_node_type_info(action)
            assert info is not None, f"{action} 沒有 NODE_TYPE_INFO"
            assert "category" in info
            assert "label" in info

    def test_plan_operations_and_read_state_have_info(self):
        assert get_node_type_info("plan_operations") is not None
        assert get_node_type_info("read_state") is not None

    def test_unknown_type_returns_none(self):
        assert get_node_type_info("nonexistent_type") is None

    def test_categories_cover_all(self):
        actual_cats = {NODE_TYPE_INFO[t]["category"] for t in NODE_TYPE_INFO}
        for cat_key in actual_cats:
            assert cat_key in NODE_CATEGORIES

    def test_supported_actions_count(self):
        actions = get_all_supported_actions()
        assert len(actions) >= 20
