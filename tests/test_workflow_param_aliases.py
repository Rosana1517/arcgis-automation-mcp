# -*- coding: utf-8 -*-
"""KF-030：工作流節點 schema 參數名 → adapter change_spec 的正規化測試。

節點 schema（node_types.py 的 params_schema，GUI 動態表單來源）與 adapter
期望的參數名不一致：
  clip:         節點 input_layer/clip_layer      → adapter input_features/clip_features
  intersection: 節點 input_layer/intersect_layer → adapter input_features/join_features

2026-10-16 真機實證：走工作流鏈的這兩個動作一律 KeyError: 'input_features'，
SPEC §5 S3 固定驗收工作流跑到 clip 整鏈失敗。修復在 _run_action 單點以
_ACTION_PARAM_ALIASES 正規化（只在別名存在且正式名不存在時搬移）。
本檔釘住三件事：節點名送進 propose 的 spec 正確、呼叫端傳舊 adapter 名
不會被改壞、buffer（兩邊命名一致）不受影響。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.workflow.executor import execute_single_node
from arcgis_automation.workflow.models import WorkflowNode, get_all_supported_actions


def _make_fake_mcp():
    mcp = mock.Mock()
    mcp.read_state.return_value = {"layers": ["roads", "districts"], "supported_actions": get_all_supported_actions()}
    mcp.propose_change.return_value = {"change_token": "tok-1", "preview_path": None, "diff_summary": "test"}
    mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}
    mcp.llm_client = mock.Mock()
    mcp.llm_client.plan_operations.return_value = []
    return mcp


@pytest.mark.parametrize("action,params,expected", [
    ("clip", {"input_layer": "poly_a", "clip_layer": "poly_b"},
     {"input_features": "poly_a", "clip_features": "poly_b"}),
    ("intersection", {"input_layer": "poly_a", "intersect_layer": "poly_b"},
     {"input_features": "poly_a", "join_features": "poly_b"}),
])
def test_node_param_names_normalized_to_adapter_names(action, params, expected):
    """節點 schema 命名送進 propose 的 spec 必須是 adapter 命名。"""
    node = WorkflowNode(id="n1", type=action, params=params)
    mcp = _make_fake_mcp()
    result = execute_single_node(node, mcp, "C:\\proj\\test.mxd")
    assert result["success"] is True
    sent = mcp.propose_change.call_args[0][1]
    for key, value in expected.items():
        assert sent[key] == value
    for alias in params:
        assert alias not in sent, f"{alias} 應被搬移成正規名"


@pytest.mark.parametrize("action,params", [
    ("clip", {"input_features": "poly_a", "clip_features": "poly_b"}),
    ("intersection", {"input_features": "poly_a", "join_features": "poly_b"}),
])
def test_adapter_names_not_clobbered_by_normalization(action, params):
    """呼叫端直接用 adapter 命名時不得被改壞。"""
    node = WorkflowNode(id="n1", type=action, params=params)
    mcp = _make_fake_mcp()
    result = execute_single_node(node, mcp, "C:\\proj\\test.mxd")
    assert result["success"] is True
    sent = mcp.propose_change.call_args[0][1]
    assert sent == {"action": action, **params}


def test_buffer_input_layer_untouched():
    """buffer 的 input_layer 兩邊一致，不得被正規化改名。"""
    node = WorkflowNode(id="n1", type="buffer", params={"input_layer": "poly_a"})
    mcp = _make_fake_mcp()
    result = execute_single_node(node, mcp, "C:\\proj\\test.mxd")
    assert result["success"] is True
    sent = mcp.propose_change.call_args[0][1]
    assert sent == {"action": "buffer", "input_layer": "poly_a"}
