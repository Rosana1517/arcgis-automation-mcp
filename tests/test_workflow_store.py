# -*- coding: utf-8 -*-
"""工作流儲存庫與預設工作流測試。"""
from __future__ import annotations


import pytest

from arcgis_automation.workflow.models import (
    Workflow,
    WorkflowNode,
    get_node_type_info,
    get_all_supported_actions,
)
from arcgis_automation.workflow.executor import validate_workflow_dag
from arcgis_automation.workflow.presets import get_builtin_workflows
from arcgis_automation.workflow.store import WorkflowStore


class TestWorkflowStore:
    def test_save_and_load(self, tmp_path):
        store = WorkflowStore(tmp_path)
        wf = Workflow(id="wf-test", name="Test Workflow", nodes=[
            WorkflowNode(id="n1", type="read_state"),
        ])
        saved = store.save(wf)
        assert saved.id == "wf-test"
        loaded = store.load("wf-test")
        assert loaded is not None
        assert loaded.name == "Test Workflow"
        assert len(loaded.nodes) == 1

    def test_save_rejects_path_traversal_id(self, tmp_path):
        """2026-09-20 抓到：workflow.id 完全由呼叫端提供，save() 曾直接拼進
        檔案路徑寫入，沒有跟 load()/delete() 一樣做白名單驗證——id 帶
        "../../..." 能把內容寫到 base_dir 之外（CWE-22 任意檔案寫入）。"""
        store = WorkflowStore(tmp_path)
        malicious = Workflow(id="../../escaped", name="evil", nodes=[])
        with pytest.raises(ValueError):
            store.save(malicious)
        # 確認真的沒有逃出 base_dir 寫入任何檔案
        assert not (tmp_path.parent / "escaped.json").exists()

    def test_delete(self, tmp_path):
        store = WorkflowStore(tmp_path)
        wf = Workflow(id="wf-del", name="To Delete", nodes=[])
        store.save(wf)
        assert store.delete("wf-del") is True
        assert store.load("wf-del") is None
        assert store.delete("wf-del") is False

    def test_list_all(self, tmp_path):
        store = WorkflowStore(tmp_path)
        for i in range(3):
            store.save(Workflow(id=f"wf-{i}", name=f"W{i}", nodes=[]))
        all_wf = store.list_all()
        assert len(all_wf) == 3

    def test_find_by_name(self, tmp_path):
        store = WorkflowStore(tmp_path)
        store.save(Workflow(id="wf-a", name="Buffer Analysis", nodes=[]))
        store.save(Workflow(id="wf-b", name="Clip Operation", nodes=[]))
        store.save(Workflow(id="wf-c", name="Export Layout", nodes=[]))
        found = store.find_by_name("buffer")
        assert len(found) == 1
        assert found[0].id == "wf-a"
        found2 = store.find_by_name("export")
        assert len(found2) == 1
        assert found2[0].id == "wf-c"
        empty = store.find_by_name("zzz")
        assert empty == []

    def test_update_timestamp(self, tmp_path):
        store = WorkflowStore(tmp_path)
        wf = Workflow(id="wf-ts", name="TS", nodes=[])
        store.save(wf)
        assert wf.created_at != ""
        assert wf.updated_at != ""
        wf.name = "Updated Name"
        store.save(wf)
        loaded = store.load("wf-ts")
        assert loaded.name == "Updated Name"
        assert loaded.updated_at >= wf.created_at


class TestBuiltinWorkflows:
    def test_builtin_workflows_exist(self):
        workflows = get_builtin_workflows()
        assert len(workflows) >= 5
        for wf in workflows:
            assert wf.id != ""
            assert wf.name != ""
            assert len(wf.nodes) > 0
            for node in wf.nodes:
                assert get_node_type_info(node.type) is not None, \
                    f"工作流 {wf.id} 含有未知節點類型：{node.type}"

    def test_builtin_workflows_have_edges(self):
        workflows = get_builtin_workflows()
        for wf in workflows:
            assert len(wf.edges) > 0, f"工作流 {wf.id} 沒有連線"

    def test_builtin_workflows_no_cycles(self):
        workflows = get_builtin_workflows()
        for wf in workflows:
            cycles = validate_workflow_dag(wf)
            assert cycles == [], f"工作流 {wf.id} 有環路：{cycles}"

    def test_all_node_types_in_builtins(self):
        workflows = get_builtin_workflows()
        used_types: set[str] = set()
        for wf in workflows:
            for node in wf.nodes:
                used_types.add(node.type)
        expected = set(get_all_supported_actions())
        missing = expected - used_types
        assert not missing, f"預設工作流尚未涵蓋以下節點類型：{sorted(missing)}"
