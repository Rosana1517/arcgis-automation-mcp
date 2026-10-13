"""test_generation 節點（agency-agents testing/ 角色）專項測試。

補充第 5 個專家節點：從工作流產生可執行測試情境。涵蓋：
  - 註冊進 NODE_EXECUTORS / 可執行
  - 空 / 非法 workflow_json 的拒絕行為
  - LLM 回傳垃圾型別（非陣列 test_cases / coverage_gaps）時的容錯
  - 合法結構時的過濾（dict 項 / 字串項）
  - 掛在完整 DAG 中與其餘 4 專家協作
"""
import json
import os
import tempfile
from unittest import mock

import sys
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from arcgis_automation.workflow.models import Workflow, WorkflowNode, WorkflowEdge
from arcgis_automation.workflow.executor import execute_workflow
from arcgis_automation.workflow.nodes import (
    NODE_EXECUTORS, get_executor, is_runnable,
)
from arcgis_automation.workflow.agents import AGENT_EXECUTORS
from arcgis_automation.workflow.agents_test_generation import exec_test_generation

# 一組合法工作流（與 e2e 測試共用結構；output_path 為相對路徑，路徑穿越偵測不誤報）
_VALID_WF: dict = {
    "id": "tg_valid", "name": "測試生成工作流",
    "nodes": [
        {"id": "n_read", "type": "read_state", "params": {}},
        {"id": "n_add", "type": "add_layer",
         "params": {"layer": "roads", "data_path": "C:\\data\\roads.shp"}},
        {"id": "n_buf", "type": "buffer",
         "params": {"input_layer": "roads", "distance": "500 Meters",
                    "output_path": "roads_buffer.shp"}},
        {"id": "n_exp", "type": "export_layout", "params": {"output_path": "result.pdf"}},
    ],
    "edges": [
        {"id": "e1", "source": "n_read", "target": "n_add"},
        {"id": "e2", "source": "n_add", "target": "n_buf"},
        {"id": "e3", "source": "n_buf", "target": "n_exp"},
    ],
}


def _make_mock_mcp(chat_json_reply, project_path):
    mcp = mock.Mock()
    mcp._is_mock = True
    mcp.llm_client = mock.Mock()
    mcp.llm_client.chat_json.return_value = chat_json_reply
    mcp.read_state.return_value = {"success": True, "state": "ok"}
    def _propose(name, params, data_path):
        return {"success": True, "change_token": "tok", "preview": "ok"}
    mcp.propose_change.side_effect = _propose
    mcp.confirm_commit.return_value = {"success": True, "committed": True}
    mcp.project_path = project_path
    return mcp


def _materialize_wf(project_dir: str) -> dict:
    """把 output_path 改寫成 project_dir 內絕對路徑（_is_safe_output_path 對相對路徑
    依 CWD 解析，測試需絕對路徑才與 CWD 無關）。"""
    import copy
    wf = copy.deepcopy(_VALID_WF)
    out_dir = os.path.join(project_dir, "out")
    for n in wf["nodes"]:
        p = n.get("params", {})
        if "output_path" in p:
            p["output_path"] = os.path.join(out_dir, os.path.basename(p["output_path"]))
    return wf


def test_test_generation_registered_and_runnable() -> None:
    """test_generation 節點必須註冊進 NODE_EXECUTORS 且可執行。"""
    assert "test_generation" in AGENT_EXECUTORS
    assert "test_generation" in NODE_EXECUTORS
    assert is_runnable("test_generation") is True
    assert get_executor("test_generation") is exec_test_generation


def test_test_generation_rejects_empty_workflow() -> None:
    out = exec_test_generation({"workflow_json": ""}, mock.Mock(), "C:\\p\\map.aprx")
    assert out.get("success") is False
    assert "workflow_json 為空" in out.get("error", "")


def test_test_generation_rejects_malformed_json() -> None:
    out = exec_test_generation(
        {"workflow_json": "{not-json"}, mock.Mock(), "C:\\p\\map.aprx")
    assert out.get("success") is False
    assert "不是合法 JSON" in out.get("error", "")


def test_test_generation_resists_malformed_llm_output() -> None:
    """LLM 回傳非陣列 test_cases / coverage_gaps 時，不應崩潰。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        mcp = _make_mock_mcp(
            {"test_cases": "oops", "coverage_gaps": {"not": "a-list"}}, proj)
        out = exec_test_generation(
            {"workflow_json": json.dumps(_VALID_WF)}, mcp, proj)
        assert out.get("success") is True
        assert out["test_cases"] == []
        assert out["coverage_gaps"] == []
        assert out["case_count"] == 0


def test_test_generation_valid_llm_output_shape() -> None:
    """合法結構：test_cases 保留 dict 項、coverage_gaps 保留字串項。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        mcp = _make_mock_mcp(
            {"test_cases": [
                 {"name": "empty items", "type": "unit",
                  "input_nodes": ["n_buf"], "expected": "0 筆", "covers": "boundary"},
                 {"name": "path traversal", "type": "integration",
                  "input_nodes": ["n_exp"], "expected": "拒絕", "covers": "security"},
                 "garbage-string-item"],
             "coverage_gaps": ["missing empty items", 42, "missing bad item_var"],
             "summary": "2 cases"},
            proj)
        out = exec_test_generation(
            {"workflow_json": json.dumps(_VALID_WF)}, mcp, proj)
        assert out.get("success") is True
        assert out["case_count"] == 2
        assert all(isinstance(c, dict) for c in out["test_cases"])
        assert out["coverage_gaps"] == ["missing empty items", "missing bad item_var"]


def test_test_generation_in_full_dag() -> None:
    """test_generation 掛在完整 DAG 中可與其餘 4 專家協作。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        wf_json = json.dumps(_materialize_wf(td))
        nodes = [
            WorkflowNode(id="n_read", type="read_state", label="讀狀態"),
            WorkflowNode(id="n_cr", type="code_review", label="審閱",
                         params={"workflow_json": wf_json}),
            WorkflowNode(id="n_tg", type="test_generation", label="測試生成",
                         params={"workflow_json": wf_json}),
            WorkflowNode(id="n_val", type="workflow_validation", label="結構驗證",
                         params={"workflow_json": wf_json}),
        ]
        edges = [
            WorkflowEdge(id="e1", source="n_read", target="n_cr"),
            WorkflowEdge(id="e2", source="n_cr", target="n_tg"),
            WorkflowEdge(id="e3", source="n_tg", target="n_val"),
        ]
        wf = Workflow(id="e2e_tg", name="含測試生成 DAG", nodes=nodes, edges=edges)
        mcp = _make_mock_mcp(
            {"test_cases": [{"name": "a", "type": "unit"}], "issues": [],
             "findings": [], "coverage_gaps": []}, proj)
        result = execute_workflow(wf, mcp, proj)
        assert result.all_succeeded, f"未全數成功：{result.step_results}"
        executed = [s["type"] for s in result.step_results]
        assert "test_generation" in executed


def test_test_generation_blocker_stops_downstream_action() -> None:
    """第五個 agent 失敗時，後續 ArcGIS action 不得執行。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        wf = Workflow(
            id="tg_block", name="agent blocker",
            nodes=[
                WorkflowNode(id="n_tg", type="test_generation", params={"workflow_json": "{bad"}),
                WorkflowNode(id="n_exp", type="export_layout", params={"output_path": os.path.join(td, "x.pdf")}),
            ], edges=[WorkflowEdge(id="e", source="n_tg", target="n_exp")],
        )
        mcp = _make_mock_mcp({}, proj)
        mcp.llm_client = None
        with mock.patch("arcgis_automation.llm_clients.agent_registry.build_llm_client", side_effect=Exception("no api key")):
            result = execute_workflow(wf, mcp, proj)
        assert result.step_results[0]["agent_audit"]["blocked"] is True
        assert result.step_results[1]["blocked_by_agent"] is True


def test_test_generation_fails_gracefully_without_llm() -> None:
    """mcp 沒有 llm_client 且 build_llm_client 失敗時，應回 success=False。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        mcp = mock.Mock()
        mcp._is_mock = True
        mcp.llm_client = None
        with mock.patch(
            "arcgis_automation.llm_clients.agent_registry.build_llm_client",
            side_effect=Exception("no api key"),
        ):
            out = exec_test_generation(
                {"workflow_json": json.dumps(_VALID_WF)}, mcp, proj)
            assert out.get("success") is False
            assert "無法建立 LLM client" in out.get("error", "")
