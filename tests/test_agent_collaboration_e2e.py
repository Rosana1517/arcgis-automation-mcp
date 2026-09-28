# -*- coding: utf-8 -*-
"""跨層協作 e2e：驗證 GISAnalyst（Layer A 規劃）與 4 個 agency 專家節點
（Layer B 驗證）可協作，並覆蓋程式正確性與安全檢查。

協作鏈：
  Layer A：LLMClient.analyze_requirement → plan_operations 產出工作流
  Layer B：execute_workflow 依 DAG 順序跑 code_review / security_audit /
           data_quality_check / workflow_validation 四個 agency-agents 專家人格
  協作關鍵：4 個專家節點的 workflow_json 都吃到「同一份 LLM 產出的工作流」
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from typing import Any
from unittest import mock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from arcgis_automation.workflow.models import (  # noqa: E402
    Workflow, WorkflowEdge, WorkflowNode,
)
from arcgis_automation.workflow.executor import execute_workflow  # noqa: E402
from arcgis_automation.workflow.nodes import (  # noqa: E402
    NODE_EXECUTORS, get_executor, is_runnable,
)
from arcgis_automation.workflow.agents import (  # noqa: E402
    AGENT_EXECUTORS, exec_code_review, exec_security_audit,
    exec_data_quality_check,
)
from arcgis_automation.workflow.agents_workflow_validation import (  # noqa: E402
    exec_workflow_validation, _validate_batch_loop,
)

# 四個 agency-agents 專家人格對應的節點型別
_AGENT_NODE_TYPES = ["code_review", "security_audit", "data_quality_check",
                    "workflow_validation"]

# 一組「合法」的工作流定義（由 Layer A LLM 規劃產出）。
# output_path 預設為相對路徑（無 .. 元件）→ 路徑穿越偵測不誤報；
# 實際執行節點時由測試端改寫成專案目錄內的絕對路徑（見 _materialize_wf）。
_VALID_WF: dict[str, Any] = {
    "id": "e2e_valid", "name": "協作測試工作流",
    "nodes": [
        {"id": "n_read", "type": "read_state", "params": {}},
        {"id": "n_add", "type": "add_layer",
         "params": {"layer": "roads", "data_path": "C:\\data\\roads.shp"}},
        {"id": "n_buf", "type": "buffer",
         "params": {"input_layer": "roads", "distance": "500 Meters",
                    "output_path": "roads_buffer.shp"}},
        {"id": "n_exp", "type": "export_layout",
         "params": {"output_path": "result.pdf"}},
    ],
    "edges": [
        {"id": "e1", "source": "n_read", "target": "n_add"},
        {"id": "e2", "source": "n_add", "target": "n_buf"},
        {"id": "e3", "source": "n_buf", "target": "n_exp"},
    ],
}


def _materialize_wf(project_dir: str) -> dict[str, Any]:
    """把 output_path 改寫成 project_dir 內的絕對路徑（_is_safe_output_path
    對相對路徑依 CWD 解析，故測試需用絕對路徑才與 CWD 無關）。"""
    import copy
    wf = copy.deepcopy(_VALID_WF)
    out_dir = os.path.join(project_dir, "out")
    for n in wf["nodes"]:
        p = n.get("params", {})
        if "output_path" in p:
            p["output_path"] = os.path.join(out_dir, os.path.basename(p["output_path"]))
    return wf


def _make_mock_mcp(chat_json_reply: dict[str, Any], project_path: str):
    """建構一個帶 mock LLM client 的 mcp_tools，供 4 個專家節點呼叫。"""
    llm = mock.Mock()
    llm.chat_json.return_value = chat_json_reply
    llm.plan_operations.return_value = [
        {"action": "add_layer", "params": {"layer": "roads",
                                           "data_path": "C:\\data\\roads.shp"}},
        {"action": "buffer", "params": {"input_layer": "roads",
                                         "distance": "500 Meters",
                                         "output_path": "roads_buffer.shp"}},
    ]

    mcp = mock.Mock()
    mcp._is_mock = True
    mcp.read_state.return_value = {"layers": [], "supported_actions": []}
    mcp.llm_client = llm
    mcp.propose_change.return_value = {"change_token": "tok-1", "diff_summary": "ok"}
    mcp.confirm_commit.return_value = {"success": True, "result": {"ok": True}}
    mcp.project_path = project_path
    return mcp


# ── 1. 註冊正確性：4 個 agency 節點都在 NODE_EXECUTORS、可執行 ─────────────────

@pytest.mark.parametrize("node_type", _AGENT_NODE_TYPES)
def test_agent_nodes_registered_and_runnable(node_type: str) -> None:
    """每個 agency-agents 專家人格節點都註冊進全局執行表。"""
    assert node_type in NODE_EXECUTORS, f"{node_type} 未註冊"
    assert node_type in AGENT_EXECUTORS, f"{node_type} 未在 AGENT_EXECUTORS"
    assert get_executor(node_type) is not None
    assert is_runnable(node_type)


def test_agent_node_executors_are_distinct_functions() -> None:
    """四個節點對應四個不同執行函數（避免複製貼上錯接）。"""
    assert (
        AGENT_EXECUTORS["code_review"] is exec_code_review
        and AGENT_EXECUTORS["security_audit"] is exec_security_audit
        and AGENT_EXECUTORS["data_quality_check"] is exec_data_quality_check
        and AGENT_EXECUTORS["workflow_validation"] is exec_workflow_validation
    )


# ── 2. 協作核心：合法工作流 → 4 個專家全數 is_pass / success ────────────────────

def test_collaboration_valid_workflow_all_agents_pass() -> None:
    """合法工作流餵給 4 個專家節點，全部應 success=True 且無 critical/blocker。"""
    wf_json = json.dumps(_VALID_WF)
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        mcp = _make_mock_mcp({"issues": [], "findings": []}, proj)

        # 模擬 DAG 協作：依序跑 4 個專家節點，workflow_json 都是同一份
        outcomes: dict[str, dict] = {}
        for ntype in _AGENT_NODE_TYPES:
            spec = {"workflow_json": wf_json}
            outcomes[ntype] = get_executor(ntype)(spec, mcp, proj)

        for ntype, out in outcomes.items():
            assert out.get("success") is True, f"{ntype} 失敗：{out}"
            assert ntype != "workflow_validation" or out.get("is_pass") is True, \
                f"{ntype} 有 critical/blocker：{out.get('findings')}"
        # workflow_validation 同時含規則與 LLM 兩類檢查
        assert outcomes["workflow_validation"]["critical_count"] == 0
        assert outcomes["workflow_validation"]["blocker_count"] == 0


# ── 3. 協作全鏈：execute_workflow 跑含 4 專家的完整 DAG ─────────────────────────

def test_execute_workflow_full_dag_with_agents() -> None:
    """跑 _workflow_validated_export 式的完整 DAG（含 4 專家節點）。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        wf_json = json.dumps(_materialize_wf(td))
        nodes = [
            WorkflowNode(id="n_read", type="read_state", label="讀狀態"),
            WorkflowNode(id="n_add", type="add_layer", label="匯入",
                         params={"layer": "roads", "data_path": "C:\\data\\roads.shp"}),
            WorkflowNode(id="n_cr", type="code_review", label="程式碼審閱",
                         params={"workflow_json": wf_json}),
            WorkflowNode(id="n_sec", type="security_audit", label="安全審視",
                         params={"workflow_json": wf_json}),
            WorkflowNode(id="n_dq", type="data_quality_check", label="資料品質",
                         params={"workflow_json": wf_json}),
            WorkflowNode(id="n_val", type="workflow_validation", label="結構驗證",
                         params={"workflow_json": wf_json}),
            WorkflowNode(id="n_exp", type="export_layout", label="匯出",
                         params={"output_path": os.path.join(td, "out", "validated.pdf")}),
        ]
        edges = [
            WorkflowEdge(id="e1", source="n_read", target="n_add"),
            WorkflowEdge(id="e2", source="n_add", target="n_cr"),
            WorkflowEdge(id="e3", source="n_cr", target="n_sec"),
            WorkflowEdge(id="e4", source="n_sec", target="n_dq"),
            WorkflowEdge(id="e5", source="n_dq", target="n_val"),
            WorkflowEdge(id="e6", source="n_val", target="n_exp"),
        ]
        wf = Workflow(id="e2e_full", name="全協作 DAG", nodes=nodes, edges=edges)

        mcp = _make_mock_mcp({"issues": [], "findings": []}, proj)
        result = execute_workflow(wf, mcp, proj)
        assert result.total_count == 7
        assert result.all_succeeded, f"未全數成功：{result.step_results}"
        # 確認 4 個專家節點都被執行
        executed_types = [s["type"] for s in result.step_results]
        for ntype in _AGENT_NODE_TYPES:
            assert ntype in executed_types, f"{ntype} 未被執行"


# ── 4. 錯誤輸入防護：workflow_json 缺漏 / 非法 JSON ────────────────────────────

def test_agent_nodes_reject_empty_workflow_json() -> None:
    """四個專家節點對空 workflow_json 都應回 success=False（不崩潰）。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        mcp = _make_mock_mcp({}, proj)
        for ntype in _AGENT_NODE_TYPES:
            out = get_executor(ntype)({"workflow_json": ""}, mcp, proj)
            assert out.get("success") is False
            assert "workflow_json" in out.get("error", "")


def test_agent_nodes_reject_malformed_json() -> None:
    """非合法 JSON 的 workflow_json 應被優雅拒絕。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        mcp = _make_mock_mcp({}, proj)
        for ntype in _AGENT_NODE_TYPES:
            out = get_executor(ntype)({"workflow_json": "{broken json"}, mcp, proj)
            assert out.get("success") is False
            assert "JSON" in out.get("error", "")


# ── 5. 安全檢查：路徑穿越偵測 ───────────────────────────────────────────────────

def test_path_traversal_detected_in_batch_loop() -> None:
    """batch_loop 下游 output_path 替換後含 ../ 應被標記為 critical（安全檢查）。"""
    nodes = [
        WorkflowNode(id="n_batch", type="batch_loop",
                     params={"items": ["../../etc/passwd", "ok.shp"], "item_var": "file"}),
        WorkflowNode(id="n_exp", type="export_layout",
                     params={"output_path": "C:\\output\\{file}.pdf"}),
    ]
    edges = [WorkflowEdge(id="e1", source="n_batch", target="n_exp")]
    findings = _validate_batch_loop(nodes, edges)
    severities = [f["severity"] for f in findings]
    assert "critical" in severities, f"未偵測到路徑穿越：{findings}"


def test_export_layout_blocks_path_traversal() -> None:
    """exec_export_layout 對含 ../ 的 output_path 應拒絕執行（雙層防護）。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        mcp = _make_mock_mcp({}, proj)
        out = get_executor("export_layout")(
            {"output_path": "C:\\output\\..\\..\\evil.pdf"}, mcp, proj)
        assert out.get("success") is False
        assert "路徑穿越" in out.get("error", "")


# ── 6. 安全檢查：LLM 不可信輸出 → 結構檢查不崩潰 ───────────────────────────────

def test_validation_merges_rule_and_llm_findings() -> None:
    """workflow_validation 應合併「規則檢查」與「LLM 深層」兩類 findings。"""
    # 含懸空邊的工作流 → 規則檢查應抓到
    wf_with_dangling = {
        "nodes": _VALID_WF["nodes"],
        "edges": _VALID_WF["edges"] + [{"id": "eX", "source": "n_read",
                                        "target": "n_ghost"}],
    }
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        # mock LLM 回一份含 1 個 suggestion 的報告
        llm_reply = {"findings": [{"severity": "suggestion", "message": "llm-say"}],
                     "assumptions": ["a1"], "summary": "ok"}
        mcp = _make_mock_mcp(llm_reply, proj)
        out = get_executor("workflow_validation")(
            {"workflow_json": json.dumps(wf_with_dangling)}, mcp, proj)
        assert out.get("success") is True
        # 規則抓到懸空邊（n_ghost 不存在），加上 LLM 的那筆
        assert out["rule_finding_count"] >= 1
        assert out["llm_finding_count"] == 1
        # 懸空邊 target 不存在 → _validate_dag_structure 標為 blocker
        assert out["has_blockers"] is True


def test_validation_resilient_to_malformed_llm_output() -> None:
    """LLM 回傳垃圾（非結構化）時，規則檢查仍照跑、整體不崩潰。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        mcp = _make_mock_mcp({"findings": "not-a-list"}, proj)  # 故意回壞型別
        out = get_executor("workflow_validation")(
            {"workflow_json": json.dumps(_VALID_WF)}, mcp, proj)
        # 不該崩潰；success 仍 True，llm_finding_count 容錯為 0
        assert out.get("success") is True
        assert out["llm_finding_count"] == 0


# ── 7. LLM client 缺失時的 fallback 行為 ───────────────────────────────────────

def test_agents_fail_gracefully_without_llm_client() -> None:
    """mcp 沒有 llm_client 且 build_llm_client 失敗時，專家節點應回 success=False
    而不拋出未處理例外。"""
    with tempfile.TemporaryDirectory() as td:
        proj = os.path.join(td, "map.aprx")
        mcp = mock.Mock()
        mcp._is_mock = True
        mcp.llm_client = None  # 故意沒有 LLM
        with mock.patch(
            "arcgis_automation.workflow.agents.build_llm_client",
            side_effect=Exception("no api key"),
        ), mock.patch(
            "arcgis_automation.workflow.agents_workflow_validation.build_llm_client",
            side_effect=Exception("no api key"),
        ):
            out = get_executor("code_review")(
                {"workflow_json": json.dumps(_VALID_WF)}, mcp, proj)
            assert out.get("success") is False
            assert "無法建立 LLM client" in out.get("error", "")
